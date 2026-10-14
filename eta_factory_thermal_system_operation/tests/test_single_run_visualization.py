"""Native result detection and evidence-capability regressions, without simulation."""

import hashlib
import json
import socket
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.plot_results import generate_report
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.plot_single_run import _plot_market
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.visualization_adapter import (
    AUDIT_SERIES,
    BOILER_SERIES,
    FORECAST_SERIES,
    CoupledArtifactReader,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.visualization_run_adapter import (
    _start_timestamp,
    detect_input_mode,
    discover_runs,
)
from eta_factory_thermal_system_operation.utils.visualization.artifacts import data_hash
from eta_factory_thermal_system_operation.utils.visualization.contracts import PlotStyle


def test_single_categorical_balance_is_not_clipped_as_time(run_root):
    data = CoupledArtifactReader(run_root).load_single_run()
    figures = {}

    def capture(figure, name, **details):
        figures[name] = (figure, details)

    _plot_market(data, capture, lambda *args: None, PlotStyle(), (0, 3600))
    figure, details = figures["market/cohort_balance"]
    assert details["time_axis"] is False
    for axis in figure.axes:
        for bar in axis.patches:
            assert axis.get_xlim()[0] <= bar.get_x()
            assert axis.get_xlim()[1] >= bar.get_x() + bar.get_width()


def write_run(root, name="sample", *, market=True, evaluation=True, forecasts=True, info=True):
    series = root / "series"
    series.mkdir(parents=True, exist_ok=True)
    episode = pd.DataFrame(
        {
            "hour": np.r_[0, np.arange(20) * 0.05],
            "bProductionModeActivated": 0,
            "bHeatingModeActivated": 1,
            "HNHT_localState_fUpperTemperature": 60,
            "HNHT_localState_fMidTemperature": 55,
            "HNHT_localState_fLowerTemperature": 50,
            "HNLT_localState_fUpperTemperature": 43,
            "HNLT_localState_fMidTemperature": 40,
            "HNLT_localState_fLowerTemperature": 37,
            "HNHT_CHP1System_CHP_bStatusOn": 0,
            "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate": 0,
        }
    )
    episode.to_csv(series / f"{name}_000-01_episode.csv", sep=";", decimal=",", index=False)
    if info:
        (series / f"{name}_info.json").write_text(
            json.dumps(
                {
                    "series": "series",
                    "name": name,
                    "setup": {"agent_import": "native.coupled.MBC"},
                    "settings": {
                        "sampling_time": 180,
                        "episode_duration": 3600,
                        "scenario_time_begin": "datetime.datetime(2024, 11, 1, 0, 0)",
                        "seed": 123,
                        "agent": {"boiler_dispatch_mode": "fixed_temperature"},
                    },
                }
            )
        )
    if evaluation:
        (series / f"{name}_000-01_episode_evaluation.json").write_text(
            json.dumps(
                {
                    "costs": {"costs_total": {"value": 7.5, "unit": "Euro"}},
                }
            )
        )
    if market:
        rows = []
        for network in ("HNHT", "HNLT"):
            for time, duration, lead in [(i * 900, 900, 0) for i in range(4)] + [
                (0, 3600, 0),
                (0, 3600, 3600),
                (0, 3600, 7200),
                (3600, 900, 0),
            ]:
                terminal = time == 3600
                completed = duration == 900 and time > 0
                row = {
                    "market_id": network,
                    "record_type": "terminal_reconstruction" if terminal else "clearing",
                    "time": time,
                    "scenario_time": 1000 + time,
                    "product_type": duration,
                    "lead_time": lead,
                    "clearing_price": np.nan if terminal else 0.1,
                    "settlement_start_s": time - 900 if completed else np.nan,
                    "settlement_end_s": time if completed else np.nan,
                    "settlement_status": "reconstructed_no_price" if terminal else "completed",
                }
                for agent in ("StaticHeatingSystem", "InnerCapillaryTubeMatsSystem", "HeatPump1System"):
                    for prefix in ("buy_bid", "sell_bid", "cleared_buy", "cleared_sell", "settled_buy", "settled_sell"):
                        row[f"{prefix}_{agent}"] = 1.0 if "buy" in prefix else 0.0
                    for prefix in ("settled_real_energy_pos", "settled_real_energy_neg", "settled_balancing_energy"):
                        row[f"{prefix}_{agent}"] = 0.0
                    row[f"settled_balancing_price_{agent}"] = np.nan if terminal else 0.1
                if forecasts:
                    for agent in ("StaticHeatingSystem", "InnerCapillaryTubeMatsSystem"):
                        values = {
                            "forecast_point_kw": -2.0,
                            "actual_target_kw": -3.0,
                            "forecast_provider_id": "persistence",
                            "forecast_information_cutoff_s": 1000 + time - 60,
                            "forecast_target_start_s": 1000 + time + lead,
                            "forecast_target_end_s": 1000 + time + lead + duration,
                        }
                        for key, value in values.items():
                            row[f"{key}_{agent}"] = value
                rows.append(row)
        pd.DataFrame(rows).to_csv(series / f"{name}_bidding_log.csv", index=False)
    return series


@pytest.fixture
def run_root(tmp_path):
    write_run(tmp_path)
    return tmp_path


@pytest.mark.parametrize("nested", [True, False])
def test_native_run_root_detection(run_root, nested):
    root = run_root if nested else run_root / "series"
    assert detect_input_mode(root) == "single-run"
    assert len(discover_runs(root)) == 1
    data = CoupledArtifactReader(root).load_single_run()
    assert data.context.variant == "sample"
    assert data.context.seed == 123
    assert data.duration_s == 3600
    assert data.provenance["controller"] == "native.coupled.MBC"
    assert data.provenance["settlement_counts"] == {"HNHT": 4, "HNLT": 4}
    assert len(data.views["dispatch"].frame) == 8 * 20
    assert data.views["kpis"].frame.value.iloc[0] == 7.5
    assert data.context.start_utc == pd.Timestamp("2024-11-01", tz="UTC")


def test_ambiguous_multiple_runs_and_selector(run_root):
    write_run(run_root, "second")
    with pytest.raises(ValueError, match=r"found 2.*|sample|second") as error:
        CoupledArtifactReader(run_root).load_single_run()
    assert "sample_000-01_episode.csv" in str(error.value)
    assert "second_000-01_episode.csv" in str(error.value)
    assert CoupledArtifactReader(run_root).load_single_run(run_name="second").context.variant == "second"


def test_plot_outputs_not_candidates(run_root):
    target = run_root / "series/plots/old"
    target.mkdir(parents=True)
    (target / "phantom_000-01_episode.csv").write_text("not native")
    assert len(discover_runs(run_root)) == 1


def test_episode_only_optional_artifacts(tmp_path):
    write_run(tmp_path, market=False, evaluation=False)
    data = CoupledArtifactReader(tmp_path).load_single_run()
    assert set(data.views) == {"dispatch", "powers", "temperatures"}
    assert "market" in data.missing
    assert "forecast" in data.missing
    assert "kpis" in data.missing
    assert "collapse" in data.missing


def test_missing_info_does_not_guess_clock(tmp_path):
    write_run(tmp_path, info=False)
    with pytest.raises(ValueError, match="cannot be guessed from hour"):
        CoupledArtifactReader(tmp_path).load_single_run()


def test_recorded_forecast_truth_and_future_horizon(run_root):
    data = CoupledArtifactReader(run_root).load_single_run()
    forecast = data.views["forecast"].frame
    assert len(forecast) == 14
    assert forecast.end_s.max() == 10800  # saved truth extends past the physical 1 h run
    assert set(forecast.provider) == {"persistence"}
    assert forecast.actual_kw.eq(-3).all()
    assert data.provenance["forecast_scored_rows"] == 14


def test_optional_forecasts_absent(tmp_path):
    write_run(tmp_path, forecasts=False)
    data = CoupledArtifactReader(tmp_path).load_single_run()
    assert "forecast" not in data.views
    assert "forecast_scores" not in data.views
    assert "clearing" in data.views


def test_no_false_requested_selected_or_comparison_evidence(run_root):
    data = CoupledArtifactReader(run_root).load_single_run()
    stages = {spec.stage for view in data.views.values() for spec in view.specs.values()}
    assert "REQUESTED" not in stages
    assert "SELECTED" not in stages
    assert "REPLAYED" not in stages
    assert "actions" not in data.views
    assert "boiler_mechanism_comparison" in data.missing
    assert "cross_provider_comparison" in data.missing
    assert (
        data.views["dispatch"].frame[data.views["dispatch"].frame.component == "CHP2System"].state.eq("unknown").all()
    )


def test_terminal_not_a_clearing_and_network_sides_separate(run_root):
    data = CoupledArtifactReader(run_root).load_single_run()
    assert data.views["clearing"].frame.issue_s.max() == 2700
    for network in ("HNHT", "HNLT"):
        periods = data.views["settlements"].frame
        assert len(periods[(periods.network == network) & (periods.agent == "HeatPump1System")]) == 4
    assert set(data.views["settlements"].frame.network) == {"HNHT", "HNLT"}


def test_no_terminal_saved_means_no_invented_last_settlement(run_root):
    path = run_root / "series/sample_bidding_log.csv"
    frame = pd.read_csv(path)
    frame[frame.record_type != "terminal_reconstruction"].to_csv(path, index=False)
    data = CoupledArtifactReader(run_root).load_single_run()
    assert data.provenance["settlement_counts"] == {"HNHT": 3, "HNLT": 3}
    assert data.provenance["expected_complete_settlement_periods"] == 4


def test_causal_forecast_cutoff_still_checked(run_root):
    path = run_root / "series/sample_bidding_log.csv"
    frame = pd.read_csv(path)
    frame.loc[0, "forecast_information_cutoff_s_StaticHeatingSystem"] = frame.loc[0, "scenario_time"] + 1
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="Causal forecast"):
        CoupledArtifactReader(run_root).load_single_run()


def test_unknown_trader_topology_is_not_guessed(run_root):
    path = run_root / "series/sample_bidding_log.csv"
    frame = pd.read_csv(path)
    frame["buy_bid_Mystery"] = 0.0
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="Unknown native trader topology"):
        CoupledArtifactReader(run_root).load_single_run()


def test_native_start_parser_never_executes_text():
    with pytest.raises((ValueError, SyntaxError)):
        _start_timestamp("datetime.datetime(__import__('os').system('invalid'))")
    with pytest.raises(ValueError, match="Unsupported serialized"):
        _start_timestamp("datetime.datetime()")


def test_single_recipe_generated_skipped_manifest_and_source_hashes(run_root, monkeypatch):
    def import_guard(*args, **kwargs):
        raise AssertionError("network")

    monkeypatch.setattr(socket.socket, "connect", import_guard)
    original = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in run_root.rglob("*") if p.is_file()}
    manifest_path = generate_report(run_root, recipe_version=2, recipe_id="fixture", window_s=(0, 3600))
    manifest = json.loads(manifest_path.read_text())
    assert manifest["input_mode"] == "single-run"
    assert manifest["native_provenance"]["run_name"] == "sample"
    assert manifest["native_provenance"]["duration_s"] == 3600
    generated = {entry["name"] for entry in manifest["figures"]}
    assert {"market/timeline_HNHT", "market/timeline_HNLT", "physical/dispatch", "kpis/official"} <= generated
    assert "forecast/horizons_mae_kw" in generated
    skipped = {entry["name"]: entry["reason"] for entry in manifest["skipped_figures"]}
    assert "comparison/providers" in skipped
    assert "actions/collapse" in skipped
    assert "actions/boiler_C0_C1" in skipped
    assert all("EXP-2026-10-09" not in source for source in manifest["source_artifacts"])
    assert manifest["source_files_unchanged"]
    assert {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in map(Path, original)} == original


def test_native_default_window_and_missing_figures_report(tmp_path):
    write_run(tmp_path, market=False, evaluation=False, forecasts=False)
    path = generate_report(tmp_path, recipe_version=2, recipe_id="partial")
    manifest = json.loads(path.read_text())
    assert manifest["selected_time_window_s"] == [0, 3600]
    assert {"market/timelines_bids_products", "kpis/official"} <= {
        entry["name"] for entry in manifest["skipped_figures"]
    }


def test_single_input_requires_v2(run_root):
    with pytest.raises(ValueError, match="requires --recipe-version 2"):
        generate_report(run_root)


def test_historical_mode_detection_and_incomplete_cohort(tmp_path):
    for folder, filename in (
        (FORECAST_SERIES, "manifest.json"),
        (AUDIT_SERIES, "provenance.json"),
        (BOILER_SERIES, "manifest.json"),
    ):
        directory = tmp_path / folder
        directory.mkdir()
        (directory / filename).write_text("{}")
    assert detect_input_mode(tmp_path) == "cohort"
    (tmp_path / BOILER_SERIES / "manifest.json").unlink()
    with pytest.raises(ValueError, match="Incomplete historical cohort"):
        detect_input_mode(tmp_path)
    assert detect_input_mode(tmp_path, input_mode="single-run") == "single-run"


def test_existing_cohort_views_remain_identical_to_v2_manifest():
    root = Path(__file__).parents[1] / "eta_heating_networks/results"
    previous = root / FORECAST_SERIES / "plots/v2-ready/plot_manifest.json"
    if not previous.exists():
        pytest.skip("External validated historical artifacts are not version controlled")
    assert detect_input_mode(root) == "cohort"
    data = CoupledArtifactReader(root).load_v2()
    expected = json.loads(previous.read_text())["plot_data_hashes"]
    views = {
        "clearing": data.baseline.clearing,
        "settlements": data.baseline.settlements,
        "actions": data.baseline.actions,
        "boiler_actions": data.baseline.boiler_actions,
        "boiler_periods": data.baseline.boiler_periods,
        "dispatch": data.dispatch,
        "powers": data.powers,
        "temperatures": data.temperatures,
        "collapse": data.collapse,
    }
    assert {name: data_hash(view) for name, view in views.items()} == expected


def test_real_smoke_uses_smoke_artifacts_only():
    root = Path(__file__).parents[1] / "eta_heating_networks/results/SMOKE-2026-10-14-mbc-viz"
    if not root.exists():
        pytest.skip("Native smoke artifacts are external")
    data = CoupledArtifactReader(root).load_single_run()
    assert data.context.variant == "persistence_c0_1h"
    assert data.duration_s == 3600
    assert data.provenance["settlement_counts"] == {"HNHT": 4, "HNLT": 4}
    assert all(path.is_relative_to(root) for path in data.sources)
    assert len(data.views["dispatch"].frame) == 160
    assert data.views["powers"].frame.endpoint_s.max() == 3600
    assert data.provenance["forecast_providers_by_agent"]["InnerCapillaryTubeMatsSystem"] == ["persistence"]
