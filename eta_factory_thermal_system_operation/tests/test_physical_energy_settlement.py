"""Physical measurement contracts and complete, non-overlapping settlement windows."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from eta_factory_thermal_system_operation.tests.helpers import make_observation
from eta_factory_thermal_system_operation.tests.test_consumer import _make_consumer
from eta_factory_thermal_system_operation.tests.test_converter import _make_converter
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_exchanger import HeatExchangerAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_pump import HeatPumpAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.storage import StorageAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.system_operator import SystemOperatorAgent

ROOT = Path(__file__).resolve().parents[1]
COUNTER = "HNHT_CHP1System_WMZ32x_sensorState_fHeatEnergy"


def _measured_agent(experiment_config, agent_type="converter", kind="power", unit="kW", direction="injection"):
    agent = (
        _make_converter(experiment_config)
        if agent_type == "converter"
        else _make_consumer(experiment_config, heat_energy_key=COUNTER)
    )
    agent.agent_config["base_config"]["physical_measurements"] = {
        COUNTER: {"kind": kind, "unit": unit, "positive_direction": direction}
    }
    return agent


@pytest.mark.parametrize("agent_type", ["converter", "consumer"])
@pytest.mark.parametrize("power", [5.0, -5.0])
def test_constant_signed_power_completes_fifteen_minutes(experiment_config, agent_type, power):
    agent = _measured_agent(experiment_config, agent_type)
    for step in range(6):
        agent.get_state(make_observation(time=step * 180, **{COUNTER: power}), step % 5)
    settled = agent.trading_table_longtime[-1]
    assert settled["real_energy_pos"] == pytest.approx(max(power * 0.25, 0.0))
    assert settled["real_energy_neg"] == pytest.approx(max(-power * 0.25, 0.0))
    assert agent.trading_table[0]["real_energy_pos"] == 0.0
    assert agent.trading_table[0]["real_energy_neg"] == 0.0


@pytest.mark.parametrize("values", [(5.0, -5.0, 0.0), (-5.0, 5.0, 0.0)])
def test_counter_sign_changes_clear_opposite_bucket(experiment_config, values):
    agent = _measured_agent(experiment_config, kind="cumulative_energy", unit="kWh")
    agent.get_state(make_observation(time=0, **{COUNTER: 0.0}), 0)
    for step, value in enumerate(values, 1):
        agent.get_state(make_observation(time=step * 180, **{COUNTER: value}), step)
        assert agent.trading_table[0]["real_energy_pos"] == max(value, 0.0)
        assert agent.trading_table[0]["real_energy_neg"] == max(-value, 0.0)


@pytest.mark.parametrize("direction", [1.0, -1.0])
def test_power_sign_change_tracks_net_not_stale_gross_buckets(experiment_config, direction):
    agent = _measured_agent(experiment_config)
    for step, power in enumerate([0.0, 5.0, -10.0, 10.0, -5.0]):
        agent.get_state(make_observation(time=step * 180, **{COUNTER: power * direction}), step)
        net = [0.0, 0.25, -0.25, 0.25, 0.0][step] * direction
        assert agent.trading_table[0]["real_energy_pos"] == pytest.approx(max(net, 0.0))
        assert agent.trading_table[0]["real_energy_neg"] == pytest.approx(max(-net, 0.0))


def test_interval_includes_all_five_samples_without_boundary_reuse(experiment_config):
    agent = _measured_agent(experiment_config)
    for step in range(11):
        agent.get_state(make_observation(time=step * 180, **{COUNTER: float(step)}), step % 5)
    first, second = agent.trading_table_longtime[-2:]
    assert first["real_energy_pos"] == pytest.approx(sum(range(1, 6)) * 0.05)
    assert second["real_energy_pos"] == pytest.approx(sum(range(6, 11)) * 0.05)
    assert first["real_energy_pos"] + second["real_energy_pos"] == pytest.approx(sum(range(1, 11)) * 0.05)


def test_power_integration_uses_elapsed_time_not_nominal_cadence(experiment_config):
    agent = _measured_agent(experiment_config)
    for step, time in enumerate([0, 100, 400, 900]):
        agent.get_state(make_observation(time=time, **{COUNTER: 5.0}), step)
    assert agent.trading_table[0]["real_energy_pos"] == pytest.approx(1.25)


@pytest.mark.parametrize(("time", "power"), [(-180.0, 5.0), (180.0, float("nan")), (180.0, float("inf"))])
def test_invalid_time_or_power_fails_without_reporting_energy(experiment_config, time, power):
    agent = _measured_agent(experiment_config)
    agent.get_state(make_observation(time=0, **{COUNTER: 5.0}), 0)
    with pytest.raises(ValueError, match="finite power and monotonic time"):
        agent.get_state(make_observation(time=time, **{COUNTER: power}), 1)


def test_counter_and_power_alias_cannot_silently_mix_in_one_interval(experiment_config):
    agent = _measured_agent(experiment_config)
    base = agent.agent_config["base_config"]
    base["observation_aliases"] = {"fHeatEnergy": ["counter_alias"]}
    base["physical_measurements"]["counter_alias"] = {
        "kind": "cumulative_energy",
        "unit": "kWh",
        "positive_direction": "injection",
    }
    agent.get_state(make_observation(time=0, counter_alias=100.0), 0)
    with pytest.raises(ValueError, match="semantics changed"):
        agent.get_state(make_observation(time=180, **{COUNTER: 5.0}), 1)


@pytest.mark.parametrize(("unit", "delta"), [("kWh", 1.25), ("Wh", 1250), ("kJ", 4500), ("J", 4_500_000)])
def test_cumulative_energy_units_and_interval_boundaries(experiment_config, unit, delta):
    agent = _measured_agent(experiment_config, kind="cumulative_energy", unit=unit)
    for step in range(11):
        agent.get_state(make_observation(time=step * 180, **{COUNTER: 100 + step * delta / 5}), step % 5)
    assert [r["real_energy_pos"] for r in agent.trading_table_longtime[-2:]] == pytest.approx([1.25, 1.25])


@pytest.mark.parametrize(
    ("kind", "unit", "direction"),
    [("power", "kWh", "injection"), ("counter", "kW", "injection"), ("power", "kW", "unknown")],
)
def test_invalid_measurement_contract_is_not_silently_accepted(experiment_config, kind, unit, direction):
    agent = _measured_agent(experiment_config, kind=kind, unit=unit, direction=direction)
    with pytest.raises(ValueError, match=r"Unsupported physical measurement|valid direction"):
        agent.get_state(make_observation(time=0, **{COUNTER: 5.0}), 0)


def _coupled_agent(name):
    cfg = json.loads((ROOT / "eta_heating_networks/controller/eta_heating_networks_mbc_agents.json").read_text())
    definition = next(a for a in cfg["agents"] if a["name"] == name)
    cls = {
        "storage": StorageAgent,
        "system_operator": SystemOperatorAgent,
        "heat_pump": HeatPumpAgent,
        "heat_exchanger": HeatExchangerAgent,
    }[definition["type"]]
    agent = cls(name, definition["type"], definition["config"], cfg["environment_specific"])
    agent.setup_agent()
    return agent


@pytest.mark.parametrize("name", ["VSIStorageSystem", "HVFAStorageSystem", "BufferStorage_HNHT", "BufferStorage_HNLT"])
def test_temperature_energy_completes_last_sample_and_clears_signs(name):
    agent = _coupled_agent(name)
    keys = agent.agent_config["base_config"]["env_inputs"]
    capacity = agent.agent_config["model_config"]["model_parameters"]["heat_capacity"]
    for step in range(11):
        change = step if step <= 5 else 10 - step
        agent.get_state(
            make_observation(
                time=step * 180, **{keys["fUpperTemperature"]: 35 + change, keys["fLowerTemperature"]: 25 + change}
            ),
            step % 5,
        )
    first, second = agent.trading_table_longtime[-2:]
    assert first["real_energy_neg"] == pytest.approx(capacity * 5 / 3600)
    assert first["real_energy_pos"] == 0.0
    assert second["real_energy_pos"] == pytest.approx(capacity * 5 / 3600)
    assert second["real_energy_neg"] == 0.0


@pytest.mark.parametrize("name", ["HeatPump1System", "HeatExchanger1System"])
def test_coupled_sides_complete_interval_and_keep_network_settlement(name):
    agent = _coupled_agent(name)
    keys = agent.agent_config["base_config"]["env_inputs"]
    for step in range(6):
        obs = make_observation(time=step * 180, **dict.fromkeys(keys.values(), 35.0))
        obs[keys["fHeatFlowRate"]] = 10.0
        if "fElectricPower" in keys:
            obs[keys["fElectricPower"]] = 2.0 + (step % 2)
        agent.get_state(obs, step % 5)
    settled = agent.trading_table_longtime[-1]
    assert settled["real_energy_pos"] == pytest.approx(2.5)
    expected_cold = 1.85 if name == "HeatPump1System" else 2.5
    assert settled["real_energy_neg"] == pytest.approx(expected_cold)
    settled["900_HNHT"] = 3.0
    settled["900_HNLT"] = 4.0
    for market in ["HNHT", "HNLT"]:
        agent._billing({"system_id": market, "price_pos": 0.3, "price_neg": 0.3})
    assert settled["balancing_energy_HNHT"] == pytest.approx(0.5 if name == "HeatPump1System" else -0.5)
    assert settled["balancing_energy_HNLT"] == pytest.approx(expected_cold - 4.0 if name == "HeatPump1System" else 1.5)


@pytest.mark.parametrize("use_case", ["eta_heating_networks", "eta_hnht_only"])
def test_simulation_measurements_are_explicit_and_match_state_config(use_case):
    cfg = json.loads((ROOT / use_case / "controller" / f"{use_case}_mbc_agents.json").read_text())
    with (ROOT / use_case / "experiments/mbc/state_variables.csv").open() as stream:
        states = {row["name"]: row for row in csv.DictReader(stream, delimiter=";")}
    for definition in cfg["agents"]:
        base = definition["config"]["base_config"]
        if definition["type"] not in {"converter", "consumer"}:
            continue
        sources = [base["env_inputs"]["fHeatEnergy"], *base.get("observation_aliases", {}).get("fHeatEnergy", [])]
        actual_sources = [key for key in sources if key in states]
        assert actual_sources
        for key in actual_sources:
            measurement = base["physical_measurements"][key]
            assert measurement["kind"] == "power"
            assert measurement["unit"] == "kW"
            assert states[key]["ext_scale_mult"] in {"", "1", "1.0"}
            expected_direction = (
                "withdrawal"
                if definition["name"] == "OuterCapillaryTubeMatsSystem"
                or (use_case == "eta_hnht_only" and definition["type"] == "consumer")
                else "injection"
            )
            assert measurement["positive_direction"] == expected_direction
