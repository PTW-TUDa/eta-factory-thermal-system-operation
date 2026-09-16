from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.holdout import (
    CONFIG_PATH,
    EvaluationWindow,
    HoldoutConfigError,
    load_config,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.holdout_cli import (
    _di3_vs_di1,
    _registered_provenance,
    _summary,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.holdout_runtime import (
    _forecast_metrics,
    build_manifest,
    evaluation_command,
    smoke_config,
    write_manifest,
)


def test_registered_matrix_has_three_independent_windows_and_three_modes():
    config = load_config(CONFIG_PATH)

    assert [window.id for window in config.windows] == ["W01", "W02", "W03"]
    assert all(window.duration_days == 14 for window in config.windows)
    assert [mode.id for mode in config.modes] == ["DI-0", "DI-1", "DI-3"]
    assert len(config.expand_runs()) == 9
    assert not any(
        left.overlaps(right) for index, left in enumerate(config.windows) for right in config.windows[index + 1 :]
    )


def test_config_rejects_duplicate_window_ids(tmp_path):
    raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    raw["evaluation_windows"][1]["id"] = raw["evaluation_windows"][0]["id"]
    path = tmp_path / "duplicate.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(HoldoutConfigError, match="duplicate window ids"):
        load_config(path)


def test_config_rejects_overlapping_windows(tmp_path):
    raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    raw["evaluation_windows"][1]["start"] = "2025-04-10T00:00:00Z"
    path = tmp_path / "overlap.json"
    path.write_text(json.dumps(raw), encoding="utf-8")

    with pytest.raises(HoldoutConfigError, match="overlaps another evaluation window"):
        load_config(path)


def test_manifest_contains_required_reproducibility_metadata():
    config = load_config(CONFIG_PATH)
    provenance = {
        "eftso_commit": "abc",
        "scenario_sha256": "scenario",
        "model_artifact_sha256": "model",
        "fmu_artifact_sha256": "fmu",
    }

    manifest = build_manifest(config, provenance)

    assert manifest["configuration"]["network_context"] == "HNHT"
    assert manifest["configuration"]["sampling_time_s"] == 180
    assert len(manifest["configuration"]["evaluation_windows"]) == 3
    assert manifest["provenance"] == provenance
    assert len(manifest["execution"]["run_order"]) == 9


def test_window_rejects_non_whole_day_duration():
    window = EvaluationWindow(
        "invalid",
        datetime(2025, 1, 1, tzinfo=UTC),
        datetime(2025, 1, 2, 1, tzinfo=UTC),
    )

    with pytest.raises(HoldoutConfigError, match="whole-day"):
        _ = window.duration_days


def test_smoke_command_is_one_day_di3_and_includes_scenario_buffer():
    config = smoke_config(load_config(CONFIG_PATH))
    run = config.expand_runs()[0]
    command = evaluation_command(config, run)

    assert len(config.expand_runs()) == 1
    assert run.mode.id == "DI-3"
    assert command[command.index("--duration-days") + 1] == "1"
    assert command[command.index("--scenario-end") + 1] == "2025-04-02 00:03"
    assert command[command.index("--forecast-provider") + 1] == "ridge_regression"


def test_aggregate_only_preserves_registered_simulation_commit(tmp_path):
    path = tmp_path / "manifest.json"
    registered = {
        "eftso_commit": "simulation-commit",
        "scenario_sha256": "scenario",
        "model_artifact_sha256": "model",
        "fmu_artifact_sha256": "fmu",
    }
    path.write_text(json.dumps({"provenance": registered}), encoding="utf-8")
    current = registered | {"eftso_commit": "aggregation-commit"}

    assert _registered_provenance(path, current) == registered

    with pytest.raises(RuntimeError, match="scenario_sha256"):
        _registered_provenance(path, current | {"scenario_sha256": "changed"})


def test_manifest_refuses_changed_preregistration(tmp_path):
    path = tmp_path / "manifest.json"
    original = {
        "schema_version": 1,
        "configuration": {"experiment_id": "fixed"},
        "provenance": {"eftso_commit": "abc"},
        "execution": {"run_order": ["w01_di3"]},
    }
    write_manifest(path, original)
    write_manifest(path, original | {"created_at_utc": "ignored-on-repeat"})

    changed = original | {"configuration": {"experiment_id": "changed"}}
    with pytest.raises(RuntimeError, match="manifest differs"):
        write_manifest(path, changed)


def test_forecast_metrics_calculate_errors_fallbacks_and_causality():
    agent = "StaticHeatingSystem"
    rows = [
        {
            "scenario_time": "100",
            f"forecast_point_kw_{agent}": "10",
            f"actual_target_kw_{agent}": "8",
            f"forecast_status_{agent}": "ok",
            f"forecast_fallback_from_{agent}": "",
            f"forecast_information_cutoff_s_{agent}": "100",
            f"interval_balancing_energy_{agent}": "-2",
        },
        {
            "scenario_time": "200",
            f"forecast_point_kw_{agent}": "4",
            f"actual_target_kw_{agent}": "8",
            f"forecast_status_{agent}": "fallback",
            f"forecast_fallback_from_{agent}": "ridge_regression",
            f"forecast_information_cutoff_s_{agent}": "201",
            f"interval_balancing_energy_{agent}": "4",
        },
    ]

    metrics = _forecast_metrics(rows, agent, oracle=False)

    assert metrics["forecast_count"] == 2
    assert metrics["forecast_mae_kw"] == pytest.approx(3.0)
    assert metrics["forecast_rmse_kw"] == pytest.approx((10.0) ** 0.5)
    assert metrics["forecast_bias_kw"] == pytest.approx(-1.0)
    assert metrics["fallback_count"] == 1
    assert metrics["causal_violation_count"] == 1
    assert metrics["absolute_balancing_energy_sum"] == pytest.approx(6.0)


def test_summary_and_di3_comparison_are_window_based():
    rows = [
        {
            "window_id": "W01",
            "forecast_mode": "DI-1",
            "forecast_provider": "persistence",
            "forecast_mae_kw": 4,
            "forecast_rmse_kw": 5,
            "forecast_bias_kw": 1,
            "fallback_count": 0,
            "causal_violation_count": 0,
        },
        {
            "window_id": "W02",
            "forecast_mode": "DI-1",
            "forecast_provider": "persistence",
            "forecast_mae_kw": 6,
            "forecast_rmse_kw": 7,
            "forecast_bias_kw": 1,
            "fallback_count": 0,
            "causal_violation_count": 0,
        },
        {
            "window_id": "W01",
            "forecast_mode": "DI-3",
            "forecast_provider": "ridge_regression",
            "forecast_mae_kw": 3,
            "forecast_rmse_kw": 4,
            "forecast_bias_kw": 0,
            "fallback_count": 0,
            "causal_violation_count": 0,
        },
        {
            "window_id": "W02",
            "forecast_mode": "DI-3",
            "forecast_provider": "ridge_regression",
            "forecast_mae_kw": 9,
            "forecast_rmse_kw": 10,
            "forecast_bias_kw": 0,
            "fallback_count": 0,
            "causal_violation_count": 0,
        },
    ]

    summary = {row["forecast_mode"]: row for row in _summary(rows)}
    comparison = _di3_vs_di1(rows)

    assert summary["DI-1"]["mae_mean_kw"] == pytest.approx(5.0)
    assert summary["DI-3"]["mae_median_kw"] == pytest.approx(6.0)
    assert comparison[0]["di3_relative_mae_improvement"] == pytest.approx(0.25)
    assert comparison[1]["di3_better_than_di1"] is False
