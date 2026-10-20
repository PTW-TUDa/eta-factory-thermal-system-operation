"""Saved-result fixture tests, not physical simulation or claims about fixture operating quality."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.core import EtaCtrl
from eta_ctrl.envs.sim_env import SimEnv

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import (
    replay_analysis as analysis,
    replay_smoke,
)


@pytest.fixture(autouse=True)
def forbid_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Analysis/reporting tests must not execute an FMU or controller")

    for name in ("play", "prepare_model", "_prepare_environments"):
        monkeypatch.setattr(EtaCtrl, name, forbidden)
    monkeypatch.setattr(SimEnv, "_init_simulator", forbidden)


@pytest.fixture
def saved(tmp_path):
    """An explicitly synthetic saved-file fixture; no production measurement is changed."""
    states = pd.read_csv(analysis.ROOT / "experiments/mbc/state_variables.csv", sep=";")
    names = states.loc[states.is_agent_action.eq(True), "name"].tolist()
    ticks = np.arange(0, 88200, 180)
    report = {
        "status": "PASS",
        "scenario": "S1",
        "variant": "ORIGINAL",
        "validation_kind": "first_day_boundary",
        "simulation_executed": True,
        "fmu_instantiated": True,
        "dry_run": False,
        "requested_duration_s": 88200,
        "simulated_duration_s": 88200,
        "sampling_time_s": 180,
        "completed_controller_steps": 490,
        "environment_reset_calls": 1,
        "simulator_initialization_calls": 1,
        "wall_clock_s": 1,
        "history_revealed_until_s": 88200,
        "first_valid_forecast_and_bid_time_s": 0,
        "termination_reason": "test fixture",
        "python_warnings": [],
        "action_names": names,
        "actions": [{"time_s": int(t), "values": [0] * len(names)} for t in ticks],
        "forecasts": [
            {
                "agent": agent,
                "forecast_point_kw": 0,
                "forecast_provider_id": "persistence",
                "forecast_status": "ok",
                "forecast_fallback_from": "",
                "forecast_issued_at_s": 86400,
                "forecast_information_cutoff_s": 86340,
                "forecast_target_start_s": 86400,
                "forecast_target_end_s": 87300,
            }
            for agent in analysis.INPUT_SIGNALS
        ],
    }
    (tmp_path / "physical_smoke.json").write_text(json.dumps(report))
    (tmp_path / "preflight.json").write_text(json.dumps(report | {"status": "READY"}))
    (tmp_path / "effective_agents_config.json").write_text(json.dumps({"agents": []}))
    episode = {
        f"{net}_localState_f{layer}Temperature": [temp] * 491
        for net in ("HNHT", "HNLT")
        for layer, temp in (("Upper", 43), ("Mid", 40), ("Lower", 37))
    }
    episode["diagnostic_CB_feed_temperature_K"] = [300] * 491
    for sensor in ("T1", "T2"):
        for suffix, value in (("", 300), ("_min", 273.15), ("_max", 353.15)):
            episode[f"diagnostic_HP_internal_conditionCheck_{sensor}{suffix}"] = [value] * 491
    episode["diagnostic_HP_internal_physical_bStatusOn"] = [0] * 491
    pd.DataFrame(episode).to_csv(tmp_path / "smoke_000-01_episode.csv", sep=";", decimal=",")
    pd.DataFrame({"time_s": np.arange(0, 88201, 180), "n_steps": np.arange(491), "simulator_identity": 123}).to_csv(
        tmp_path / "lifecycle.csv", index=False
    )
    inputs = pd.DataFrame(
        {
            "time_s": ticks,
            **dict.fromkeys(analysis.INPUT_SIGNALS.values(), 0),
            "t_amb": 10,
            "bproductionmodeactivated": 1,
            "bheatingmodeactivated": 1,
        }
    )
    inputs.to_csv(tmp_path / "applied_inputs.csv", index=False)
    pd.DataFrame({"start_s": [-60], "end_s": [0], "as_of_s": [0]}).to_csv(tmp_path / "history_access.csv", index=False)
    pd.DataFrame(
        {
            "time": [86400, 88200],
            "market_id": ["HNHT", "HNLT"],
            "product_type": 900,
            "lead_time": 0,
            "total_cleared_qty": 0,
            "total_cleared_buy_qty": 0,
            "total_cleared_sell_qty": 0,
            "settlement_end_s": [86400, 88200],
            "settlement_status": ["completed", "reconstructed_no_price"],
            "record_type": ["clearing", "terminal_reconstruction"],
        }
    ).to_csv(tmp_path / "bidding_log.csv", index=False)
    for name in (
        "startup_context_kw.csv",
        "startup_context_mapping.csv",
        "boiler_dispatch.csv",
        *analysis.BOUNDARY_FILES,
    ):
        (tmp_path / name).write_text("time_s\n0\n")
    return tmp_path


def test_saved_physical_metadata_and_continuous_clock_are_required(saved):
    run = analysis.load_saved_run(saved)
    assert len(run.episode) == 491
    assert run.episode.index.tolist() == list(range(0, 88201, 180))
    assert len(analysis.window(run.episode)) == 7
    assert analysis.window(run.episode).index.tolist() == [85860, 86040, 86220, 86400, 86580, 86760, 86940]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("dry_run", True),
        ("simulation_executed", False),
        ("status", "FAIL"),
        ("scenario", "S2"),
        ("completed_controller_steps", 10),
    ],
)
def test_dry_smoke_partial_and_wrong_scenario_are_not_physical_boundary_evidence(saved, field, value):
    path = saved / "physical_smoke.json"
    report = json.loads(path.read_text())
    report[field] = value
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match=r"Requires a successful|Invalid saved|identities differ"):
        analysis.load_saved_run(saved)


def test_missing_artifact_names_are_reported_without_reconstructing_measurements(saved):
    (saved / "boundary_states.csv").unlink()
    with pytest.raises(ValueError, match=r"boundary_states\.csv"):
        analysis.load_saved_run(saved)


def test_duplicate_clock_or_simulator_replacement_is_rejected(saved):
    path = saved / "lifecycle.csv"
    lifecycle = pd.read_csv(path)
    lifecycle.loc[480, "simulator_identity"] = 456
    lifecycle.to_csv(path, index=False)
    with pytest.raises(ValueError, match="simulator lifecycle"):
        analysis.load_saved_run(saved)


def test_units_and_original_values_are_preserved(saved):
    run = analysis.load_saved_run(saved)
    original = run.episode.copy(deep=True)
    table = analysis.temperature_statistics(run.episode).set_index("signal")
    assert table.loc["diagnostic_CB_feed_temperature_K", "initial"] == pytest.approx(26.85)
    assert table.unit.eq("degC").all()
    assert table.max_short_abs_delta_K_per_180s.eq(0).all()
    pd.testing.assert_frame_equal(run.episode, original)


def test_analysis_exports_only_new_directory_and_never_executes(saved, monkeypatch):
    monkeypatch.setattr(analysis, "provenance_and_causality", lambda _: {"status": "TEST FIXTURE, NOT PHYSICAL"})
    original = {p.name: analysis.sha256(p) for p in saved.iterdir()}
    output = analysis.analyze(saved)
    summary = json.loads((output / "analysis.json").read_text())
    assert output.parent == saved
    assert summary["week_readiness"]["verdict"] == "BLOCKED"
    assert len(list(output.glob("*.png"))) == 7
    assert summary["constraints"]["action_bounds"] == "VERIFIED"
    assert {name: analysis.sha256(saved / name) for name in original} == original
    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import (  # noqa: PLC0415
        replay_analysis_plots as plots,
    )

    figure, axis = plots.plt.subplots()
    plots.annotate(axis, zoom=True)
    assert axis.get_xlabel() == "Elapsed physical simulation time [h]"
    assert axis.lines[0].get_xdata()[0] == 24
    assert "2025-02-11 -> 2025-09-08" in plots.SOURCE_LABEL
    plots.plt.close(figure)


def test_default_console_is_compact_and_dry_run_creates_no_files(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(replay_smoke, "OUTPUT_ROOT", tmp_path)
    report = {
        "status": "READY",
        "scenario": "S1",
        "step_budget": 490,
        "requested_duration_s": 88200,
        "lifecycle": [{"time_s": i} for i in range(491)],
    }
    monkeypatch.setattr(replay_smoke, "inspect_smoke", lambda *args, **kwargs: dict(report))
    assert replay_smoke.main(["--scenario", "S1", "--first-day-boundary"]) == 0
    console = capsys.readouterr().out
    assert "Status: READY (dry run)" in console
    assert "490 steps / 88200 s" in console
    assert "lifecycle" not in console
    assert len(console.splitlines()) <= 13
    assert not list(tmp_path.iterdir())
    assert replay_smoke.main(["--scenario", "S1", "--first-day-boundary", "--verbose-json"]) == 0
    assert json.loads(capsys.readouterr().out)["lifecycle"] == report["lifecycle"]
    assert not list(tmp_path.iterdir())


def test_compact_blocked_receipt_retains_complete_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(replay_smoke, "OUTPUT_ROOT", tmp_path)
    report = {
        "status": "BLOCKED",
        "simulation_executed": False,
        "blockers": ["test blocker"],
        "detail": list(range(500)),
    }
    monkeypatch.setattr(replay_smoke, "inspect_smoke", lambda *args, **kwargs: dict(report))
    assert replay_smoke.main(["--scenario", "S1", "--run-local-fmu"]) == 2
    assert "test blocker" in capsys.readouterr().out
    saved_report = json.loads(next(tmp_path.rglob("preflight.json")).read_text())
    assert saved_report["detail"] == report["detail"]
    assert saved_report["simulation_executed"] is False


def test_week_readiness_does_not_silently_authorize_or_extend_execution():
    week = analysis.week_readiness()
    assert week["expected_steps"] == 3360
    assert week["expected_states"] == 3361
    assert week["tail_example"]["target_end_s"] == 612000
    assert replay_smoke.validation_budget(True) == (88200, 490)
    assert week["verdict"] == "BLOCKED"
