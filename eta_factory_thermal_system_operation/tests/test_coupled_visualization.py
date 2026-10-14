"""Coupled artifact semantics and offline integration, independent of FMU execution."""

from __future__ import annotations

import importlib.abc
import json
import socket
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.visualization_adapter import (
    BOILER_SERIES,
    FORECAST_SERIES,
    CoupledArtifactReader,
    action_view,
    forecast_view,
    market_views,
    period_view,
)
from eta_factory_thermal_system_operation.utils.visualization.artifacts import file_hash
from eta_factory_thermal_system_operation.utils.visualization.contracts import (
    RunContext,
)
from eta_factory_thermal_system_operation.utils.visualization.validation import select


@pytest.fixture
def context():
    return RunContext("fixture", "standard", "F2", "baseline", "coupled", pd.Timestamp("2024-11-01", tz="UTC"), 180)


@pytest.fixture
def native_markets():
    agents = [
        {"name": name, "type": kind, "config": {"base_config": {"connections_markets": networks}}}
        for name, kind, networks in (
            ("HeatPump1System", "heat_pump", ["HNHT", "HNLT"]),
            ("HeatExchanger1System", "heat_exchanger", ["HNHT", "HNLT"]),
            ("A", "consumer", ["HNHT"]),
            ("store", "storage", ["HNLT"]),
        )
    ]
    rows = []
    for network in ("HNHT", "HNLT"):
        for period in range(96):
            row = {
                "market_id": network,
                "record_type": "terminal_reconstruction" if period == 95 else "clearing",
                "time": (period + 1) * 900,
                "product_type": 900,
                "lead_time": 0,
                "settlement_start_s": period * 900,
                "settlement_end_s": (period + 1) * 900,
                "settlement_status": "reconstructed_no_price" if period == 95 else "completed",
                "clearing_price": np.nan,
            }
            for agent in agents:
                name = agent["name"]
                for key in ("buy_bid", "sell_bid", "cleared_buy", "cleared_sell", "settled_buy", "settled_sell"):
                    row[f"{key}_{name}"] = 0.0
                row[f"settled_real_energy_pos_{name}"] = 8.0
                row[f"settled_real_energy_neg_{name}"] = 4.0
                row[f"settled_balancing_energy_{name}"] = 0.0
                row[f"settled_balancing_price_{name}"] = np.nan if period == 95 else 0.3
            rows.append(row)
    return pd.DataFrame(rows), agents


def test_network_terminal_and_coupled_sides(context, native_markets):
    native, agents = native_markets
    before = native.copy(deep=True)
    clear, settled = market_views(native, context, agents, ["A"])
    hp_hot = select(settled.frame, agent="HeatPump1System", network="HNHT")
    hp_cold = select(settled.frame, agent="HeatPump1System", network="HNLT")
    hex_hot = select(settled.frame, agent="HeatExchanger1System", network="HNHT")
    hex_cold = select(settled.frame, agent="HeatExchanger1System", network="HNLT")
    assert len(hp_hot) == 96
    assert hp_hot.physical_injection_kwh.eq(8).all()
    assert hp_hot.physical_withdrawal_kwh.eq(0).all()
    assert hp_cold.physical_injection_kwh.eq(0).all()
    assert hp_cold.physical_withdrawal_kwh.eq(4).all()
    assert hex_hot.physical_withdrawal_kwh.eq(4).all()
    assert hex_cold.physical_injection_kwh.eq(8).all()
    assert len(clear.frame) == 95 * 6  # terminal is settlement, not a new clearing
    assert not (clear.frame.issue_s == 86400).any()
    assert settled.frame[settled.frame.status == "reconstructed_no_price"].balance_price.isna().all()
    assert clear.frame.clearing_price.isna().all()
    assert set(settled.frame[settled.frame.agent == "A"].cohort) == {"selected_consumer"}
    pd.testing.assert_frame_equal(native, before)


@pytest.mark.parametrize("defect", ["duplicate", "missing", "wrong_end", "extra_terminal", "unknown_network"])
def test_reject_incomplete_or_incompatible_market(context, native_markets, defect):
    native, agents = native_markets
    if defect == "duplicate":
        native = pd.concat([native, native.iloc[[0]]])
    elif defect == "missing":
        native = native.iloc[1:]
    elif defect == "wrong_end":
        native.loc[0, "settlement_end_s"] += 180
    elif defect == "extra_terminal":
        native.loc[0, "record_type"] = "terminal_reconstruction"
    else:
        native.loc[0, "market_id"] = "CN"
    with pytest.raises(ValueError, match=r"Duplicated|96|duration|terminal|thermal"):
        market_views(native, context, agents, ["A"])


def test_hourly_products_not_added_to_settlement_slots(context, native_markets):
    native, agents = native_markets
    native.loc[:, "cleared_buy_A"] = 1.0
    hourly = native.iloc[[0]].copy()
    hourly["product_type"] = 3600
    hourly["cleared_buy_A"] = 4.0
    hourly["settlement_start_s"] = np.nan
    hourly["settlement_end_s"] = np.nan
    native = pd.concat([native, hourly], ignore_index=True)
    clear, settled = market_views(native, context, agents, ["A"])
    assert len(select(clear.frame, agent="A", duration_s=900, lead_s=0)) == 95
    assert len(select(clear.frame, agent="A", duration_s=3600, lead_s=0)) == 1
    assert len(select(settled.frame, agent="A", network="HNHT")) == 96
    assert select(settled.frame, agent="A", network="HNHT").buy_kwh.sum() == 0


def test_issue_delivery_and_causal_cutoff(context):
    native = pd.DataFrame(
        {
            "agent": ["A"],
            "network": ["HNHT"],
            "issued_at_s": [7178400],
            "target_start_s": [7182000],
            "target_end_s": [7185600],
            "product_duration_s": [3600],
            "lead_time_s": [3600],
            "predicted_raw_kw": [-2],
            "actual_raw_kw": [-3],
            "provider": ["ridge"],
            "information_cutoff_s": [7178400],
        }
    )
    view = forecast_view(native, context, scenario_offset_s=7178400)
    assert view.frame.issue_s.iloc[0] == 0
    assert view.frame.start_s.iloc[0] == 3600
    assert view.frame.end_s.iloc[0] == 7200
    native.loc[0, "information_cutoff_s"] += 1
    with pytest.raises(ValueError, match="future"):
        forecast_view(native, context, scenario_offset_s=7178400)


def test_action_conversion_replay_and_missing_selection(context):
    native = pd.DataFrame(
        {
            "variant": ["F2"] * 480,
            "component": ["HeatPump1System"] * 480,
            "time_s": np.arange(480) * 180,
            "requested_power_kw": 10,
            "written_setpoint": 338.15,
            "selected_setpoint": np.nan,
            "physical_status": 0,
            "physical_heat_kw": 0,
            "allocated_sell_kwh": 2.5,
        }
    )
    before = native.copy(deep=True)
    view = action_view(native, context)
    np.testing.assert_allclose(view.frame.written_temperature_c, 65)
    assert view.frame.selected_temperature_c.isna().all()
    assert view.specs["requested_power_kw"].evidence_kind == "REPLAYED"
    assert view.specs["requested_power_kw"].stage == "REQUESTED"
    assert view.frame.endpoint_s.iloc[-1] == 86400
    pd.testing.assert_frame_equal(native, before)
    native.loc[0, "written_setpoint"] = 0
    native.loc[0, "selected_setpoint"] = 0
    off = action_view(native, context)
    assert np.isnan(off.frame.written_temperature_c.iloc[0])
    assert np.isnan(off.frame.selected_temperature_c.iloc[0])
    assert off.frame.written_setpoint.iloc[0] == 0
    assert off.frame.selected_setpoint.iloc[0] == 0
    assert off.frame.hp_off_sentinel.iloc[0]


def test_boiler_mode_identity(context):
    native = pd.DataFrame(
        {
            "time_s": np.arange(480) * 180,
            "requested_power_kw": 4,
            "written_setpoint_c": 65,
            "selected_setpoint_c": 65,
            "physical_on": 1,
            "physical_heat_kw": 3,
            "allocated_sell_kwh": 1,
        }
    )
    c0 = action_view(
        native,
        RunContext(
            context.experiment_id, context.scenario, "C0_F2", context.run_id, context.use_case, context.start_utc, 180
        ),
        boiler=True,
    )
    assert len(select(c0.frame, variant=("C0_F2",))) == 480
    assert select(c0.frame, variant=("C1_F2",)).empty
    assert c0.frame.request_origin.eq("recorded").all()


def test_boiler_periods(context):
    native = pd.DataFrame({"period": np.arange(96), "requested_energy_kwh": 1.0, "delivered_kwh": 0.5})
    view = period_view(native, context)
    assert view.frame.requested_kwh.sum() == 96
    assert view.frame.delivered_kwh.sum() == 48
    assert view.frame.end_s.iloc[-1] == 86400
    with pytest.raises(ValueError, match="96"):
        period_view(native.iloc[:-1], context)


class NoExecutionImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname.split(".")[0] in {"eta_ctrl", "fmpy", "wandb", "stable_baselines3", "gurobipy"}:
            raise AssertionError(f"Offline visualization tried to import execution dependency: {fullname}")


def test_offline_entry_point_import_in_fresh_process():
    script = """
import importlib.abc
import socket
import sys
class Guard(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname.split('.')[0] in {'eta_ctrl', 'fmpy', 'wandb', 'stable_baselines3', 'gurobipy'}:
            raise AssertionError(fullname)
def forbidden(*args, **kwargs):
    raise AssertionError('network')
sys.meta_path.insert(0, Guard())
socket.create_connection = forbidden
socket.socket.connect = forbidden
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.plot_results import generate_report
assert callable(generate_report)
"""
    completed = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr


def test_real_saved_evidence_offline_no_network(monkeypatch):
    root = Path(__file__).parents[1] / "eta_heating_networks/results"
    if not (root / FORECAST_SERIES / "manifest.json").is_file():
        pytest.skip("External validated pilot artifacts are not part of the repository")

    def no_network(*args, **kwargs):
        raise AssertionError("Network access is forbidden for offline plotting")

    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    guard = NoExecutionImports()
    sys.meta_path.insert(0, guard)
    try:
        data = CoupledArtifactReader(root).load()
    finally:
        sys.meta_path.remove(guard)
    assert data.checks["forecast_scores_match"]
    assert data.checks["c0_physical_episodes_identical"]
    assert data.checks["boiler_saved_quantities_match"]
    assert len(data.forecast.frame) == 4 * 504
    for _, group in data.settlements.frame.groupby(["variant", "network", "agent"]):
        assert len(group) == 96
    expected = json.loads((root / BOILER_SERIES / "comparison.json").read_text())["variants"]["C1_F2"]["boiler"]
    period = select(data.boiler_periods.frame, variant="C1_F2")
    assert period.requested_kwh.sum() == pytest.approx(expected["requested_energy_kwh"])
    assert period.delivered_kwh.sum() == pytest.approx(expected["delivered_energy_kwh"])
    assert all(file_hash(path) for path in data.sources)
