"""Post-hoc forecast metrics and network-specific settlement summaries."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_training import PRODUCTS


def baseline_gate(reference: Path, current: Path, *, tolerance: float = 1e-12) -> dict:
    """Check the whole episode, KPI JSON and market/forecast log, not only aggregates."""
    maximum_differences = {}
    for suffix, kwargs in (
        ("000-01_episode.csv", {"sep": ";", "decimal": ","}),
        ("bidding_log.csv", {}),
    ):
        left = pd.read_csv(reference / f"baseline_{suffix}", **kwargs)
        right = pd.read_csv(current / f"baseline_{suffix}", **kwargs)
        if left.shape != right.shape or list(left) != list(right):
            raise RuntimeError(f"B0 gate failed: dimensions/columns differ in {suffix}")
        max_difference = 0.0
        for column in left:
            if pd.api.types.is_numeric_dtype(left[column]):
                if not np.allclose(left[column], right[column], rtol=0, atol=tolerance, equal_nan=True):
                    raise RuntimeError(f"B0 gate failed: numeric mismatch {suffix}:{column}")
                delta = (left[column].astype(float) - right[column].astype(float)).abs().max()
                max_difference = max(max_difference, float(delta) if pd.notna(delta) else 0.0)
            elif not left[column].fillna("").equals(right[column].fillna("")):
                raise RuntimeError(f"B0 gate failed: categorical mismatch {suffix}:{column}")
        maximum_differences[suffix] = max_difference
    left = json.loads((reference / "baseline_000-01_episode_evaluation.json").read_text())
    right = json.loads((current / "baseline_000-01_episode_evaluation.json").read_text())
    if left != right:
        raise RuntimeError("B0 gate failed: evaluation JSON differs")
    return {"passed": True, "absolute_tolerance": tolerance, "maximum_differences": maximum_differences}


def candidate_audit(scenario: pd.DataFrame, reference: Path, config: dict, start: pd.Timestamp) -> list[dict]:
    episode = pd.read_csv(reference / "baseline_000-01_episode.csv", sep=";", decimal=",")
    bidding = pd.read_csv(reference / "baseline_bidding_log.csv")
    window = scenario.loc[(scenario.index >= start) & (scenario.index < start + pd.Timedelta(days=1))]
    if len(window) != 1440:
        raise ValueError("Candidate audit requires a complete 24 h scenario window")
    candidates = []
    for agent in config["agents"]:
        if agent["type"] != "consumer":
            continue
        name = agent["name"]
        base = agent["config"]["base_config"]
        signal = agent["config"]["model_config"]["model_parameters"]["demand_signal"]
        values = window[signal]
        market = base["connections_markets"][0]
        rows = bidding[bidding.market_id == market]
        settled = rows[rows.settlement_start_s.notna()]
        inactive = bool((values.abs() <= 1e-9).all())
        injection = bool(values.max() > 1e-9)
        classification = (
            "B: inactive" if inactive else "D: signed Ridge model limitation" if injection else "A: include"
        )
        candidates.append(
            {
                "agent": name,
                "network": market,
                "signal": signal,
                "classification": classification,
                "sample_cadence_s": 60,
                "sample_count": len(values),
                "nonzero_count": int((values.abs() > 1e-9).sum()),
                "nonzero_fraction": float((values.abs() > 1e-9).mean()),
                "scenario_absolute_energy_kwh": float(values.abs().sum() / 60),
                "physical_absolute_energy_kwh": float(
                    episode[base["env_inputs"]["fHeatEnergy"]].iloc[1:].abs().sum() / 20
                ),
                "mean_kw": float(values.mean()),
                "std_kw": float(values.std(ddof=0)),
                "min_kw": float(values.min()),
                "max_kw": float(values.max()),
                "sign": "mixed"
                if values.min() < -1e-9 and injection
                else "injection"
                if injection
                else "withdrawal/zero",
                "nonzero_bid_count": int(
                    ((rows[f"buy_bid_{name}"].fillna(0) + rows[f"sell_bid_{name}"].fillna(0)) > 0).sum()
                ),
                "cleared_buy_kwh": float(settled[f"settled_buy_{name}"].sum()),
                "cleared_sell_kwh": float(settled[f"settled_sell_{name}"].sum()),
                "balancing_signed_kwh": float(settled[f"settled_balancing_energy_{name}"].sum()),
                "balancing_absolute_kwh": float(settled[f"settled_balancing_energy_{name}"].abs().sum()),
            }
        )
    return candidates


def settlement_metrics(bidding: pd.DataFrame, config: dict, selected: tuple[str, ...]) -> dict:
    result = {}
    for network in ("HNHT", "HNLT"):
        rows = bidding[(bidding.market_id == network) & bidding.settlement_start_s.notna()]
        if rows.duplicated(["settlement_start_s", "settlement_end_s"]).any():
            raise ValueError(f"Duplicate settlement intervals in {network}")
        participants = [
            a["name"]
            for a in config["agents"]
            if a["type"] != "market" and network in a["config"]["base_config"]["connections_markets"]
        ]
        members = [
            a["name"]
            for a in config["agents"]
            if a["type"] not in ("market", "system_operator")
            and network in a["config"]["base_config"]["connections_markets"]
        ]
        balances = rows[[f"settled_balancing_energy_{name}" for name in members]]
        if balances.isna().any().any():
            raise ValueError(f"Incomplete component settlement in {network}")
        forecast_names = [name for name in members if name in selected]
        structural_names = [a["name"] for a in config["agents"] if a["name"] in members and a["type"] != "consumer"]
        forecast = rows[[f"settled_balancing_energy_{name}" for name in forecast_names]].abs().sum().sum()
        structural = rows[[f"settled_balancing_energy_{name}" for name in structural_names]].abs().sum().sum()
        result[network] = {
            "settlement_count": len(rows),
            "cleared_buy_kwh": float(rows[[f"settled_buy_{name}" for name in participants]].sum().sum()),
            "cleared_sell_kwh": float(rows[[f"settled_sell_{name}" for name in participants]].sum().sum()),
            "balancing_positive_kwh": float(balances.clip(lower=0).sum().sum()),
            "balancing_negative_kwh": float(balances.clip(upper=0).sum().sum()),
            "balancing_gross_kwh": float(balances.abs().sum().sum()),
            "forecast_consumer_balancing_kwh": float(forecast),
            "structural_balancing_kwh": float(structural),
            "unchanged_consumer_balancing_kwh": float(balances.abs().sum().sum() - forecast - structural),
            "component_balancing_absolute_kwh": {
                name: float(rows[f"settled_balancing_energy_{name}"].abs().sum()) for name in members
            },
        }
    return result


def forecast_records(bidding: pd.DataFrame, config: dict, selected: tuple[str, ...]) -> pd.DataFrame:
    records = []
    for agent in config["agents"]:
        name = agent["name"]
        if name not in selected:
            continue
        network = agent["config"]["base_config"]["connections_markets"][0]
        rows = bidding[(bidding.market_id == network) & (bidding.record_type == "clearing")]
        for _, row in rows.iterrows():
            predicted, actual = row[f"forecast_point_kw_{name}"], row[f"actual_target_kw_{name}"]
            if not np.isfinite(predicted) or not np.isfinite(actual):
                raise ValueError(f"Missing forecast/target pair: {name}")
            duration, lead = int(row.product_type), int(row.lead_time)
            if (duration, lead) not in PRODUCTS:
                raise ValueError("Unexpected forecast horizon")
            cutoff = float(row[f"forecast_information_cutoff_s_{name}"])
            provider = row[f"forecast_provider_id_{name}"]
            status = row[f"forecast_status_{name}"]
            if not np.isfinite(cutoff):
                raise ValueError(f"Non-finite information cutoff: {name}")
            if row[f"forecast_target_start_s_{name}"] != row.scenario_time + lead:
                raise ValueError("Forecast target start does not match issue and lead time")
            if row[f"forecast_target_end_s_{name}"] != row.scenario_time + lead + duration:
                raise ValueError("Forecast target end does not match product duration")
            if provider in ("persistence", "ridge_regression") and cutoff > row.scenario_time:
                raise ValueError("Causal forecast cutoff is after issue time")
            records.append(
                {
                    "agent": name,
                    "network": network,
                    "issued_at_s": row.scenario_time,
                    "provider": provider,
                    "model_version": row.get(f"forecast_model_version_{name}", ""),
                    "status": status,
                    "information_cutoff_s": cutoff,
                    "product_duration_s": duration,
                    "lead_time_s": lead,
                    "target_start_s": row[f"forecast_target_start_s_{name}"],
                    "target_end_s": row[f"forecast_target_end_s_{name}"],
                    "predicted_raw_kw": predicted,
                    "actual_raw_kw": actual,
                    "error_kw": predicted - actual,
                    "predicted_market_demand_kw": row[f"forecast_market_demand_kw_{name}"],
                }
            )
    return pd.DataFrame(records)


def forecast_scores(records: pd.DataFrame) -> list[dict]:
    scores = []
    for keys in (("agent", "product_duration_s", "lead_time_s"), ("product_duration_s", "lead_time_s")):
        for identity, group in records.groupby(list(keys)):
            errors = group.error_kw.to_numpy()
            scores.append(
                {key: str(value) if key == "agent" else int(value) for key, value in zip(keys, identity, strict=True)}
                | {
                    "count": len(errors),
                    "mae_kw": float(np.mean(np.abs(errors))),
                    "rmse_kw": float(np.sqrt(np.mean(errors**2))),
                    "fallback_count": int(group.status.astype(str).str.contains("fallback").sum()),
                }
            )
    return scores


def system_metrics(episode: pd.DataFrame, evaluation: dict) -> dict:
    """Reuse saved official KPIs; MAE follows their one-sided temperature error."""
    result = {
        "costs_eur": evaluation["costs"]["costs_total"]["value"],
        "co2_kg": evaluation["CO2_emissions"]["CO2_emissions_sum"]["value"],
        "electricity_consumption_kwh": evaluation["energy_efficiency"]["energy_electrical_consumption"]["value"],
        "gas_consumption_kwh": evaluation["energy_efficiency"]["energy_gas_consumption"]["value"],
    }
    production = episode.bProductionModeActivated.astype(bool)
    for prefix, column, target, heating in (
        ("hnht", "HNHT_localState_fUpperTemperature", np.where(production, 70, 55), True),
        ("hnlt_heating", "HNLT_localState_fMidTemperature", np.where(production, 34, 40), True),
        ("hnlt_cooling", "HNLT_localState_fMidTemperature", np.where(production, 40, 46), False),
    ):
        deviation = episode[column] - target
        error = np.minimum(0, deviation) if heating else np.maximum(0, deviation)
        result[f"{prefix}_mae_k"] = float(np.abs(error).mean())
        result[f"{prefix}_rmse_k"] = evaluation["security_of_supply"][f"{prefix}_rmse"]["value"]
    statuses = {
        "chp1": "HNHT_CHP1System_CHP_bStatusOn",
        "chp2": "HNHT_CHP2System_CHP_bStatusOn",
        "boiler": "HNHT_CondensingBoilerSystem_controlState_bStatusOn",
        "hp": "diagnostic_HP_internal_physical_bStatusOn",
        "hex": "HNHT_HNLT_HeatExchanger1System_controlState_bStatusOn",
        "hvfa": "HNLT_HVFASystem_controlState_bStatusOn",
        "octm": "HNLT_OuterCapillaryTubeMats_controlState_bStatusOn",
        "vsi": "HNHT_VSIStorageSystem_controlState_bStatusOn",
    }
    for name, column in statuses.items():
        result[f"{name}_runtime_h"] = float((episode[column].iloc[1:] > 0.1).sum() * 180 / 3600)
    return result
