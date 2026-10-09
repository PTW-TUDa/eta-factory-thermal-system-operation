from __future__ import annotations

import csv
import json
import os
from copy import deepcopy
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.controller.mbc_controller import MBCController
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import evaluate
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    BASELINE_MBC_ACTIONS,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import MBC_AGENTS_CONFIG_PATH
from eta_factory_thermal_system_operation.eta_hnht_only.controller.mbc_controller import RuleBased


@pytest.fixture
def controller_factory(monkeypatch, tmp_path):
    config = json.loads(MBC_AGENTS_CONFIG_PATH.read_text(encoding="utf-8"))
    config["environment_specific"].pop("cost_electricity_csv")
    config["environment_specific"].pop("cost_fuel_csv")
    for agent in config["agents"]:
        agent["config"].get("model_config", {}).get("model_parameters", {}).pop("demand", None)
    path = tmp_path / "agents.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setenv("MBC_AGENTS_CONFIG_PATH", str(path))
    monkeypatch.setattr(RuleBased, "__init__", lambda self, policy, env, **kwargs: setattr(self, "env", env))
    state_config = SimpleNamespace(actions=list(BASELINE_MBC_ACTIONS), observations=[])
    env = SimpleNamespace(envs=[SimpleNamespace(state_config=state_config)])

    def make(log_path=None):
        if log_path is None:
            monkeypatch.delenv("MBC_BIDDING_LOG_PATH", raising=False)
        else:
            monkeypatch.setenv("MBC_BIDDING_LOG_PATH", str(log_path))
        return MBCController(policy=None, env=env)

    return make


def _observation(controller, step):
    observation = {
        key: 60.0 if "Temperature" in key else 0.0
        for trader in controller.traders.values()
        for key in trader.agent_config["base_config"]["env_inputs"].values()
    }
    observation.update(
        {
            "HNHT_localState_fUpperTemperature": 60.0,
            "HNHT_localState_fLowerTemperature": 50.0,
            "HNLT_localState_fUpperTemperature": 40.0,
            "HNLT_localState_fLowerTemperature": 30.0,
            "HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate": 10.0,
            "HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate": 15.0,
            "HNHT_HNLT_HeatPump1System_P_el": 5.0,
            "fHeatFlowRate_StaticHeating": float(step),
            "price_electricity_00h": 0.2,
            "price_gas_00h": 0.08,
            "feed_in_tariff": 0.05,
            "chp_remuneration_self_consumption": 0.01,
            "terminate_step": 0.0,
        }
    )
    return observation


def _rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _snapshot(controller):
    return deepcopy(
        {
            name: {
                key: value
                for key, value in vars(trader).items()
                if key in {"observations", "trading_table", "trading_table_longtime", "cop", "energy_costs"}
                or key.startswith("_period")
            }
            for name, trader in controller.traders.items()
        }
    )


def test_logging_leaves_actions_and_agent_state_unchanged(controller_factory, tmp_path):
    path = tmp_path / "bidding.csv"
    logged = controller_factory(path)
    unlogged = controller_factory()
    for step in range(10):
        observation = _observation(logged, step)
        np.testing.assert_array_equal(logged.control_rules(observation), unlogged.control_rules(observation))
        assert _snapshot(logged) == _snapshot(unlogged)
    before = _snapshot(logged)
    logged.log_terminal_interval(pd.DataFrame([_observation(logged, 10)]))
    assert _snapshot(logged) == before
    assert logged.time == unlogged.time
    assert logged.control_step == unlogged.control_step
    logged.close_bidding_log()
    rows = _rows(path)
    assert {row["market_id"] for row in rows} == {"HNHT", "HNLT"}
    settlements = [row for row in rows if row["settlement_start_s"]]
    assert len(settlements) == 4
    assert {(row["market_id"], row["settlement_start_s"]) for row in settlements} == {
        (market, start) for market in ("HNHT", "HNLT") for start in ("0.0", "900.0")
    }
    for row in settlements:
        assert row["settled_balancing_positive"] != ""
        assert row["settled_balancing_negative"] != ""
    terminal = [row for row in rows if row["record_type"] == "terminal_reconstruction"]
    assert len(terminal) == 2
    assert all(row["settlement_status"] == "reconstructed_no_price" for row in terminal)
    assert all(row["settled_balancing_price_HeatPump1System"] == "" for row in terminal)


def test_market_specific_clearing_and_balancing_survive_csv(controller_factory, tmp_path):
    path = tmp_path / "bidding.csv"
    controller = controller_factory(path)
    records = {}
    for name, trader in controller.traders.items():
        record = dict(trader.trading_table[0])
        for market in trader.agent_config["base_config"]["connections_markets"]:
            if trader.return_agent_type() != "system_operator":
                record[f"balancing_energy_{market}"] = 0.0
                record[f"cost_balancing_energy_{market}"] = 0.3
        records[name] = record
    records["HeatPump1System"].update(
        {
            "900_HNHT": 4.0,
            "3600_HNHT": 1.0,
            "900_HNLT": 3.0,
            "balancing_energy_HNHT": -1.0,
            "balancing_energy_HNLT": 0.5,
        }
    )
    records["HeatExchanger1System"].update(
        {
            "900_HNHT": 4.0,
            "900_HNLT": 4.0,
            "balancing_energy_HNHT": 2.0,
            "balancing_energy_HNLT": -1.5,
        }
    )
    for market in ("HNHT", "HNLT"):
        hot = market == "HNHT"
        controller._write_bidding_log_row(
            {
                "market_id": market,
                "time": 900,
                "product_type": 900,
                "lead_time": 0,
                "settlement_records": records,
                "cleared_by_buyer": {"HeatExchanger1System" if hot else "HeatPump1System": 4.0 if hot else 3.0},
                "cleared_by_seller": {"HeatPump1System" if hot else "HeatExchanger1System": 5.0 if hot else 4.0},
            }
        )
    controller.close_bidding_log()
    hot, cold = _rows(path)
    assert float(hot["total_cleared_buy_qty"]) == 4.0
    assert float(hot["total_cleared_sell_qty"]) == 5.0
    assert float(cold["total_cleared_buy_qty"]) == 3.0
    assert float(cold["total_cleared_sell_qty"]) == 4.0
    assert float(hot["settled_sell_HeatPump1System"]) == 5.0
    assert float(cold["settled_buy_HeatPump1System"]) == 3.0
    assert float(hot["settled_buy_HeatExchanger1System"]) == 4.0
    assert float(cold["settled_sell_HeatExchanger1System"]) == 4.0
    assert float(hot["settled_balancing_positive"]) == 2.0
    assert float(hot["settled_balancing_negative"]) == -1.0
    assert float(cold["settled_balancing_positive"]) == 0.5
    assert float(cold["settled_balancing_negative"]) == -1.5


def test_normal_evaluator_enables_log_and_finishes_terminal_interval(monkeypatch, tmp_path, controller_factory):
    monkeypatch.setattr(evaluate, "HEATING_NETWORKS_ROOT", tmp_path)
    monkeypatch.delenv("MBC_BIDDING_LOG_PATH", raising=False)
    monkeypatch.setattr(
        evaluate,
        "parse_args",
        lambda: SimpleNamespace(
            scenario_start="2024-11-01 00:00",
            scenario_end="2025-09-25 00:00",
            duration_hours=0.5,
            series_name="instrumented",
            run_name="baseline",
            forecast_provider="current",
            forecast_agent=None,
            ridge_model_dir=None,
            results_subdir="",
            boiler_dispatch_mode="fixed_temperature",
            boiler_diagnostics=False,
        ),
    )

    class FakeEtaCtrl:
        def __init__(self, **kwargs):
            assert kwargs["config_overwrite"]["settings"]["episode_duration"] == 1800
            assert kwargs["config_relpath"] == "experiments/mbc"
            self._model = None

        @property
        def model(self):
            return self._model

        def play(self, **kwargs):
            path = tmp_path / "results" / "instrumented" / "baseline_bidding_log.csv"
            assert os.environ["MBC_BIDDING_LOG_PATH"] == str(path)
            self._model = controller_factory(path)
            observations = []
            for step in range(10):
                observation = _observation(self._model, step)
                self._model.control_rules(observation)
                observations.append(observation)
            observations.append(_observation(self._model, 10))
            pd.DataFrame(observations).to_csv(path.parent / "baseline_000-01_episode.csv", sep=";", decimal=",")

    monkeypatch.setattr(evaluate, "EtaCtrl", FakeEtaCtrl)
    evaluate.main()
    rows = _rows(tmp_path / "results" / "instrumented" / "baseline_bidding_log.csv")
    assert {row["market_id"] for row in rows} == {"HNHT", "HNLT"}
    assert sum(row["record_type"] == "terminal_reconstruction" for row in rows) == 2
    assert "MBC_BIDDING_LOG_PATH" not in os.environ


def _evaluation_args():
    return SimpleNamespace(
        scenario_start="2024-11-01 00:00",
        scenario_end="2025-09-25 00:00",
        duration_hours=24,
        series_name="instrumented",
        run_name="baseline",
        forecast_provider="current",
        forecast_agent=None,
        ridge_model_dir=None,
        results_subdir="",
        boiler_dispatch_mode="fixed_temperature",
        boiler_diagnostics=False,
    )


@pytest.mark.parametrize("filename", ["baseline_bidding_log.csv", "baseline_000-01_episode.csv"])
def test_evaluator_does_not_overwrite_existing_artifact(monkeypatch, tmp_path, filename):
    monkeypatch.setattr(evaluate, "HEATING_NETWORKS_ROOT", tmp_path)
    monkeypatch.setattr(evaluate, "parse_args", _evaluation_args)
    monkeypatch.delenv("MBC_BIDDING_LOG_PATH", raising=False)
    path = tmp_path / "results" / "instrumented" / filename
    path.parent.mkdir(parents=True)
    path.write_text("historical log", encoding="utf-8")
    with pytest.raises(FileExistsError, match="fresh series/run"):
        evaluate.main()
    assert path.read_text(encoding="utf-8") == "historical log"


@pytest.mark.parametrize("explicit_path", [False, True])
def test_evaluator_restores_logging_environment_on_initialization_failure(monkeypatch, tmp_path, explicit_path):
    monkeypatch.setattr(evaluate, "HEATING_NETWORKS_ROOT", tmp_path)
    monkeypatch.setattr(evaluate, "parse_args", _evaluation_args)
    previous = str(tmp_path / "explicit.csv") if explicit_path else None
    if previous is None:
        monkeypatch.delenv("MBC_BIDDING_LOG_PATH", raising=False)
    else:
        monkeypatch.setenv("MBC_BIDDING_LOG_PATH", previous)

    def fail(**kwargs):
        raise RuntimeError("initialization failed")

    monkeypatch.setattr(evaluate, "EtaCtrl", fail)
    with pytest.raises(RuntimeError, match="initialization failed"):
        evaluate.main()
    assert os.environ.get("MBC_BIDDING_LOG_PATH") == previous


@pytest.mark.parametrize("terminated", [False, True])
def test_terminal_partial_or_failed_interval_is_not_fabricated(controller_factory, tmp_path, terminated):
    path = tmp_path / "bidding.csv"
    controller = controller_factory(path)
    for step in range(5 if terminated else 2):
        controller.control_rules(_observation(controller, step))
    before = path.read_bytes()
    observation = _observation(controller, 5)
    observation["terminate_step"] = float(terminated)
    controller.log_terminal_interval(pd.DataFrame([observation]))
    assert path.read_bytes() == before
    controller.close_bidding_log()
