"""Independent signed-power/bid oracles; all tests offline, no physical FMU or ML model."""

from __future__ import annotations

import copy
import csv
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import replay_history as history_module
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import load_replay_dataset
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_evaluate import replay_agents
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    CONSUMERS,
    ReplayObservationHistory,
    audit_startup,
    bind_startup_history,
    load_startup_context,
    persistence_providers,
    validate_history_frame,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.components.consumer import ConsumerAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.contracts import DemandForecastRequest
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.data_sources import HistoricalObservationRequest


@pytest.fixture(scope="module")
def datasets():
    return {(s, v): load_replay_dataset(s, v) for s in ("S1", "S2") for v in ("ORIGINAL", "CORRECTED_AMBIENT")}


@pytest.fixture(scope="module")
def context(datasets):
    return load_startup_context(datasets["S1", "ORIGINAL"])


def first_consumer_bids(dataset, context):
    config = replay_agents(dataset)
    consumers = {}
    for cfg in config["agents"]:
        if cfg["type"] == "consumer":
            consumer = ConsumerAgent(cfg["name"], "consumer", cfg["config"], config["environment_specific"])
            consumer.setup_agent()
            consumers[cfg["name"]] = consumer
    controller = SimpleNamespace(time=0, traders=consumers)
    history = ReplayObservationHistory(dataset, context)
    bind_startup_history(controller, dataset, history)
    bids = {}
    for name, consumer in consumers.items():
        # Real accounting receives its own first observation, not fabricated prefix product energy.
        obs = {"time": 0, "scenario_time": 0}
        obs.update(dict.fromkeys(consumer.agent_config["base_config"]["env_inputs"].values(), 0.0))
        consumer.get_state(obs, 0)
        bids[name] = consumer.trade({"product_type": 900, "lead_time": 0})
    return bids, consumers, history


def test_prefix_matches_independent_original_csv_reader(context):
    with Path(context.provenance["source_path"]).open(newline="", encoding="utf-8") as stream:
        records = [
            r
            for r in csv.DictReader(stream, delimiter=";")
            if "2025-01-07 00:00:00" <= r["Time (UTC)"] < "2025-01-14 00:00:00"
        ]
    assert len(records) == len(context.powers) == 10080
    for signal in CONSUMERS.values():
        np.testing.assert_array_equal(context.powers[signal], [float(r[signal].replace(",", ".")) for r in records])
    assert records[-1]["Time (UTC)"] == "2025-01-13 23:59:00"
    assert context.powers.index.tolist() == list(range(-604800, 0, 60))
    assert context.mapping.iloc[-1]["synthetic_time_s"] == -60
    assert "2025-01-13 23:59" in context.mapping.iloc[-1]["original_timestamp_utc"]
    assert "2025-01-14 00:59" in context.mapping.iloc[-1]["original_timestamp_berlin"]


@pytest.mark.parametrize("scenario", ["S1", "S2"])
@pytest.mark.parametrize("variant", ["ORIGINAL", "CORRECTED_AMBIENT"])
def test_six_first_forecasts_and_bids_are_causal_and_do_not_seed_energy(datasets, context, scenario, variant):
    dataset = datasets[scenario, variant]
    audit = audit_startup(dataset, context)
    assert len(audit) == 24
    assert {r["information_cutoff_s"] for r in audit} == {-60}
    assert {r["status"] for r in audit} == {"AVAILABLE"}
    bids, consumers, history = first_consumer_bids(dataset, context)
    assert set(consumers) == set(CONSUMERS)
    for name, consumer in consumers.items():
        point = float(context.powers[CONSUMERS[name]].iloc[-1])
        diag = consumer.latest_forecasts[900, 0]
        assert diag["forecast_point_kw"] == point
        assert diag["forecast_market_demand_kw"] == -point
        assert diag["forecast_provider_id"] == "persistence"
        assert diag["forecast_status"] == "ok"
        assert diag["forecast_issued_at_s"] == 0
        assert diag["forecast_information_cutoff_s"] == -60
        assert consumer.trading_table[0]["real_energy_pos"] == consumer.trading_table[0]["real_energy_neg"] == 0
        if point:
            assert bids[name][0]["order_type"] == ("buy" if point < 0 else "sell")
            assert bids[name][0]["quantity"] == pytest.approx(abs(point) * 900 / 3600)
        assert consumer.forecast_diagnostics({"product_type": 900, "lead_time": 0})["actual_target_kw"] == ""
    assert history.revealed_until_s == 0
    assert max(r["end_s"] for r in history.reads) == 0


def test_unrevealed_future_mutation_does_not_change_first_forecast_or_actual_bid(datasets, context):
    dataset = datasets["S1", "ORIGINAL"]
    future = copy.deepcopy(dataset)
    future.minute_data.loc[:, list(CONSUMERS.values())] = 987654.0
    before, consumers_before, _ = first_consumer_bids(dataset, context)
    after, consumers_after, _ = first_consumer_bids(future, context)
    for name in CONSUMERS:
        assert consumers_before[name].latest_forecasts == consumers_after[name].latest_forecasts
        assert [(r["quantity"], r["order_type"]) for r in before[name]] == [
            (r["quantity"], r["order_type"]) for r in after[name]
        ]


def test_runtime_reveal_must_advance_explicitly_and_only_after_completed_minutes(datasets, context):
    dataset = datasets["S2", "ORIGINAL"]
    history = ReplayObservationHistory(dataset, context)
    providers = persistence_providers(dataset, history)
    name = "InnerCapillaryTubeMatsSystem"
    request = DemandForecastRequest(name, CONSUMERS[name], 180, 900, 0)
    with pytest.raises(ValueError, match="unrevealed"):
        providers[name].predict(request)
    history.reveal_completed(180)
    result = providers[name].predict(request)
    assert result.information_cutoff_s == 120
    assert result.point_kw == dataset.minute_data[CONSUMERS[name]].iloc[2]
    assert result.point_kw != dataset.minute_data[CONSUMERS[name]].iloc[3]
    with pytest.raises(ValueError, match="unrevealed"):
        providers[name].predict(DemandForecastRequest(name, CONSUMERS[name], 240, 900, 0))
    assert history.revealed_until_s == 180
    with pytest.raises(ValueError, match="boundary"):
        history.reveal_completed(60)


@pytest.mark.parametrize(("start", "end", "as_of"), [(-604860, -604800, 0), (-30, 0, 0), (0, 60, 60), (-60, 0, 180)])
def test_unsupported_history_fails_closed_not_meter_fallback(datasets, context, start, end, as_of):
    source = ReplayObservationHistory(datasets["S1", "ORIGINAL"], context)
    with pytest.raises(ValueError, match="Unsupported or unrevealed"):
        source.historical_observations(HistoricalObservationRequest(next(iter(CONSUMERS.values())), start, end, as_of))


@pytest.mark.parametrize("defect", ["missing", "duplicate", "nonfinite", "column"])
def test_invalid_prefix_observations_are_not_imputed(context, defect):
    frame = context.powers.copy()
    if defect == "missing":
        frame = frame.iloc[1:]
    elif defect == "duplicate":
        frame.index = pd.Index([-604800] * len(frame))
    elif defect == "column":
        frame = frame.drop(columns=[frame.columns[0]])
    else:
        frame.iloc[-1, 0] = float("nan")
    with pytest.raises(ValueError, match=r"history|timestamps"):
        validate_history_frame(frame, context.powers.index)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("unit", "W"),
        ("sign_convention", "positive_for_consumption"),
        ("end_exclusive_utc", "2025-01-15T00:00:00+00:00"),
    ],
)
def test_policy_units_sign_cutoff_tampering_rejected(datasets, monkeypatch, tmp_path, field, value):
    policy = json.loads(history_module.CONTEXT_PROTOCOL.read_text())
    policy[field] = value
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(policy))
    monkeypatch.setattr(history_module, "CONTEXT_PROTOCOL", path)
    with pytest.raises(ValueError, match="policy, units, signs or cutoff"):
        load_startup_context(datasets["S1", "ORIGINAL"])


def test_wrong_source_hash_rejected_before_reading(datasets, monkeypatch):
    monkeypatch.setattr(history_module.builder, "sha256", lambda _: "wrong")
    with pytest.raises(ValueError, match="source hash"):
        load_startup_context(datasets["S1", "ORIGINAL"])


def test_context_policy_same_for_all_scenarios_variants(datasets, context):
    for dataset in datasets.values():
        assert audit_startup(dataset, context) == audit_startup(datasets["S1", "ORIGINAL"], context)
    assert all(dataset.start == pd.Timestamp("2025-01-14") for dataset in datasets.values())


def test_bounded_runtime_loop_with_real_base_env_stub_and_existing_consumer_bids(datasets, context):
    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (  # noqa: PLC0415
        ReplayScenarioManager,
    )
    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke_runtime import (  # noqa: PLC0415
        advance_bounded,
    )
    from eta_factory_thermal_system_operation.tests.test_coupled_replay_evaluator import (  # noqa: PLC0415
        NonphysicalEnvironment,
    )

    class ClockedStub(NonphysicalEnvironment):
        def _step(self):
            self.simulator.time += 180
            return super()._step()

    dataset = datasets["S1", "ORIGINAL"]
    env = ClockedStub(ReplayScenarioManager(dataset))
    env.simulator = SimpleNamespace(time=0)
    env.model_parameters = {"test_only": 0}
    env.episode_duration, env.n_episode_steps, env.sim_steps_per_sample = 1800, 10, 1
    _, consumers, history = first_consumer_bids(dataset, context)
    controller = SimpleNamespace(time=0, traders=consumers)

    def control_rules(_observation):
        for consumer in consumers.values():
            consumer.scenario_time = controller.time
            consumer.trade({"product_type": 900, "lead_time": 0})
        controller.time += 180
        return np.array([0], dtype=np.float32)

    controller.control_rules = control_rules
    report = {}
    advance_bounded(env, controller, history, report)
    assert env.resets == 1
    assert env.n_steps == report["completed_controller_steps"] == 10
    assert report["simulated_duration_s"] == history.revealed_until_s == 1800
    assert len(env.state_log) == 11
    assert report["first_valid_forecast_and_bid_time_s"] == 0


@pytest.mark.parametrize("failure_type", [ValueError, KeyboardInterrupt])
def test_physical_runner_closes_resources_on_exception(datasets, context, monkeypatch, tmp_path, failure_type):
    from contextlib import contextmanager  # noqa: PLC0415

    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import (  # noqa: PLC0415
        replay_smoke_runtime as runtime,
    )

    class Stub:
        unwrapped = property(lambda self: self)
        simulator = SimpleNamespace(time=0)
        closed = False
        path_fmu = Path(runtime.__file__).parents[2] / "environment/eta_heating_networks.fmu"

        def __init__(self):
            self.state_log = []

        def close(self):
            self.closed = True

        def reset(self, **kwargs):
            pass

        def _init_simulator(self):
            pass

        def get_external_inputs(self):
            pytest.fail("Exception fixture must fail before any FMU input assembly")

    env = Stub()
    _, consumers, _ = first_consumer_bids(datasets["S1", "ORIGINAL"], context)
    model = SimpleNamespace(time=0, traders=consumers, closed=False, config={})

    def close_log():
        model.closed = True

    model.close_bidding_log = close_log
    experiment = SimpleNamespace(
        prepare_run=lambda **kwargs: None,
        _prepare_environments=lambda **kwargs: None,
        prepare_model=lambda: None,
        environments=SimpleNamespace(envs=[env]),
        model=model,
        _model=model,
    )

    @contextmanager
    def prepare(*args, **kwargs):
        yield experiment, None

    def fail(_env, _model, _history, report, **kwargs):
        report["initialization_attempted"] = True
        raise failure_type("injected physical-loop exception; no real FMU")

    monkeypatch.setattr(runtime, "prepare_smoke", prepare)
    monkeypatch.setattr(runtime, "HeatingNetworks", Stub)
    monkeypatch.setattr(runtime, "load_replay_dataset", lambda *args, **kwargs: datasets["S1", "ORIGINAL"])
    monkeypatch.setattr(runtime, "load_startup_context", lambda _: context)
    monkeypatch.setattr(runtime, "advance_bounded", fail)
    monkeypatch.setenv("MAS_LEGACY_UFH_ICTM_X1000", "1")
    monkeypatch.delenv("MBC_BIDDING_LOG_PATH", raising=False)
    # This consumer-only fixture tests cleanup, not market binding (covered by real-controller checkpoint tests).
    monkeypatch.setattr(runtime, "bind_market_contract", lambda *a, **k: None)
    report = runtime.run_local_smoke("S1", tmp_path, {"status": "READY"}, acknowledge_assumed_schedule=True)
    assert report["status"] == "FAIL"
    assert "injected physical-loop exception" in report["termination_reason"]
    assert env.closed
    assert model.closed
    assert (tmp_path / "physical_smoke.json").exists()


def test_diagnostic_state_check_handles_derived_scalars_and_declared_array_limits():
    from eta_ctrl.envs import StateConfig, StateVar  # noqa: PLC0415

    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke_runtime import (  # noqa: PLC0415
        validate_state,
    )

    env = SimpleNamespace(
        state_config=StateConfig(StateVar(name="temperature", abort_condition_min=10, abort_condition_max=90)),
        state={"temperature": np.array([60.0]), "absolute_temperature_error": 5.0},
    )
    validate_state(env)
    env.state["temperature"] = np.array([95.0])
    with pytest.raises(ValueError, match="abort constraint violated"):
        validate_state(env)
    env.state["temperature"] = np.array([60.0])
    env.state["absolute_temperature_error"] = float("nan")
    with pytest.raises(ValueError, match="Nonfinite"):
        validate_state(env)


@pytest.mark.parametrize("defect", ["sign", "unit", "missing-accounting"])
def test_invalid_consumer_binding_fails_closed(datasets, context, monkeypatch, defect):
    dataset = datasets["S1", "ORIGINAL"]
    config = replay_agents(dataset)
    cfg = next(a for a in config["agents"] if a["type"] == "consumer")["config"]
    if defect == "sign":
        cfg["model_config"]["model_parameters"]["forecast_sign_convention"] = "positive_for_consumption"
    elif defect == "unit":
        next(iter(cfg["base_config"]["physical_measurements"].values()))["unit"] = "kWh"
    else:
        cfg["base_config"].pop("physical_measurements")
    monkeypatch.setattr(history_module, "replay_agents", lambda _: config)
    with pytest.raises(ValueError, match="power/energy units, sign or history binding"):
        persistence_providers(dataset, ReplayObservationHistory(dataset, context))
