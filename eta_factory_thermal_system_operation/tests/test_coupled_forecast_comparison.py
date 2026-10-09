import copy
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import evaluate
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_comparison import (
    evaluation_command,
    relative_changes,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_configuration import (
    PROVIDERS,
    SELECTED_AGENTS,
    provider_configuration,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_metrics import (
    baseline_gate,
    forecast_records,
    forecast_scores,
    settlement_metrics,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_training import (
    FEATURE_NAMES,
    PRODUCTS,
    feature_frame,
    train_artifact,
    validate_source_window,
    write_artifact,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import MBC_AGENTS_CONFIG_PATH
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting import (
    DemandForecastRequest,
    DemandSignConvention,
    RidgeForecastProvider,
    SimulationScenarioDataSource,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.ridge import load_ridge_model_artifact


@pytest.fixture
def config():
    return json.loads(MBC_AGENTS_CONFIG_PATH.read_text())


@pytest.fixture
def scenario():
    index = pd.date_range("2024-10-01", periods=32 * 1440, freq="min", tz="UTC")
    phase = np.arange(len(index)) / 1440
    return pd.DataFrame({"load": -2 - np.sin(phase), "t_amb": 10 + np.cos(phase)}, index=index)


@pytest.mark.parametrize("provider", ["current", "persistence", "oracle"])
def test_selection_changes_only_selected_provider(config, provider):
    before = copy.deepcopy(config)
    result = provider_configuration(config, provider, SELECTED_AGENTS, None, "2024-11-01 00:00")
    expected = copy.deepcopy(config)
    if provider != "current":
        for agent in expected["agents"]:
            if agent["name"] in SELECTED_AGENTS:
                agent["config"]["model_config"]["model_parameters"]["forecast_provider"] = PROVIDERS[provider]
    assert result == expected
    assert config == before


@pytest.mark.parametrize("agents", [("HeatPump1System",), ("unknown",), ()])
def test_invalid_target_rejected(config, agents):
    with pytest.raises(ValueError, match=r"consumer|unique"):
        provider_configuration(config, "persistence", agents, None, "2024-11-01")


def test_training_cannot_see_evaluation_targets(scenario):
    cutoff = pd.Timestamp("2024-11-01", tz="UTC")
    original = train_artifact(scenario, "load", cutoff, source_hash="test")
    changed = scenario.copy()
    changed.loc[changed.index >= cutoff, ["load", "t_amb"]] = 1e9
    assert train_artifact(changed, "load", cutoff, source_hash="test") == original
    assert len(original["products"]) == 4
    for product in original["products"]:
        assert pd.Timestamp(product["last_target_end_utc"]) <= cutoff
        assert pd.Timestamp(product["last_issue_utc"]) < cutoff


def test_source_window_rejects_missing_required_minute_but_ignores_later_irregularity(scenario):
    start = pd.Timestamp("2024-10-10", tz="UTC")
    end = pd.Timestamp("2024-10-11", tz="UTC")
    later = pd.DataFrame({"load": [0], "t_amb": [0]}, index=[pd.Timestamp("2025-02-14 16:58:08", tz="UTC")])
    validate_source_window(pd.concat([scenario, later]), start, end)
    with pytest.raises(ValueError, match="Incomplete 60 s"):
        validate_source_window(scenario.drop(start + pd.Timedelta(minutes=10)), start, end)


def test_chronological_targets_are_exact_half_open_means(scenario):
    cutoff = pd.Timestamp("2024-11-01", tz="UTC")
    artifact = train_artifact(scenario, "load", cutoff, source_hash="test")
    for product in artifact["products"]:
        first = pd.Timestamp(product["first_issue_utc"])
        last = pd.Timestamp(product["last_issue_utc"])
        means = []
        for issue in pd.date_range(first, last, freq="15min"):
            start = issue + pd.Timedelta(seconds=product["lead_time_s"])
            end = start + pd.Timedelta(seconds=product["product_duration_s"])
            values = scenario.loc[(scenario.index >= start) & (scenario.index < end), "load"]
            means.append(values.mean())
        assert product["intercept"] == pytest.approx(np.mean(means), abs=1e-12)


def test_provider_environment_restores_all_inputs_and_removes_temporary_config(config, tmp_path, monkeypatch):
    keys = ("MBC_AGENTS_CONFIG_PATH", "MBC_SCENARIO_DATA_DIR", "MBC_EXPECT_MODE", "MBC_BIDDING_LOG_PATH")
    for key in keys:
        monkeypatch.setenv(key, f"previous-{key}")
    previous = {key: os.environ[key] for key in keys}
    paths = []

    def fail():
        with evaluate.forecast_environment(config, "persistence", tmp_path / "bid.csv"):
            temporary = Path(os.environ["MBC_AGENTS_CONFIG_PATH"])
            paths.append(temporary)
            assert json.loads(temporary.read_text()) == config
            assert os.environ["MBC_EXPECT_MODE"] == "sim"
            raise RuntimeError("simulated failure")

    with pytest.raises(RuntimeError, match="simulated failure"):
        fail()
    assert {key: os.environ[key] for key in keys} == previous
    assert not paths[0].exists()


def test_current_environment_uses_canonical_file(config, tmp_path, monkeypatch):
    monkeypatch.delenv("MBC_AGENTS_CONFIG_PATH", raising=False)
    with evaluate.forecast_environment(config, "current", tmp_path / "bid.csv"):
        assert os.environ["MBC_AGENTS_CONFIG_PATH"] == str(MBC_AGENTS_CONFIG_PATH)
    assert "MBC_AGENTS_CONFIG_PATH" not in os.environ


@pytest.mark.parametrize(("duration", "lead"), PRODUCTS)
def test_training_features_match_existing_runtime_provider(scenario, tmp_path, duration, lead):
    cutoff = pd.Timestamp("2024-11-01", tz="UTC")
    path = tmp_path / "ridge.json"
    write_artifact(path, train_artifact(scenario, "load", cutoff, source_hash="test"))
    seconds = (scenario.index - scenario.index[0]).total_seconds()

    class Source:
        def __init__(self, signal):
            self.frame = pd.DataFrame({"value": scenario[signal].to_numpy()}, index=seconds)

        def get_values(self, start_time, end_time):
            return self.frame.loc[(self.frame.index >= start_time) & (self.frame.index < end_time)]

    provider = RidgeForecastProvider(
        SimulationScenarioDataSource(historical_sources={"load": Source("load"), "t_amb": Source("t_amb")}),
        load_ridge_model_artifact(path),
        demand_signal="load",
        sign_convention=DemandSignConvention.NEGATIVE_FOR_CONSUMPTION,
    )
    request = DemandForecastRequest(
        agent_id="test",
        signal_id="load",
        issued_at_s=(cutoff - scenario.index[0]).total_seconds(),
        product_duration_s=duration,
        lead_time_s=lead,
    )
    actual, information_cutoff = provider._feature_row(request)
    expected = feature_frame(scenario, "load", lead).loc[cutoff, list(FEATURE_NAMES)].to_numpy()
    np.testing.assert_allclose(actual, expected, atol=1e-10, rtol=0)
    assert information_cutoff <= request.issued_at_s
    assert np.isfinite(provider.predict(request).point_kw)


def test_training_rejects_injection_target(scenario):
    scenario["load"] = scenario["load"].abs()
    with pytest.raises(ValueError, match="positive thermal injections"):
        train_artifact(scenario, "load", pd.Timestamp("2024-11-01", tz="UTC"), source_hash="test")


def test_ridge_switch_rejects_future_training(config, tmp_path):
    for agent in config["agents"]:
        if agent["name"] in SELECTED_AGENTS:
            (tmp_path / f"{agent['name']}.json").write_text(
                json.dumps(
                    {
                        "training_cutoff_utc": "2024-11-02T00:00:00Z",
                        "target_signal": agent["config"]["model_config"]["model_parameters"]["demand_signal"],
                    }
                )
            )
    with pytest.raises(ValueError, match="later than evaluation"):
        provider_configuration(config, "ridge", SELECTED_AGENTS, tmp_path, "2024-11-01")


def test_balancing_sums_component_period_absolute_not_net():
    config = {
        "agents": [
            {"name": n, "type": kind, "config": {"base_config": {"connections_markets": [net]}}}
            for n, kind, net in (
                ("load", "consumer", "HNHT"),
                ("store", "storage", "HNHT"),
                ("operator", "system_operator", "HNHT"),
                ("other", "consumer", "HNLT"),
            )
        ]
    }
    records = []
    for net in ("HNHT", "HNLT"):
        for start, sign in ((0, 1), (900, -1)):
            row = {"market_id": net, "settlement_start_s": start, "settlement_end_s": start + 900}
            for name, value in (("load", 2), ("store", 100), ("operator", 0), ("other", 5)):
                row.update(
                    {
                        f"settled_balancing_energy_{name}": sign * value,
                        f"settled_buy_{name}": 3,
                        f"settled_sell_{name}": 3,
                    }
                )
            records.append(row)
    metrics = settlement_metrics(pd.DataFrame(records), config, ("load",))
    assert metrics["HNHT"]["forecast_consumer_balancing_kwh"] == 4
    assert metrics["HNHT"]["structural_balancing_kwh"] == 200
    assert metrics["HNHT"]["balancing_gross_kwh"] == 204
    assert metrics["HNHT"]["cleared_buy_kwh"] == 18
    assert metrics["HNHT"]["cleared_sell_kwh"] == 18
    assert metrics["HNLT"]["forecast_consumer_balancing_kwh"] == 0
    assert metrics["HNLT"]["unchanged_consumer_balancing_kwh"] == 10


def test_forecast_log_preserves_horizon_and_network(config):
    rows = []
    name = SELECTED_AGENTS[0]
    for duration, lead in PRODUCTS:
        row = {
            "market_id": "HNHT",
            "record_type": "clearing",
            "scenario_time": 10000,
            "product_type": duration,
            "lead_time": lead,
        }
        row.update(
            {
                f"{k}_{name}": v
                for k, v in {
                    "forecast_point_kw": -2,
                    "actual_target_kw": -3,
                    "forecast_information_cutoff_s": 9940,
                    "forecast_provider_id": "persistence",
                    "forecast_status": "ok",
                    "forecast_target_start_s": 10000 + lead,
                    "forecast_target_end_s": 10000 + lead + duration,
                    "forecast_market_demand_kw": 2,
                }.items()
            }
        )
        rows.append(row)
    records = forecast_records(pd.DataFrame(rows), config, (name,))
    assert len(records) == 4
    assert set(zip(records.product_duration_s, records.lead_time_s, strict=True)) == set(PRODUCTS)
    assert (records.error_kw == 1).all()
    assert len(forecast_scores(records)) == 8
    assert json.loads(json.dumps(forecast_scores(records), allow_nan=False)) == forecast_scores(records)
    rows[0][f"forecast_information_cutoff_s_{name}"] = 10001
    with pytest.raises(ValueError, match="after issue"):
        forecast_records(pd.DataFrame(rows), config, (name,))


def test_baseline_gate_rejects_changed_allocation(tmp_path):
    left, right = tmp_path / "left", tmp_path / "right"
    for directory in (left, right):
        directory.mkdir()
        pd.DataFrame({"action": [0, 1], "boolean_state": [False, True]}).to_csv(
            directory / "baseline_000-01_episode.csv",
            sep=";",
            index=False,
        )
        pd.DataFrame({"allocation": [2.0]}).to_csv(directory / "baseline_bidding_log.csv", index=False)
        (directory / "baseline_000-01_episode_evaluation.json").write_text('{"value": 1}')
    assert baseline_gate(left, right)["passed"]
    pd.DataFrame({"allocation": [3.0]}).to_csv(right / "baseline_bidding_log.csv", index=False)
    with pytest.raises(RuntimeError, match="allocation"):
        baseline_gate(left, right)


def test_runner_command_and_zero_reference_change(tmp_path):
    command = evaluation_command("test", "F2", "ridge", tmp_path)
    assert command[command.index("--duration-hours") + 1] == "24"
    assert command[command.index("--forecast-provider") + 1] == "ridge"
    assert command.count("--forecast-agent") == 3
    assert command[command.index("--series-name") + 1] == "F2"
    assert command[command.index("--results-subdir") + 1] == "test/per_run"
    assert relative_changes({"x": 2, "zero": 1}, {"x": 1, "zero": 0}) == {"x": 100, "zero": None}
