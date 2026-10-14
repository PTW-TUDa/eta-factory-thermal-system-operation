"""Numeric and semantic V2 regression tests; no controller/FMU execution."""

import socket
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.plot_results import generate_v2_report
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.visualization_adapter import (
    FORECAST_SERIES,
    CoupledArtifactReader,
    collapse_view,
    episode_views,
    temperature_view,
)
from eta_factory_thermal_system_operation.utils.visualization.contracts import (
    ActionTraceView,
    ClearingView,
    DispatchView,
    RunContext,
    SettlementView,
    SignalSpec,
    Stage,
)
from eta_factory_thermal_system_operation.utils.visualization.diagnostics import (
    plot_chain_collapse,
    plot_transfer_relations,
)
from eta_factory_thermal_system_operation.utils.visualization.market import (
    plot_agent_allocation,
    plot_agent_bids,
    plot_allocation_stack,
    plot_component_balance,
    plot_cumulative_balance,
    plot_market_products,
    plot_market_timeline,
)
from eta_factory_thermal_system_operation.utils.visualization.physical import (
    plot_component_dispatch,
    plot_component_power,
    plot_network_temperatures,
    plot_temperature_error,
)


def signal(unit="kWh", kind="interval_energy", stage=Stage.DERIVED):
    return SignalSpec(unit, kind, stage, "explicit_phase", "measured" if stage == Stage.SELECTED else "recorded")


@pytest.fixture
def clearing():
    rows = []
    for network in ("HNHT", "HNLT"):
        for variant in ("F2", "F3"):
            for duration, lead in ((900, 0), (3600, 0), (3600, 3600), (3600, 7200)):
                for issue in (0, 3600):
                    for agent, buy, sell in (("load", 10, 0), ("supply", 0, 8)):
                        rows.append(
                            {
                                "variant": variant,
                                "network": network,
                                "agent": agent,
                                "issue_s": issue,
                                "duration_s": duration,
                                "lead_s": lead,
                                "bid_buy_kwh": buy,
                                "bid_sell_kwh": sell,
                                "cleared_buy_kwh": min(6, buy),
                                "cleared_sell_kwh": min(6, sell),
                                "clearing_price": 0.25 if issue == 0 else np.nan,
                                "record_type": "clearing",
                            }
                        )
    terminal = dict(rows[0]) | {"issue_s": 86400, "record_type": "terminal_reconstruction"}
    rows.append(terminal)
    frame = pd.DataFrame(rows).sort_values(list(ClearingView.identity)).reset_index(drop=True)
    specs = {name: signal() for name in ("bid_buy_kwh", "bid_sell_kwh", "cleared_buy_kwh", "cleared_sell_kwh")}
    specs["clearing_price"] = signal("EUR/kWh", "price")
    return ClearingView(frame, specs)


@pytest.fixture
def settlements():
    rows = [
        {
            "variant": variant,
            "network": network,
            "agent": agent,
            "start_s": period * 900,
            "end_s": (period + 1) * 900,
            "buy_kwh": 1 if agent == "load" else 0,
            "sell_kwh": 1 if agent == "supply" else 0,
            "balance_kwh": 2 if agent == "load" else -2,
            "physical_injection_kwh": 0,
            "physical_withdrawal_kwh": 0,
            "cohort": "selected_consumer" if agent == "load" else "structural",
            "status": "completed",
        }
        for variant in ("F2", "F3")
        for network in ("HNHT", "HNLT")
        for agent in ("load", "supply")
        for period in range(4)
    ]
    specs = {name: signal() for name in ("buy_kwh", "sell_kwh", "balance_kwh")}
    return SettlementView(pd.DataFrame(rows).sort_values(list(SettlementView.identity)), specs)


@pytest.fixture
def context():
    return RunContext("fixture", "standard", "F2", "baseline", "coupled", pd.Timestamp("2024-11-01", tz="UTC"), 180)


@pytest.fixture
def episode():
    return pd.DataFrame(
        {
            "hour": 999,
            "bProductionModeActivated": np.arange(481) > 240,
            "bHeatingModeActivated": 1,
            "HNHT_localState_fUpperTemperature": 60,
            "HNHT_localState_fMidTemperature": 50,
            "HNHT_localState_fLowerTemperature": 40,
            "HNLT_localState_fUpperTemperature": 45,
            "HNLT_localState_fMidTemperature": 42,
            "HNLT_localState_fLowerTemperature": 30,
            "HNHT_VSIStorageSystem_controlState_bStatusOn": 1,
            "HNHT_VSIStorageSystem_localState_bLoading": np.arange(481) % 2,
            "HNLT_HVFASystem_controlState_bStatusOn": 1,
            "HNLT_HVFASystem_bLoading": 0,
            "HNHT_CHP1System_CHP_bStatusOn": 0,
            "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate": -2,
            "HNHT_CHP1System_P_el": -1,
            "HNHT_CHP1System_P_gas": 3,
        }
    )


@pytest.mark.parametrize("network", ["HNHT", "HNLT"])
def test_market_filters_terminal_unmatched_and_price(clearing, network):
    before = clearing.frame.copy(deep=True)
    fig = plot_market_timeline(clearing, network=network, variant="F2", duration_s=900, lead_s=0)
    np.testing.assert_array_equal(fig.axes[0].lines[0].get_ydata(), [10, 10])
    np.testing.assert_array_equal(fig.axes[1].lines[0].get_ydata(), [6, 6])
    np.testing.assert_array_equal(fig.axes[2].lines[0].get_ydata(), [4, 4])
    np.testing.assert_array_equal(fig.axes[2].lines[1].get_ydata(), [2, 2])
    assert len(fig.axes[0].lines[0].get_xdata()) == 2
    assert np.isnan(fig.axes[3].lines[0].get_ydata()[-1])
    assert len(fig.axes) == 4  # no twinned axes
    pd.testing.assert_frame_equal(before, clearing.frame)


def test_network_is_not_implicitly_merged(clearing):
    frame = clearing.frame.copy()
    frame.loc[frame.network == "HNLT", "bid_buy_kwh"] *= 2
    fig = plot_market_timeline(replace(clearing, frame=frame), network="HNHT", variant="F2", duration_s=900, lead_s=0)
    assert fig.axes[0].lines[0].get_ydata()[0] == 10
    with pytest.raises(ValueError, match="explicit"):
        plot_market_timeline(clearing, network="", variant="F2", duration_s=900, lead_s=0)


@pytest.mark.parametrize(("duration", "lead"), [(900, 0), (3600, 0), (3600, 3600), (3600, 7200)])
def test_product_time_view_identity(clearing, duration, lead):
    issue = plot_market_timeline(clearing, network="HNHT", variant="F2", duration_s=duration, lead_s=lead)
    delivery = plot_market_timeline(
        clearing, network="HNHT", variant="F2", duration_s=duration, lead_s=lead, time_view="delivery"
    )
    np.testing.assert_allclose(delivery.axes[0].lines[0].get_xdata(), issue.axes[0].lines[0].get_xdata() + lead / 3600)
    np.testing.assert_array_equal(delivery.axes[0].lines[0].get_ydata(), issue.axes[0].lines[0].get_ydata())
    assert "full-product energy" in delivery.axes[-1].get_xlabel()


def test_zero_trade_all_nan_and_missing_product(clearing):
    frame = clearing.frame.copy()
    frame[["bid_buy_kwh", "bid_sell_kwh", "cleared_buy_kwh", "cleared_sell_kwh"]] = 0
    frame["clearing_price"] = np.nan
    view = replace(clearing, frame=frame)
    fig = plot_market_timeline(view, network="HNHT", variant="F2", duration_s=900, lead_s=0)
    assert np.isnan(fig.axes[3].lines[0].get_ydata()).all()
    assert any("No matched" in text.get_text() for text in fig.axes[3].texts)
    missing = plot_market_timeline(view, network="HNHT", variant="F2", duration_s=999, lead_s=0)
    assert any("No matching" in text.get_text() for text in missing.axes[0].texts)


@pytest.mark.parametrize("defect", ["negative", "overclear", "missing"])
def test_invalid_market_quantities(clearing, defect):
    frame = clearing.frame.copy()
    index = frame[(frame.network == "HNHT") & (frame.agent == "load")].index[0]
    column, value = (
        ("bid_buy_kwh", -1)
        if defect == "negative"
        else (("cleared_buy_kwh", 11) if defect == "overclear" else ("bid_buy_kwh", np.nan))
    )
    frame.loc[index, column] = value
    with pytest.raises(ValueError, match=r"magnitudes|exceeds"):
        plot_market_timeline(replace(clearing, frame=frame), network="HNHT", variant="F2", duration_s=900, lead_s=0)


def test_agent_bids_and_slot_allocation_are_separate(clearing, settlements):
    bid = plot_agent_bids(clearing, network="HNHT", variant="F2", agents=("load",), duration_s=3600, lead_s=7200)
    slot = plot_agent_allocation(settlements, network="HNHT", variant="F2", agents=("load",))
    assert bid.axes[0].lines[0].get_ydata()[0] == 10
    assert slot.axes[0].lines[0].get_ydata()[0] == 1
    assert "Issue-time product" in bid.axes[0].get_ylabel()
    assert "delivery slot" in slot.axes[0].get_ylabel()


def test_product_and_delivery_comparison_do_not_double_count(clearing, settlements):
    issue = plot_market_products(clearing, network="HNHT", variants=("F2",), time_view="issue")
    delivery = plot_market_products(settlements, network="HNHT", variants=("F2",), time_view="delivery")
    assert len(issue.axes) == 4
    assert len(delivery.axes) == 1
    assert delivery.axes[0].lines[0].get_ydata()[0] == 1
    assert "views must not be added" in delivery.axes[0].get_xlabel()
    stack = plot_allocation_stack(settlements, network="HNHT", variant="F2", side="sell")
    assert len(stack.axes[0].collections) == 2


def test_balance_gross_before_net_and_cohort_filter(settlements):
    all_agents = plot_component_balance(settlements, network="HNHT", variants=("F2",))
    assert all_agents.axes[0].lines[0].get_ydata()[0] == 0
    assert all_agents.axes[1].lines[0].get_ydata()[0] == 4
    selected = plot_cumulative_balance(settlements, network="HNHT", variants=("F2",), cohorts=("selected_consumer",))
    assert selected.axes[0].lines[0].get_ydata()[-1] == 8
    assert selected.axes[1].lines[0].get_ydata()[-1] == 8


def test_dispatch_storage_loading_inactive_and_unknown(episode, context):
    before = episode.copy(deep=True)
    dispatch, powers, _ = episode_views(episode, context)
    vsi = dispatch.frame[dispatch.frame.component == "VSIStorageSystem"]
    assert set(vsi.state) == {"loading", "discharging"}
    assert dispatch.frame[dispatch.frame.component == "HVFAStorageSystem"].state.eq("discharging").all()
    assert dispatch.frame[dispatch.frame.component == "CHP1System"].state.eq("off").all()
    assert dispatch.frame[dispatch.frame.component == "CHP2System"].state.eq("unknown").all()
    assert not any("selected" in column.lower() for column in dispatch.frame)
    fig = plot_component_dispatch(dispatch, variant="F2")
    assert len(fig.axes[0].get_yticklabels()) == 8
    power = plot_component_power(
        powers, variants=("F2",), components=("CHP1System",), signals=("thermal", "electrical", "gas")
    )
    assert sorted(float(axis.lines[0].get_ydata()[0]) for axis in power.axes) == [-2, -1, 3]
    pd.testing.assert_frame_equal(before, episode)


@pytest.mark.parametrize("defect", ["state", "overlap"])
def test_categorical_dispatch_validation(defect):
    frame = pd.DataFrame(
        {
            "variant": ["F2", "F2"],
            "component": ["asset", "asset"],
            "time_s": [0, 180],
            "endpoint_s": [180, 360],
            "state": ["off", "on"],
            "state_evidence": ["recorded", "recorded"],
        }
    )
    if defect == "state":
        frame.loc[0, "state"] = "guessed"
    else:
        frame.loc[0, "endpoint_s"] = 181
    with pytest.raises(ValueError, match=r"categorical|overlap"):
        DispatchView(frame, {})


def test_temperature_requirements_units_modes_and_errors(episode, context):
    _, _, view = episode_views(episode, context)
    hnht = view.frame[view.frame.network == "HNHT"]
    hnlt = view.frame[view.frame.network == "HNLT"]
    assert hnht.heating_target_c.iloc[0] == 55
    assert hnht.heating_target_c.iloc[-1] == 70
    assert hnht.heating_error_k.iloc[0] == 0
    assert hnht.heating_error_k.iloc[-1] == 10
    assert hnlt.heating_target_c.iloc[0] == 40
    assert hnlt.heating_target_c.iloc[-1] == 34
    assert hnlt.cooling_error_k.iloc[0] == 0
    assert hnlt.cooling_error_k.iloc[-1] == 2
    assert view.specs["upper_c"].unit == "degC"
    assert view.specs["heating_error_k"].unit == "K"
    assert hnht.endpoint_s.iloc[-1] == 86400
    fig = plot_network_temperatures(view, network="HNHT", variant="F2")
    assert len(fig.axes) == 3
    assert "degC" in fig.axes[0].get_ylabel()
    assert "error [K]" in fig.axes[1].get_ylabel()
    error = plot_temperature_error(view, network="HNLT", variants=("F2",))
    assert "one-sided" in error.axes[0].get_title()


def test_missing_temperature_is_not_a_zero_error(context):
    intervals = pd.DataFrame(
        {"time_s": [0], "endpoint_s": [180], "bProductionModeActivated": [0], "bHeatingModeActivated": [1]}
    )
    view = temperature_view(intervals, context)
    assert view.frame.heating_error_k.isna().all()


@pytest.fixture
def collapse():
    forecast = pd.DataFrame(
        [
            {
                "variant": "F2",
                "network": "HNHT",
                "consumer": "load",
                "time_s": i * 900,
                "product_duration_s": 900,
                "lead_time_s": 0,
                "first_stage": stage,
            }
            for i, stage in enumerate(("A", "B", "continues"))
        ]
    )
    components = pd.DataFrame(
        [
            {
                "variant": variant,
                "component": "asset",
                "time_s": i * 180,
                "first_stage": "D",
                "collapse_location": "fixed_temperature_adapter",
            }
            for variant in ("F2", "F3")
            for i in range(10)
        ]
    )
    return collapse_view(forecast, components)


def test_collapse_separate_denominators_filters_and_replay(collapse):
    before = collapse.frame.copy(deep=True)
    fig = plot_chain_collapse(collapse, variants=("F2",))
    denominators = sorted(sum(p.get_height() for p in axis.patches) for axis in fig.axes)
    assert denominators == [2, 3, 10]
    assert all("separate denominator" in axis.get_title() for axis in fig.axes)
    assert "REPLAYED" in fig.axes[-1].get_xlabel()
    assert set(collapse.frame[collapse.frame.cohort == "consumer_product"].native_stage) == {"A", "B", "continues"}
    component = plot_chain_collapse(collapse, variants=("F3",), cohorts=("component_period",), subjects=("asset",))
    assert sum(p.get_height() for p in component.axes[0].patches) == 2
    pd.testing.assert_frame_equal(before, collapse.frame)


def test_collapse_stage_colors_and_component_facets_are_stable(collapse):
    full = plot_chain_collapse(collapse, variants=("F2", "F3"))
    selected = plot_chain_collapse(collapse, variants=("F3",), subjects=("asset",), split_subjects=True)
    assert len(selected.axes) == 2
    assert all("asset" in axis.get_title() for axis in selected.axes)
    all_colors = {
        label: handle.patches[0].get_facecolor()
        for axis in full.axes
        for handle, label in zip(*axis.get_legend_handles_labels(), strict=True)
    }
    selected_colors = {
        label: handle.patches[0].get_facecolor()
        for axis in selected.axes
        for handle, label in zip(*axis.get_legend_handles_labels(), strict=True)
    }
    assert all(all_colors[label] == color for label, color in selected_colors.items())


@pytest.mark.parametrize("name", ["../unsafe", "", "a/b"])
def test_recipe_api_rejects_unsafe_id_before_reading(name, tmp_path):
    with pytest.raises(ValueError, match="safe path"):
        generate_v2_report(tmp_path, recipe_id=name, window_s=(0, 86400))


@pytest.fixture
def transfer():
    frame = pd.DataFrame(
        {
            "variant": ["C0_F2", "C0_F2", "C1_F2", "C1_F2"],
            "component": "asset",
            "time_s": [0, 180, 0, 180],
            "endpoint_s": [180, 360, 180, 360],
            "allocated_sell_kwh": [1, 2, 1, 2],
            "requested_power_kw": [4, 8, 4, 8],
            "written_temperature_c": [65, 65, 50, 55],
            "selected_temperature_c": np.nan,
            "physical_heat_kw": [4, 4, 4, 8],
            "request_origin": "REPLAYED",
            "status": ["fixed_temperature", "fixed_temperature", "lower_bound_clipped", "fallback"],
        }
    ).sort_values(list(ActionTraceView.identity))
    specs = {
        "allocated_sell_kwh": signal(),
        "requested_power_kw": signal("kW", "power", Stage.REQUESTED),
        "written_temperature_c": signal("degC", "temperature", Stage.WRITTEN),
        "selected_temperature_c": signal("degC", "temperature", Stage.SELECTED),
        "physical_heat_kw": signal("kW", "power", Stage.PHYSICAL),
    }
    return ActionTraceView(frame, specs)


def test_transfer_pairs_modes_units_no_mutation(transfer):
    before = transfer.frame.copy(deep=True)
    fig = plot_transfer_relations(transfer, component="asset", variants=("C1_F2",))
    assert len(fig.axes) == 3
    assert sum(len(c.get_offsets()) for c in fig.axes[0].collections) == 2
    assert "kWh" in fig.axes[0].get_xlabel()
    assert "kW" in fig.axes[0].get_ylabel()
    assert "degC" in fig.axes[1].get_ylabel()
    assert "REPLAYED" in fig._suptitle.get_text()
    labels = fig.axes[0].get_legend_handles_labels()[1]
    assert any("clipped" in label for label in labels)
    assert any("fallback" in label for label in labels)
    pd.testing.assert_frame_equal(before, transfer.frame)


def test_transfer_missing_selected_and_incompatible_stage(transfer):
    fig = plot_transfer_relations(
        transfer,
        component="asset",
        variants=("C1_F2",),
        relations=(("written_temperature_c", "selected_temperature_c"),),
    )
    assert any("unavailable" in text.get_text() for text in fig.axes[0].texts)
    specs = dict(transfer.specs)
    specs["requested_power_kw"] = signal("degC", "temperature", Stage.REQUESTED)
    with pytest.raises(ValueError, match="Expected"):
        plot_transfer_relations(replace(transfer, specs=specs), component="asset", variants=("C1_F2",))


def test_transfer_meter_side_and_allocation_market_are_explicit(transfer):
    frame = transfer.frame.copy()
    frame["heat_meter_side"] = "hot network measured sink"
    frame["allocation_network"] = "hot"
    fig = plot_transfer_relations(replace(transfer, frame=frame), component="asset", variants=("C1_F2",))
    assert "hot" in fig.axes[0].get_xlabel()
    assert fig.axes[2].get_title() == "hot network measured sink"
    frame.loc[frame.index[-1], "allocation_network"] = "cold"
    with pytest.raises(ValueError, match="one declared"):
        plot_transfer_relations(replace(transfer, frame=frame), component="asset", variants=("C1_F2",))


def test_native_kelvin_transfer_remains_kelvin(transfer):
    frame = transfer.frame.copy()
    frame["written_temperature_k"] = 338.15
    specs = dict(transfer.specs) | {"written_temperature_k": signal("K", "temperature", Stage.WRITTEN)}
    fig = plot_transfer_relations(
        replace(transfer, frame=frame, specs=specs),
        component="asset",
        variants=("C1_F2",),
        relations=(("written_temperature_k", "physical_heat_kw"),),
    )
    assert "[K]" in fig.axes[0].get_xlabel()
    assert fig.axes[0].collections[0].get_offsets()[0, 0] == 338.15


def test_saved_v2_evidence_cohorts_native_sources_and_energy(monkeypatch):
    root = Path(__file__).parents[1] / "eta_heating_networks/results"
    if not (root / FORECAST_SERIES / "manifest.json").exists():
        pytest.skip("Validated native artifacts are external")

    def forbidden(*args, **kwargs):
        raise AssertionError("network")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    data = CoupledArtifactReader(root).load_v2()
    assert data.checks["collapse_counts_match_saved_summary"]
    assert data.checks["c0_physical_episodes_identical"]
    assert data.checks["boiler_saved_quantities_match"]
    assert len(data.dispatch.frame) == 4 * 8 * 480
    assert len(data.temperatures.frame) == 4 * 2 * 480
    assert all("plots" not in path.parts for path in data.sources)
    for row in data.checks["collapse_cohort_counts"]:
        assert row["count"] == {"consumer_product": 504, "component_step": 3840, "component_period": 768}[row["cohort"]]
