"""Semantic plotting regressions, not brittle pixel-perfect comparisons."""

from __future__ import annotations

import ast
import json
from dataclasses import replace
from pathlib import Path

import matplotlib as mpl
import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.utils.evaluation_utils.results import EpisodeResult, EvaluationResult
from eta_factory_thermal_system_operation.utils.visualization.actions import (
    plot_bid_to_action_timeline,
    plot_requested_vs_delivered,
)
from eta_factory_thermal_system_operation.utils.visualization.artifacts import ArtifactExporter, data_hash
from eta_factory_thermal_system_operation.utils.visualization.comparison import metrics_from_result, plot_kpi_comparison
from eta_factory_thermal_system_operation.utils.visualization.contracts import (
    ActionTraceView,
    ClearingView,
    ForecastView,
    KPIView,
    PeriodEnergyView,
    PlotStyle,
    RunContext,
    SettlementView,
    SignalSpec,
    Stage,
)
from eta_factory_thermal_system_operation.utils.visualization.forecast import (
    forecast_scores,
    plot_forecast_horizon_heatmap,
    plot_forecast_timeline,
)
from eta_factory_thermal_system_operation.utils.visualization.market import balancing_summary, plot_market_balance
from eta_factory_thermal_system_operation.utils.visualization.style import variant_identity
from eta_factory_thermal_system_operation.utils.visualization.validation import episode_intervals, select


@pytest.fixture
def context():
    return RunContext("test", "standard", "F2", "baseline", "fixture", pd.Timestamp("2024-11-01", tz="UTC"), 180)


def signal(unit="kW", kind="power", stage=Stage.DERIVED, evidence="derived"):
    return SignalSpec(unit, kind, stage, "delivery_interval", evidence)


@pytest.fixture
def forecast():
    frame = (
        pd.DataFrame(
            [
                {
                    "variant": variant,
                    "network": network,
                    "agent": agent,
                    "issue_s": issue,
                    "start_s": issue + lead,
                    "end_s": issue + lead + duration,
                    "duration_s": duration,
                    "lead_s": lead,
                    "actual_kw": -2.0,
                    "prediction_kw": -3.0,
                    "provider": "fixture",
                }
                for variant in ("F1", "F2")
                for network, agent in (("hot", "A"), ("cold", "B"))
                for duration, lead in ((900, 0), (3600, 3600))
                for issue in (0, 3600)
            ]
        )
        .sort_values(list(ForecastView.identity))
        .reset_index(drop=True)
    )
    return ForecastView(frame, {"actual_kw": signal(), "prediction_kw": signal()})


@pytest.mark.parametrize(
    ("kind", "unit"),
    [
        ("power", "kWh"),
        ("interval_energy", "kW"),
        ("temperature", "EUR"),
        ("price", "EUR"),
        ("cost", "EUR/kWh"),
        ("boolean", "degC"),
    ],
)
def test_incompatible_units(kind, unit):
    with pytest.raises(ValueError, match="Incompatible"):
        signal(unit, kind)


@pytest.mark.parametrize("unit", ["degC", "K"])
def test_temperature_units_explicit(unit):
    assert signal(unit, "temperature").unit == unit


def test_selected_cannot_be_backfilled():
    with pytest.raises(ValueError, match="SELECTED"):
        signal("degC", "temperature", Stage.SELECTED, "written")


def test_context_requires_timezone(context):
    with pytest.raises(ValueError, match="timezone"):
        replace(context, start_utc=pd.Timestamp("2024-11-01"))


def test_forecast_required_columns(forecast):
    with pytest.raises(ValueError, match="Missing required"):
        ForecastView(forecast.frame.drop(columns="lead_s"), forecast.specs)


def test_forecast_sort_duplicates_and_clock(forecast):
    with pytest.raises(ValueError, match="sorted"):
        ForecastView(forecast.frame.iloc[::-1], forecast.specs)
    with pytest.raises(ValueError, match="duplicated"):
        ForecastView(pd.concat([forecast.frame, forecast.frame]), forecast.specs)
    wrong = forecast.frame.copy()
    wrong.loc[0, "start_s"] += 60
    with pytest.raises(ValueError, match="window"):
        ForecastView(wrong, forecast.specs)


@pytest.mark.parametrize(("column", "value"), [("issue_s", np.nan), ("lead_s", -1), ("duration_s", 0)])
def test_invalid_forecast_clock(forecast, column, value):
    wrong = forecast.frame.copy()
    wrong.loc[0, column] = value
    with pytest.raises(ValueError, match=r"clock|lead|duration|identity"):
        ForecastView(wrong, forecast.specs)


def test_forecast_scores_do_not_count_missing_pairs(forecast):
    wrong = forecast.frame.copy()
    wrong.loc[0, "prediction_kw"] = np.nan
    with pytest.raises(ValueError, match="complete"):
        forecast_scores(ForecastView(wrong, forecast.specs))


def test_forecast_filter_values_order_and_no_mutation(forecast):
    before = forecast.frame.copy(deep=True)
    mpl.get_backend()  # Resolve Matplotlib's lazy sentinel before comparing rc state.
    rc = mpl.rcParams.copy()
    figure = plot_forecast_timeline(forecast, network="cold", agent="B", duration_s=3600, lead_s=3600, variants=("F2",))
    assert len(figure.axes) == 1
    axis = figure.axes[0]
    assert "[kW]" in axis.get_ylabel()
    assert "Delivery" in axis.get_xlabel()
    assert len(axis.lines) == 2
    assert axis.lines[0].get_xdata()[0] == 1
    assert axis.lines[0].get_ydata()[0] == -3
    assert axis.lines[1].get_ydata()[0] == -2
    pd.testing.assert_frame_equal(before, forecast.frame)
    assert mpl.rcParams == rc


def test_forecast_heatmap_scores_counts(forecast):
    scores = forecast_scores(forecast)
    assert scores.mae_kw.eq(1).all()
    assert scores.rmse_kw.eq(1).all()
    assert scores["count"].eq(2).all()
    figure = plot_forecast_horizon_heatmap(forecast, variants=("F2",))
    assert len(figure.axes) == 2  # heatmap and unit-aware colorbar
    np.testing.assert_allclose(figure.axes[0].images[0].get_array(), 1)


def test_empty_forecast(forecast):
    empty = ForecastView(forecast.frame.iloc[:0], forecast.specs)
    figure = plot_forecast_timeline(empty, network="cold", agent="B", duration_s=900, lead_s=0)
    assert "No forecast" in figure.axes[0].texts[0].get_text()
    assert len(plot_forecast_horizon_heatmap(empty).axes) == 1


def test_reset_480_intervals_ignore_hour():
    native = pd.DataFrame({"hour": np.zeros(481), "value": np.arange(481)})
    intervals = episode_intervals(native, 180, 86400)
    assert len(intervals) == 480
    assert intervals.value.iloc[0] == 1
    assert intervals.time_s.iloc[-1] == 86220
    assert intervals.endpoint_s.iloc[-1] == 86400
    assert "time_s" not in native
    with pytest.raises(ValueError, match="reset"):
        episode_intervals(native.iloc[:-1], 180, 86400)


def test_missing_selected_stays_missing():
    frame = pd.DataFrame(
        {
            "variant": ["F2"],
            "component": ["asset"],
            "time_s": [0],
            "endpoint_s": [180],
            "requested_power_kw": [4.0],
            "written_temperature_c": [65.0],
            "physical_heat_kw": [2.0],
        }
    )
    specs = {
        "requested_power_kw": signal(stage=Stage.REQUESTED, evidence="REPLAYED"),
        "written_temperature_c": signal("degC", "temperature", Stage.WRITTEN, "recorded"),
        "physical_heat_kw": signal(stage=Stage.PHYSICAL, evidence="measured"),
    }
    view = ActionTraceView(frame, specs)
    figure = plot_bid_to_action_timeline(view, component="asset", network="cold", agent="B", duration_s=900, lead_s=0)
    assert len(figure.axes) == 9
    assert not figure.axes[6].lines
    assert "SELECTED evidence unavailable" in figure.axes[6].texts[0].get_text()
    assert figure.axes[4].lines[0].get_xdata()[0] == 0
    assert figure.axes[5].lines[0].get_xdata()[0] == 0.05
    assert "selected_temperature_c" not in view.frame
    for axis in figure.axes[:4]:
        assert "unavailable" in axis.texts[0].get_text()


def test_written_is_not_selected():
    frame = pd.DataFrame(
        {"variant": ["F2"], "component": ["asset"], "time_s": [0], "endpoint_s": [180], "selected_temperature_c": [65]}
    )
    view = ActionTraceView(frame, {"selected_temperature_c": signal("degC", "temperature", Stage.WRITTEN, "recorded")})
    with pytest.raises(ValueError, match="SELECTED"):
        plot_bid_to_action_timeline(view, component="asset", network="cold", agent="B", duration_s=900, lead_s=0)


def test_boolean_is_not_numeric_setpoint():
    frame = pd.DataFrame({"variant": ["F2"], "component": ["asset"], "time_s": [0], "endpoint_s": [180], "on": [65]})
    with pytest.raises(ValueError, match="binary"):
        ActionTraceView(frame, {"on": signal("1", "boolean")})


def test_balancing_gross_does_not_cancel():
    frame = pd.DataFrame(
        [
            {
                "variant": "F2",
                "network": "cold",
                "agent": "B",
                "start_s": start,
                "end_s": start + 900,
                "buy_kwh": 1.0,
                "sell_kwh": 0.0,
                "balance_kwh": balance,
                "physical_injection_kwh": 0.0,
                "physical_withdrawal_kwh": 1.0,
                "cohort": "selected_consumer",
                "status": "completed",
            }
            for start, balance in ((0, 2), (900, -2))
        ]
    )
    view = SettlementView(frame, {"balance_kwh": signal("kWh", "interval_energy")})
    totals = balancing_summary(view)
    assert totals.signed_kwh.iloc[0] == 0
    assert totals.gross_kwh.iloc[0] == 4
    figure = plot_market_balance(view)
    assert figure.axes[0].patches[0].get_height() == 4


def test_period_energy_and_cumulative_not_power():
    frame = pd.DataFrame(
        {
            "variant": ["C1_F2", "C1_F2"],
            "component": ["asset", "asset"],
            "start_s": [0, 900],
            "end_s": [900, 1800],
            "requested_kwh": [1.0, 2.0],
            "delivered_kwh": [0.5, 3.0],
        }
    )
    specs = {
        "requested_kwh": signal("kWh", "interval_energy", Stage.REQUESTED),
        "delivered_kwh": signal("kWh", "interval_energy", Stage.PHYSICAL),
    }
    view = PeriodEnergyView(frame, specs)
    figure = plot_requested_vs_delivered(view, component="asset", variants=("C1_F2",))
    assert len(figure.axes) == 3
    np.testing.assert_allclose(figure.axes[1].lines[0].get_ydata(), [0.5, 1])
    np.testing.assert_allclose(figure.axes[2].lines[0].get_ydata(), [1, 3])
    wrong = PeriodEnergyView(frame, specs | {"delivered_kwh": signal("kWh", "cumulative_energy", Stage.PHYSICAL)})
    with pytest.raises(ValueError, match="Expected"):
        plot_requested_vs_delivered(wrong, component="asset")


def test_long_oracle_provider_label_wraps(forecast):
    figure = plot_forecast_timeline(
        forecast,
        network="cold",
        agent="B",
        duration_s=900,
        lead_s=0,
        style=PlotStyle(labels={"F1": "C0: Oracle: non-deployable perfect foresight: requested"}),
    )
    text = figure.legends[0].get_texts()[0].get_text()
    assert "\n" in text
    assert text.replace("\n", " ") == "C0: Oracle: non-deployable perfect foresight: requested (fixture)"


def test_kpi_units_origins_and_variant_filter():
    frame = pd.DataFrame(
        [
            {"variant": v, "metric": "cost", "value": x, "unit": "EUR", "origin": "official", "scope": "24h"}
            for v, x in (("B0", 4), ("F2", 2))
        ]
    )
    view = KPIView(frame, {})
    figure = plot_kpi_comparison(view, metrics=["cost"], variants=("F2",))
    assert len(figure.axes[0].patches) == 1
    assert figure.axes[0].patches[0].get_height() == 2
    assert "official" in figure.axes[0].get_title()
    wrong = frame.copy()
    wrong.loc[1, "unit"] = "EUR/kWh"
    with pytest.raises(ValueError, match="Incompatible KPI"):
        plot_kpi_comparison(KPIView(wrong, {}), metrics=["cost"])


def test_existing_evaluation_result_reused_without_recalculation(tmp_path):
    result = EvaluationResult(
        scenario="saved",
        seed=42,
        episodes_requested=1,
        settings={},
        episodes=[EpisodeResult(1, 1, {}, {"costs": {"total": {"value": 55.79, "unit": "Euro"}}})],
        summary={},
        report_path=tmp_path / "evaluation.json",
    )
    view = metrics_from_result(result, "B0")
    assert view.frame.value.iloc[0] == 55.79
    assert view.frame.unit.iloc[0] == "Euro"
    assert view.frame.variant.iloc[0] == "B0/episode-1"
    assert view.frame.origin.iloc[0] == "official"
    assert not result.report_path.exists()


def test_native_frame_ownership_and_stable_variant_color(forecast):
    frame = forecast.frame.copy()
    view = ForecastView(frame, forecast.specs)
    frame.loc[0, "prediction_kw"] = -99
    assert view.frame.prediction_kw.iloc[0] == -3
    all_colors = {name: color for name, _, color in variant_identity(view.frame, PlotStyle())}
    filtered = variant_identity(select(view.frame, variant=("F2",)), PlotStyle())[0]
    assert filtered[2] == all_colors["F2"]
    assert data_hash(view) == data_hash(ForecastView(view.frame, view.specs))


def test_all_nan_price_and_zero_trade():
    frame = pd.DataFrame(
        {
            "variant": ["F2"],
            "network": ["cold"],
            "agent": ["B"],
            "issue_s": [0],
            "duration_s": [900],
            "lead_s": [0],
            "bid_buy_kwh": [0],
            "bid_sell_kwh": [0],
            "cleared_buy_kwh": [0],
            "cleared_sell_kwh": [0],
            "clearing_price": [np.nan],
        }
    )
    view = ClearingView(frame, {"clearing_price": signal("EUR/kWh", "price")})
    assert view.frame.clearing_price.isna().all()
    assert view.frame.cleared_buy_kwh.iloc[0] == 0


def test_export_manifest_exclusive_and_readonly(tmp_path, forecast):
    source = tmp_path / "source.json"
    source.write_text("{}", encoding="utf-8")
    exporter = ArtifactExporter(tmp_path / "plots/v1", metadata={"recipe_id": "v1"}, sources=(source,))
    figure = plot_forecast_timeline(forecast, network="cold", agent="B", duration_s=900, lead_s=0)
    exporter.export(figure, "forecast/example", details={"window_s": [0, 86400]})
    path = exporter.finish("# Test report\n")
    manifest = json.loads(path.read_text())
    assert manifest["source_files_unchanged"]
    assert manifest["status"] == "complete"
    for name in manifest["figures"][0]["files"]:
        assert (path.parent / name).stat().st_size > 1000
    assert source.read_text() == "{}"
    with pytest.raises(FileExistsError):
        ArtifactExporter(path.parent, metadata={}, sources=(source,))
    with pytest.raises(ValueError, match="inside"):
        exporter.export(figure, "../outside", details={})


def test_export_files_are_deterministic(tmp_path, forecast):
    files = []
    for name in ("first", "second"):
        exporter = ArtifactExporter(tmp_path / name, metadata={}, sources=())
        figure = plot_forecast_timeline(forecast, network="cold", agent="B", duration_s=900, lead_s=0)
        exporter.export(figure, "forecast/example", details={})
        exporter.finish("report")
        files.append(
            [(tmp_path / name / f"forecast/example{suffix}").read_bytes() for suffix in (".pdf", ".svg", ".png")]
        )
    assert files[0] == files[1]


def test_shared_architecture_has_no_use_case_execution_imports():
    root = Path(__file__).parents[1] / "utils/visualization"
    forbidden = ("eta_hnht_only", "eta_heating_networks", "eta_ctrl", "fmpy", "wandb", "mbc_utils", "live_utils")
    for path in root.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = (
                [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else []
            )
            assert not any(part in name for name in names for part in forbidden), path
