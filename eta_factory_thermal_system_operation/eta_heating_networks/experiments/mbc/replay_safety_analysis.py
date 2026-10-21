"""Authorization, timing and heat-pump evidence from saved samples, not new simulation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_analysis import (
    INPUT_SIGNALS,
    require,
)

HP_Q = "HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate"
HP_P = "HNHT_HNLT_HeatPump1System_P_el"
PERMISSION = "Strategy_localState_bAlgorithmPermission_HNLT"


def sampled_episodes(mask: pd.Series) -> pd.DataFrame:
    """Half-open sample windows; true within-step switching times are not available."""
    require(mask.index.to_series().diff().dropna().eq(180).all(), "Episode detector requires regular 180-s evidence")
    groups = mask.ne(mask.shift()).cumsum()
    rows = []
    for _, group in mask.loc[mask].groupby(groups):
        first, last = int(group.index[0]), int(group.index[-1])
        rows.append(
            {
                "first_flagged_s": first,
                "last_flagged_s": last,
                "sample_window_end_s": last + 180,
                "samples": len(group),
                "equivalent_sample_hours": len(group) * 0.05,
                "entry_bracket_start_s": max(0, first - 180),
                "recovery_bracket_end_s": last + 180,
            }
        )
    return pd.DataFrame(rows)


def source_coordinate(dataset, time_s: int) -> dict:
    t = min(max(time_s, 0), 604620)
    row = dataset.source_mapping.iloc[t // 60]
    return {"time_s": t, "source_utc": row.source_timestamp_utc, "source_day_position": int(row.source_day_position)}


def authorization_review(run, dataset) -> tuple[dict, dict[str, pd.DataFrame]]:
    episode, market = run.episode, run.traces["market"]
    mask = episode[PERMISSION].iloc[:-1].eq(0)
    events = sampled_episodes(mask)
    rows = []
    for event in events.to_dict("records"):
        start, end = event["first_flagged_s"], event["sample_window_end_s"]
        before, recovery = max(start - 180, 0), min(end, 604800)
        local = episode.loc[start : end - 180]
        cleared = market.loc[market.time.ge(start) & market.time.lt(end) & market.record_type.eq("clearing")]
        settled = market.loc[market.time.ge(start) & market.time.lt(end) & market.settlement_status.eq("completed")]
        row = event | {
            "source_first_decision_utc": source_coordinate(dataset, start)["source_utc"],
            "source_last_decision_utc": source_coordinate(dataset, end - 180)["source_utc"],
            "source_sample_window_end_utc": source_coordinate(dataset, end)["source_utc"],
            "source_first_driving_input_utc": source_coordinate(dataset, start - 180)["source_utc"],
            "HNHT_mid_min_C": local.HNHT_localState_fMidTemperature.min(),
            "HNHT_mid_max_C": local.HNHT_localState_fMidTemperature.max(),
            "HNLT_mid_before_C": episode.loc[before, "HNLT_localState_fMidTemperature"],
            "HNLT_mid_first_C": local.HNLT_localState_fMidTemperature.iloc[0],
            "HNLT_mid_min_C": local.HNLT_localState_fMidTemperature.min(),
            "HNLT_mid_max_C": local.HNLT_localState_fMidTemperature.max(),
            "HNLT_mid_recovery_C": episode.loc[recovery, "HNLT_localState_fMidTemperature"],
            "HP_selected_on_samples": local.diagnostic_HP_internal_top_selectControlMode_bSetStatusOn.ge(0.5).sum(),
            "HP_mbc_applied_on_samples": local.HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm.ge(0.5).sum(),
            "HP_physical_on_samples": local.diagnostic_HP_internal_physical_bStatusOn.ge(0.5).sum(),
            "HP_electric_kwh_right_samples": local[HP_P].sum() * 0.05,
            "HEX_physical_on_samples": local.HNHT_HNLT_HeatExchanger1System_controlState_bStatusOn.ge(0.5).sum(),
            "production_on_samples": local.bProductionModeActivated.ge(0.5).sum(),
            "heating_on_samples": local.bHeatingModeActivated.ge(0.5).sum(),
        }
        for network in ("HNHT", "HNLT"):
            c, s = cleared.loc[cleared.market_id.eq(network)], settled.loc[settled.market_id.eq(network)]
            row[f"{network}_clearing_rows"] = len(c)
            row[f"{network}_cleared_incremental_buy_kwh"] = c.total_cleared_buy_qty.sum()
            row[f"{network}_settled_periods"] = len(s)
        rows.append(row)
    denied_times = episode.index[episode[PERMISSION].eq(0)]
    market_during = market.loc[market.time.isin(denied_times)].copy()
    columns = [
        c
        for c in episode
        if any(
            key in c
            for key in (
                "AlgorithmPermission",
                "localState_f",
                "localStorageState_f",
                "bSetStatusOn",
                "bStatusOn",
                "fHeatFlowRate",
                "conditionCheck",
                "systemFlowControl",
            )
        )
        or c in (HP_Q, HP_P, "bProductionModeActivated", "bHeatingModeActivated", "T_ambient")
    ]
    summary = {
        "classification": "PARTIALLY EXPLAINED",
        "events": len(events),
        "samples": int(mask.sum()),
        "sample_hours": float(mask.sum() * 0.05),
        "longest_sample_hours": float(events.equivalent_sample_hours.max()) if not events.empty else 0.0,
        "true_continuous_duration": None,
        "meaning": "FMU local temperature-dependent algorithm permission, not human operator authorization",
        "whole_mas_disabled": False,
        "market_activity_continues": bool(len(market_during)),
        "supply_interruption_verified": False,
        "HP_and_network_permission_mismatches": int(
            episode.diagnostic_HP_internal_bAlgorithmPermission.ne(
                episode.Strategy_localState_bAlgorithmPermission_HNHT * episode[PERMISSION]
            ).sum()
        ),
        "evidence_gaps": "Private RangeCheck/selector source and all component selector outputs not saved; "
        "sampled brackets do not certify exact switching times or network safety",
    }
    return summary, {
        "authorization_episodes": pd.DataFrame(rows),
        "authorization_market": market_during,
        "authorization_timeline": episode[columns].reset_index(),
    }


def end_sample_energy_kwh(power_kw, step_s: float = 180) -> float:
    require(step_s > 0 and np.isfinite(step_s), "Invalid integration step")
    values = np.asarray(power_kw, dtype=float)
    require(np.isfinite(values).all(), "Nonfinite power evidence")
    return float(values.sum() * step_s / 3600)


def hp_energy_review(run) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    e = run.episode.iloc[1:]
    q, p = e[HP_Q], e[HP_P]
    t1, t2 = e.diagnostic_HP_internal_conditionCheck_T1, e.diagnostic_HP_internal_conditionCheck_T2
    guarded = t1.between(273.15, 323.15) & t2.between(273.15, 353.15)
    active = (
        guarded
        & e.diagnostic_HP_internal_physical_bStatusOn.ge(0.5)
        & e.diagnostic_HP_internal_bAlgorithmPermission.ge(0.5)
        & p.gt(0.01)
        & q.gt(0)
    )
    masks = {
        "all": pd.Series(True, index=e.index),
        "positive_electric": p.gt(0.01),
        "guarded_authorized_active": active,
        "permission_denied": e.diagnostic_HP_internal_bAlgorithmPermission.eq(0),
        "T1_outside": ~t1.between(273.15, 323.15),
        "electric_OFF_or_tiny": p.le(0.01),
    }
    rows = []
    for name, mask in masks.items():
        electric = end_sample_energy_kwh(p.loc[mask])
        heat = end_sample_energy_kwh(q.loc[mask])
        rows.append(
            {
                "filter": name,
                "samples": int(mask.sum()),
                "right_sample_hours": mask.sum() * 0.05,
                "sink_meter_signed_kwh": heat,
                "sink_meter_magnitude_kwh": q.loc[mask].abs().sum() * 0.05,
                "electric_kwh": electric,
                "apparent_heating_energy_ratio": heat / electric
                if name == "guarded_authorized_active" and electric > 0
                else None,
                "independent_source_kwh": None,
                "independent_physical_residual_kwh": None,
                "note": "Overlapping filters; boundary-specific ratio, not intrinsic compressor COP",
            }
        )
    hot = abs(q.to_numpy()).reshape(672, 5).sum(axis=1) * 0.05
    electric = abs(p.to_numpy()).reshape(672, 5).sum(axis=1) * 0.05
    cold = np.maximum(hot - electric, 0)
    market = run.traces["market"]
    settled = market.loc[market.market_id.eq("HNLT") & market.settlement_status.eq("completed")]
    stored = settled.settled_real_energy_neg_HeatPump1System.to_numpy()
    require(np.allclose(cold, stored, atol=1e-8, rtol=0), "HP source ledger does not reproduce its existing formula")
    periods = pd.DataFrame(
        {
            "end_s": np.arange(900, 604801, 900),
            "hot_magnitude_kwh": hot,
            "electric_kwh": electric,
            "book_source_inferred_kwh": cold,
            "book_clipping_residual_kwh": hot - electric - cold,
            "independent_physical_residual_kwh": None,
        }
    )
    summary = {
        "classification": "NOT VERIFIABLE",
        "heating_application": "HNHT sink / HNLT source; nested nControlMode is 2 in all saved samples",
        "missing": "Independent compatible cold-side heat-flow measurement, internal volume-energy change, "
        "loss terms and private component temperature-sensor connection source",
        "book_source_kwh": float(cold.sum()),
        "book_clipping_residual_kwh": float((hot - electric - cold).sum()),
        "book_clipped_periods": int((hot < electric).sum()),
        "sampling": "Physical outputs at t integrate the preceding interval; scenario state at t is already next input",
        "unit_error_causation": "NOT VERIFIED: no counterfactual physical execution or internal load readback",
    }
    return summary, pd.DataFrame(rows), periods


def timing_review(run) -> pd.DataFrame:
    rows = []
    for agent in run.config["agents"]:
        if agent["name"] not in INPUT_SIGNALS:
            continue
        signal = INPUT_SIGNALS[agent["name"]]
        state = agent["config"]["base_config"]["env_inputs"]["fHeatEnergy"]
        values = run.episode[state]
        applied = run.traces["inputs"][signal]
        require(np.allclose(values.iloc[:-1], applied, atol=1e-12, rtol=0), "Saved scenario-state timing differs")
        rows.append(
            {
                "agent": agent["name"],
                "applied_ZOH_profile_signed_kwh": applied.sum() * 0.05,
                "existing_right_sample_ledger_profile_signed_kwh": values.iloc[1:].sum() * 0.05,
                "difference_kwh": (values.iloc[1:].sum() - applied.sum()) * 0.05,
                "meaning": "Exogenous profile accounting timing, not delivered fluid heat; no settlement changes",
            }
        )
    return pd.DataFrame(rows)


def hnlt_peak_review(run, dataset) -> tuple[dict, pd.DataFrame]:
    e = run.episode
    time = int(e.HNLT_localState_fUpperTemperature.idxmax())
    row = e.loc[time]
    targets = next(agent for agent in run.config["agents"] if agent["name"] == "BufferStorage_HNLT")
    params = targets["config"]["model_config"]["model_parameters"]
    production = row.bProductionModeActivated >= 0.5
    target = params["target_temperature_production"] if production else params["target_temperature_heating"]
    summary = {
        "time_s": time,
        "elapsed_h": time / 3600,
        "observation_context": source_coordinate(dataset, time),
        "preceding_physical_input": source_coordinate(dataset, time - 180),
        "raw_state": row.to_dict(),
        "applied_action_preceding_interval": run.actions.loc[time - 180].to_dict(),
        "new_decision_action": run.actions.loc[time].to_dict(),
        "SO_mean_temperature_C": float(
            (row.HNLT_localState_fUpperTemperature + row.HNLT_localState_fLowerTemperature) / 2
        ),
        "SO_target_C": target,
        "nominal_mid_permission_upper_C": 50 if production else 55,
        "hard_safety_compliance": "NOT ASSESSED: no approved certified envelope or continuous-time observation",
        "setpoint_tracking": "Nominal SO target and nominal mid-node permission reference exceeded",
        "explanation": "HEX delivery exceeds OCTM cooling at the peak, no prescribed UFH/ICTM/Compressor/CMS load "
        "then; local instantaneous net is not a complete storage/network heat balance",
    }
    return summary, e.loc[time - 7200 : time + 3600].reset_index()
