"""Read-only checks on saved evidence, never a new physical execution or training run."""

from __future__ import annotations

from copy import copy

import pytest
from eta_ctrl.core import EtaCtrl
from eta_ctrl.envs.sim_env import SimEnv

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import replay_week_analysis as audit
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.providers import PersistenceForecastProvider


@pytest.fixture(autouse=True)
def forbid_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Saved-week analysis must not execute an FMU, controller or forecast provider")

    for name in ("play", "prepare_model", "_prepare_environments"):
        monkeypatch.setattr(EtaCtrl, name, forbidden)
    monkeypatch.setattr(SimEnv, "_init_simulator", forbidden)
    monkeypatch.setattr(SimEnv, "step", forbidden)
    monkeypatch.setattr(PersistenceForecastProvider, "predict", forbidden)


@pytest.fixture(scope="module")
def saved():
    if not audit.DEFAULT_RUN.exists():
        pytest.skip("Original ignored weekly artifacts are required; never reconstruct them")
    return audit.load_week(audit.DEFAULT_RUN)


def test_lifecycle_joins_and_native_episode_digest(saved):
    assert len(saved.episode) == 3361
    assert len(saved.actions) == 3360
    assert all(join in saved.episode.index and join in saved.actions.index for join in audit.JOINS)
    assert saved.episode.index[-1] == 604800
    result, agents = audit.audit_settlements(saved)
    assert result["status"] == "PASS"
    assert result["maximum_measured_interval_error_kwh"] < 1e-10
    assert result["numeric_state_log_sha256"] == "2370436217e245ddf6492b517a0f5551c986e0fb04aec79caed02003a3fdaf9f"
    assert all(value["completed_periods"] == 672 for value in result["networks"].values())
    assert len(agents) == 18


def test_all_saved_persistence_values_equal_last_completed_source_minute(saved):
    result = audit.audit_provenance(saved)
    assert result["forecast_records"] == 7038
    assert result["history_reads"] == 14076
    assert result["simulator_instances"] == 1


def test_products_terminal_cutoffs_prices_and_bids(saved):
    result = audit.audit_products_and_prices(saved)
    assert result["eligible_product_identities"] == 1173
    assert result["rejected_offers"] == 3
    assert result["price_reads"] == 11730
    consumers = audit.consumer_bid_table(saved)
    assert len(consumers) == 6
    assert consumers.forecast_records.eq(1173).all()


def test_duplicate_settlement_is_rejected_without_modifying_saved_files(saved):
    changed = copy(saved)
    changed.traces = dict(saved.traces)
    changed.traces["market"] = saved.traces["market"].copy(deep=True)
    index = changed.traces["market"].index[changed.traces["market"].settlement_status.eq("completed")][0]
    changed.traces["market"].loc[index, "settlement_end_s"] = 1800
    with pytest.raises(ValueError, match="Missing, duplicate or unordered settlement"):
        audit.audit_settlements(changed)


def test_changed_terminal_physical_evidence_is_rejected(saved):
    changed = copy(saved)
    changed.episode = saved.episode.copy(deep=True)
    changed.episode.loc[604800, "HNHT_localState_fUpperTemperature"] += 0.01
    with pytest.raises(ValueError, match="state digest differs"):
        audit.audit_settlements(changed)


def test_future_information_cutoff_is_rejected(saved):
    changed = copy(saved)
    changed.forecasts = saved.forecasts.copy(deep=True)
    changed.forecasts.loc[0, "forecast_information_cutoff_s"] = 0
    with pytest.raises(ValueError, match="information cutoff"):
        audit.provenance_and_causality(changed)


def test_thermal_interlocks_are_not_conflated_with_thermal_acceptance(saved):
    result = audit.hp_review(saved)
    assert result["T1_outside_samples"] == 562
    assert result["permission_denied_samples"] == 348
    assert result["outside_electric_power_max_abs_kw"] == 0
    assert result["outside_internal_request_max_abs"] == 0
    assert result["outside_mbc_on_samples"] == 0
    assert result["outside_selected_on_samples"] == 165
    assert result["outside_zero_source_flow_samples"] == 389
    assert result["hot_side_magnitude_kwh"] > result["hot_side_signed_kwh"]
    assert result["permission_denied_selected_differs_from_mbc_samples"] == 293
    assert result["permission_granted_post_initial_selection_mismatches"] == 0
    events = audit.event_table(saved)
    assert events.loc[events.kind.eq("HP_T1_outside"), "samples"].sum() == 562
    assert events.loc[events.kind.eq("HNLT_permission_denied"), "samples"].sum() == 348


def test_analysis_tables_keep_physical_sources_unchanged(saved):
    before = {file.name: audit.sha256(file) for file in saved.directory.iterdir() if file.is_file()}
    original = saved.episode.copy(deep=True)
    tables = audit.thermal_tables(saved)
    assert len(tables["joins"]) == 6
    assert len(tables["switching"]) == 8
    assert tables["temperatures"].unit.eq("degC").all()
    assert saved.episode.equals(original)
    assert {file.name: audit.sha256(file) for file in saved.directory.iterdir() if file.is_file()} == before


def test_static_load_unit_discrepancy_is_reported_not_silently_corrected(saved):
    table = audit.load_integration_table(saved)
    assert len(table) == 2
    assert table.documented_profile_unit.eq("kW").all()
    assert table.fmu_internal_unit.eq("W").all()
    assert table.scenario_scale_multiplier.eq(1).all()
    assert table.external_scale_multiplier.eq(1).all()
    assert table.visible_modelica_direct_connection.all()
    assert table.profile_signed_kwh.lt(-70).all()
    assert table.meter_magnitude_kwh.lt(3).all()


def test_cli_can_only_dispatch_saved_analysis(monkeypatch, capsys):
    called = []
    monkeypatch.setattr(audit, "analyze", lambda directory: called.append(directory) or directory)
    assert audit.main([]) == 0
    assert called == [audit.DEFAULT_RUN]
    assert "no physical execution" in capsys.readouterr().out
