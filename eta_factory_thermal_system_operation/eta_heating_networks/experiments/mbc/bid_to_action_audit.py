"""Offline audit of saved forecast runs. No controller, FMU, or market is run."""

from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    BASELINE_MBC_ACTIONS,
    MBCActionMap,
    MBCComponentActionAdapter,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_exchanger import HeatExchangerAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_pump import HeatPumpAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.storage import StorageAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.trader import TraderAgent

NETWORK_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = NETWORK_ROOT.parents[1]
VARIANTS = ("B0", "F2", "F3")
TARGETS = ("StaticHeatingSystem", "UnderfloorHeatingSystem", "InnerCapillaryTubeMatsSystem")
COMPONENTS = {
    "CHP1System": ("HNHT_CHP1System", "HNHT_CHP1System_CHP_bStatusOn", "WMZ32x"),
    "CHP2System": ("HNHT_CHP2System", "HNHT_CHP2System_CHP_bStatusOn", "WMZ32x"),
    "CondensingBoilerSystem": ("HNHT_CondensingBoilerSystem", None, "WMZ331"),
    "VSIStorageSystem": ("HNHT_VSIStorageSystem", None, "WMZ305"),
    "HVFAStorageSystem": ("HNLT_HVFASystem", None, "WMZ7x0"),
    "HeatPump1System": ("HNHT_HNLT_HeatPump1System", "diagnostic_HP_internal_physical_bStatusOn", "WMZ342"),
    "HeatExchanger1System": ("HNHT_HNLT_HeatExchanger1System", None, "WMZ215"),
    "OuterCapillaryTubeMatsSystem": ("HNLT_OuterCapillaryTubeMats", None, "WMZ235"),
}
TOLERANCE = 1e-9


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def changed(left: object, right: object) -> bool:
    return not bool(np.allclose(left, right, atol=TOLERANCE, rtol=0, equal_nan=True))


def replay_agent(agent: dict, environment: dict) -> TraderAgent:
    """Construct only the inputs of the original clearing/action methods, without setup."""
    classes = {"storage": StorageAgent, "heat_pump": HeatPumpAgent, "heat_exchanger": HeatExchangerAgent}
    cls = classes.get(agent["type"], TraderAgent)
    obj = cls.__new__(cls)
    obj.agent_config = agent["config"]
    obj.experiment_config = environment
    obj.trading_time = 900
    obj.products = {900: [0], 3600: [0, 3600, 7200]}
    return obj


def empty_slot(markets: list[str]) -> dict:
    result = dict.fromkeys(
        ("cleared_energy_pos", "cleared_energy_neg", "real_energy_pos", "real_energy_neg", "price_pos", "price_neg"),
        0.0,
    )
    for market in markets:
        for product in (900, 3600):
            result[f"{product}_{market}"] = 0.0
            result[f"price_{product}_{market}"] = 0.0
    return result


def reconstruct_allocations(bidding: pd.DataFrame, config: dict) -> dict:
    """Replay actual trade messages, distributing forward products as production does."""
    ledgers = {}
    for agent in config["agents"]:
        if agent["type"] == "market":
            continue
        markets = agent["config"]["base_config"]["connections_markets"]
        ledger = [empty_slot(markets) for _ in range(108)]
        obj = replay_agent(agent, config["environment_specific"])
        rows = bidding[(bidding.record_type == "clearing") & bidding.market_id.isin(markets)]
        for row in rows.itertuples():
            origin = int(row.time) // 900
            obj.trading_table = ledger[origin:]
            for side in ("buy", "sell"):
                quantity = float(getattr(row, f"cleared_{side}_{agent['name']}"))
                if quantity <= 0:
                    continue
                obj._process_clearing(
                    {
                        "trade_type": side,
                        "product_type": int(row.product_type),
                        "product_lead_time": int(row.lead_time),
                        "quantity": quantity,
                        "price": float(row.clearing_price),
                        "sender_id": row.market_id,
                    }
                )
        for market in markets:
            settled = bidding[(bidding.market_id == market) & bidding.settlement_start_s.notna()]
            for row in settled.itertuples():
                slot = ledger[int(row.settlement_start_s) // 900]
                q = sum(slot[f"{product}_{market}"] for product in obj.products)
                recorded = getattr(row, f"settled_buy_{agent['name']}") + getattr(row, f"settled_sell_{agent['name']}")
                if changed(q, recorded):
                    raise ValueError(f"Allocation replay differs from settlement: {agent['name']}/{market}")
        ledgers[agent["name"]] = ledger
    return ledgers


def requested_action(agent: dict, environment: dict, slot: dict, observation: dict) -> dict:
    obj = replay_agent(agent, environment)
    obj.trading_table = [slot]
    obj.observations = [observation]
    return obj.set_actions()


def action_trace(episode: pd.DataFrame, config: dict, ledgers: dict, variant: str, start: pd.Timestamp) -> pd.DataFrame:
    adapter = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS)
    action_map = MBCActionMap(list(BASELINE_MBC_ACTIONS))
    agents = {a["name"]: a for a in config["agents"]}
    records = []
    for step in range(480):
        observation = episode.iloc[step].to_dict()
        written = episode.iloc[step + 1].to_dict()
        all_requests = {}
        for name in COMPONENTS:
            all_requests.update(
                requested_action(agents[name], config["environment_specific"], ledgers[name][step // 5], observation)
            )
        # RuleBased.predict concatenates into its Box(dtype=float32) action buffer.
        adapted = action_map.map_action(adapter.adapt(all_requests, observation).astype(np.float32))
        expected = episode.loc[step + 1, list(BASELINE_MBC_ACTIONS)].to_numpy(dtype=float)
        if changed(adapted, expected):
            raise ValueError(f"Offline action replay differs from recorded action: {variant}/{step}")
        for name, (prefix, status, meter) in COMPONENTS.items():
            base = agents[name]["config"]["base_config"]
            outputs = base["env_outputs"]
            slot = ledgers[name][step // 5]
            row = {
                "variant": variant,
                "component": name,
                "time_s": step * 180,
                "timestamp_utc": (start + pd.Timedelta(seconds=step * 180)).isoformat(),
                "period": step // 5,
                "requested_on": all_requests[outputs["bSetStatusOn"]],
                "requested_power_kw": all_requests.get(outputs.get("fSetPoint"), np.nan),
                "requested_loading": all_requests.get(outputs.get("bLoading"), np.nan),
                "written_on": written[outputs["bSetStatusOn"]],
                "written_setpoint": written.get(outputs.get("fSetPoint"), np.nan),
                "written_loading": written.get(outputs.get("bLoading"), np.nan),
                "algorithm_mode": written[f"{prefix}_control_bAlgorithmModeActivated"],
                "physical_status": written[status or f"{prefix}_controlState_bStatusOn"],
                "physical_heat_kw": written[f"{prefix}_{meter}_sensorState_fHeatFlowRate"],
                "allocated_sell_kwh": slot["cleared_energy_pos"],
                "allocated_buy_kwh": slot["cleared_energy_neg"],
                "selected_on": np.nan,
                "selected_setpoint": np.nan,
                "selection_evidence": "selector not recorded; do not equate physical status with selection",
            }
            for market in ("HNHT", "HNLT"):
                row[f"allocation_{market}_kwh"] = sum(slot.get(f"{p}_{market}", 0.0) for p in (900, 3600))
            if name == "HeatPump1System":
                row.update(
                    selected_on=written["diagnostic_HP_internal_top_selectControlMode_bSetStatusOn"],
                    selected_setpoint=written["diagnostic_HP_internal_heatPump_selectSetPoint_fSetPoint"],
                    selection_evidence="top-level ON and nested setpoint recorded in FMU diagnostics",
                    nested_selected_on=written["diagnostic_HP_internal_heatPump_selectControlMode_bSetStatusOn"],
                    physical_electric_kw=written[f"{prefix}_P_el"],
                )
            elif name == "VSIStorageSystem":
                row.update(
                    selected_on=written[f"{prefix}_controlState_bStatusOn"],
                    selection_evidence="FMU XML valueReference alias of selectControlMode.bSetStatusOn",
                )
            if name == "HVFAStorageSystem":
                row["selected_loading"] = written["HNLT_HVFASystem_bLoading"]
            records.append(row)
    return pd.DataFrame(records)


def forecast_comparisons(logs: dict, start: pd.Timestamp) -> pd.DataFrame:
    records = []
    keys = ["market_id", "time", "product_type", "lead_time"]
    reference = logs["B0"].query("record_type == 'clearing'").set_index(keys)
    for variant in VARIANTS[1:]:
        candidate = logs[variant].query("record_type == 'clearing'").set_index(keys)
        if not reference.index.equals(candidate.index):
            raise ValueError("Product/decision identities differ")
        for identity, base in reference.iterrows():
            network, time, product, lead = identity
            other = candidate.loc[identity]
            names = TARGETS[:1] if network == "HNHT" else TARGETS[1:]
            for name in names:
                demand = f"forecast_market_demand_kw_{name}"
                bid_keys = [f"{s}_bid_{name}" for s in ("buy", "sell")]
                clear_keys = [f"cleared_{s}_{name}" for s in ("buy", "sell")]
                d_forecast = changed(base[demand], other[demand])
                d_bid = changed(base[bid_keys].to_numpy(float), other[bid_keys].to_numpy(float))
                d_clear = changed(base[clear_keys].to_numpy(float), other[clear_keys].to_numpy(float))
                category = "A" if d_forecast and not d_bid else "B" if d_forecast and not d_clear else "continues"
                if not d_forecast:
                    category = "no_forecast_difference"
                records.append(
                    {
                        "variant": variant,
                        "network": network,
                        "consumer": name,
                        "time_s": time,
                        "timestamp_utc": (start + pd.Timedelta(seconds=int(time))).isoformat(),
                        "product_duration_s": product,
                        "lead_time_s": lead,
                        "base_forecast_kw": base[demand],
                        "forecast_kw": other[demand],
                        "forecast_delta_kw": other[demand] - base[demand],
                        "base_bid_kwh": float(base[bid_keys].sum()),
                        "bid_kwh": float(other[bid_keys].sum()),
                        "base_cleared_kwh": float(base[clear_keys].sum()),
                        "cleared_kwh": float(other[clear_keys].sum()),
                        "forecast_changed": d_forecast,
                        "bid_changed": d_bid,
                        "clearing_changed": d_clear,
                        "first_stage": category,
                    }
                )
    return pd.DataFrame(records)


def component_comparisons(traces: dict) -> pd.DataFrame:
    records = []
    reference = traces["B0"].set_index(["component", "time_s"])
    for variant in VARIANTS[1:]:
        candidate = traces[variant].set_index(["component", "time_s"])
        for identity, base in reference.iterrows():
            other = candidate.loc[identity]
            allocations = ["allocation_HNHT_kwh", "allocation_HNLT_kwh", "allocated_buy_kwh", "allocated_sell_kwh"]
            different = changed(base[allocations].to_numpy(float), other[allocations].to_numpy(float))
            requests = ["requested_on", "requested_power_kw", "requested_loading"]
            commands = ["written_on", "written_setpoint", "written_loading"]
            request_changed = changed(base[requests].to_numpy(float), other[requests].to_numpy(float))
            written_changed = changed(base[commands].to_numpy(float), other[commands].to_numpy(float))
            stage = "unchanged_allocation"
            location = "none"
            if different:
                if not request_changed:
                    stage = "D" if identity[0] in {"VSIStorageSystem", "HVFAStorageSystem"} else "C"
                    location = "local_binary_storage" if stage == "D" else "local_quantity_bottleneck"
                elif not written_changed:
                    stage, location = "D", "fixed_temperature_adapter"
                else:
                    stage, location = "downstream", "not_collapsed_before_FMU"
            records.append(
                {
                    "variant": variant,
                    "component": identity[0],
                    "time_s": identity[1],
                    "period": base.period,
                    "first_stage": stage,
                    "collapse_location": location,
                    "allocation_changed": different,
                    "request_changed": request_changed,
                    "written_changed": written_changed,
                    "max_allocation_delta_kwh": max(
                        abs(other.allocation_HNHT_kwh - base.allocation_HNHT_kwh),
                        abs(other.allocation_HNLT_kwh - base.allocation_HNLT_kwh),
                    ),
                }
            )
    return pd.DataFrame(records)


def sensitivity(config: dict, ledgers: dict, episode: pd.DataFrame, trace: pd.DataFrame) -> pd.DataFrame:
    adapter = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS)
    records = []
    for agent in config["agents"]:
        name = agent["name"]
        if name not in COMPONENTS:
            continue
        rows = trace[(trace.component == name) & (trace.requested_on == 1)]
        row = rows.loc[(rows.allocated_sell_kwh + rows.allocated_buy_kwh).idxmax()]
        step = int(row.time_s) // 180
        observation = episode.iloc[step].to_dict()
        slot = ledgers[name][step // 5]
        base_action = requested_action(agent, config["environment_specific"], slot, observation)
        base_written = adapter.adapt(base_action, observation)
        for factor in (0.5, 0.75, 1.0, 1.25, 1.5):
            perturbed = deepcopy(slot)
            for key in perturbed:
                if key.startswith("cleared_energy") or key.startswith(("900_", "3600_")):
                    perturbed[key] *= factor
            action = requested_action(agent, config["environment_specific"], perturbed, observation)
            written = adapter.adapt(action, observation)
            records.append(
                {
                    "component": name,
                    "time_s": row.time_s,
                    "factor": factor,
                    "requested_on": action[agent["config"]["base_config"]["env_outputs"]["bSetStatusOn"]],
                    "requested_power_kw": action.get(agent["config"]["base_config"]["env_outputs"].get("fSetPoint")),
                    "request_changed": changed(list(action.values()), list(base_action.values())),
                    "written_changed": changed(written, base_written),
                    "physical_counterfactual": "not rerun; identical full FMU input vector at fixed state",
                }
            )
    return pd.DataFrame(records)


def representative_chains(forecast: pd.DataFrame, traces: dict, logs: dict, config: dict) -> pd.DataFrame:
    """Join by market and delivery slot, not by an unlogged bilateral counterparty."""
    selected = set()
    for variant in VARIANTS[1:]:
        rows = forecast[forecast.variant == variant]
        rankings = (
            rows.forecast_delta_kw.abs(),
            (rows.bid_kwh - rows.base_bid_kwh).abs(),
            (rows.cleared_kwh - rows.base_cleared_kwh).abs(),
        )
        for ranking in rankings:
            for index in ranking.nlargest(2).index:
                row = rows.loc[index]
                selected.add(
                    (row.network, row.consumer, int(row.time_s), int(row.product_duration_s), int(row.lead_time_s))
                )
    for _, row in forecast[forecast.first_stage == "A"].nlargest(1, "forecast_delta_kw").iterrows():
        selected.add((row.network, row.consumer, int(row.time_s), int(row.product_duration_s), int(row.lead_time_s)))
    members = {a["name"]: a["config"]["base_config"]["connections_markets"] for a in config["agents"]}
    records = []
    for network, consumer, issue, duration, lead in sorted(selected):
        delivery = issue + lead
        if delivery >= 86400:
            continue
        for variant in VARIANTS:
            market = logs[variant]
            bid = market[
                (market.market_id == network)
                & (market.time == issue)
                & (market.product_type == duration)
                & (market.lead_time == lead)
                & (market.record_type == "clearing")
            ].iloc[0]
            for _, row in traces[variant][traces[variant].time_s == delivery].iterrows():
                if network not in members[row.component]:
                    continue
                records.append(
                    row.to_dict()
                    | {
                        "forecast_consumer": consumer,
                        "market": network,
                        "forecast_issue_s": issue,
                        "product_duration_s": duration,
                        "lead_time_s": lead,
                        "forecast_market_demand_kw": bid[f"forecast_market_demand_kw_{consumer}"],
                        "submitted_bid_kwh": bid[f"buy_bid_{consumer}"] + bid[f"sell_bid_{consumer}"],
                        "consumer_cleared_product_kwh": bid[f"cleared_buy_{consumer}"]
                        + bid[f"cleared_sell_{consumer}"],
                        "association": "same market/delivery interval; bilateral buyer-seller pairing not saved",
                    }
                )
    return pd.DataFrame(records)


def allocation_sources(logs: dict) -> pd.DataFrame:
    records = []
    for variant, bidding in logs.items():
        for row in bidding[bidding.record_type == "clearing"].itertuples():
            for component in COMPONENTS:
                for side in ("buy", "sell"):
                    quantity = float(getattr(row, f"cleared_{side}_{component}"))
                    if quantity <= 0:
                        continue
                    first = int(row.time + row.lead_time)
                    for delivery in range(first, first + int(row.product_type), 900):
                        if delivery < 86400:
                            records.append(
                                {
                                    "variant": variant,
                                    "market": row.market_id,
                                    "component": component,
                                    "side": side,
                                    "issue_s": row.time,
                                    "duration_s": row.product_type,
                                    "lead_s": row.lead_time,
                                    "delivery_s": delivery,
                                    "allocated_slot_kwh": quantity / (row.product_type / 900),
                                }
                            )
    return pd.DataFrame(records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=NETWORK_ROOT / "results/EXP-2026-10-09-coupled-forecast-v3")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.results = args.results.resolve()
    args.output = args.output.resolve()
    if not args.results.is_relative_to(NETWORK_ROOT / "results"):
        raise ValueError("Audit inputs must remain inside the coupled simulation results directory")
    if not args.output.is_relative_to(NETWORK_ROOT / "results"):
        raise ValueError("Audit output must remain inside the coupled simulation results directory")
    if args.output.exists():
        raise FileExistsError("Audit output already exists; choose a new directory")
    manifest = json.loads((args.results / "manifest.json").read_text())
    for relative, expected in manifest["source_hashes"].items():
        if digest(REPO_ROOT / relative) != expected:
            raise ValueError(f"Pilot input has changed: {relative}")
    start = pd.Timestamp(manifest["evaluation_start_utc"])
    config = json.loads((NETWORK_ROOT / "controller/eta_heating_networks_mbc_agents.json").read_text())
    logs, episodes, ledgers, traces = {}, {}, {}, {}
    for variant in VARIANTS:
        run = args.results / "per_run" / variant
        logs[variant] = pd.read_csv(run / "baseline_bidding_log.csv")
        episodes[variant] = pd.read_csv(run / "baseline_000-01_episode.csv", sep=";", decimal=",")
        if len(episodes[variant]) != 481:
            raise ValueError("A complete 480-transition episode is required")
        ledgers[variant] = reconstruct_allocations(logs[variant], config)
        traces[variant] = action_trace(episodes[variant], config, ledgers[variant], variant, start)
        if not episodes[variant].equals(episodes["B0"]):
            raise ValueError("Pilot physical episodes are no longer exactly identical")
    forecast = forecast_comparisons(logs, start)
    components = component_comparisons(traces)
    perturbations = sensitivity(config, ledgers["B0"], episodes["B0"], traces["B0"])
    summary = {
        "tolerance": TOLERANCE,
        "forecast_cohort": "504 agent-product-issue pairs per B0 comparison; A/B counted only for changed forecasts",
        "component_cohort": (
            "480 control steps x 8 components per comparison; also separately 96 period-start decisions"
        ),
        "replay": (
            "Original TraderAgent._process_clearing and set_actions; matches all settlements and 23040 written values"
        ),
        "forecast_counts": {v: dict(Counter(forecast[forecast.variant == v].first_stage)) for v in VARIANTS[1:]},
        "component_step_counts": {
            v: dict(Counter(components[components.variant == v].first_stage)) for v in VARIANTS[1:]
        },
        "component_period_counts": {
            v: dict(Counter(components[(components.variant == v) & (components.time_s % 900 == 0)].first_stage))
            for v in VARIANTS[1:]
        },
        "seven_component_period_counts": {
            v: dict(
                Counter(
                    components[
                        (components.variant == v)
                        & (components.time_s % 900 == 0)
                        & (components.component != "OuterCapillaryTubeMatsSystem")
                    ].first_stage
                )
            )
            for v in VARIANTS[1:]
        },
        "component_breakdown": (
            components.groupby(["variant", "component", "first_stage", "collapse_location"])
            .size()
            .reset_index(name="count")
            .to_dict("records")
        ),
        "counterfactual_written_changes": int(perturbations.written_changed.sum()),
        "saved_artifact_limits": (
            "No bilateral trade matching and no raw agent requests saved; requests replayed. "
            "Apart from VSI ON / HVFA loading aliases, non-HP selectors not saved. "
            "E/F cannot be runtime-tested with differing actions because there are none."
        ),
    }
    args.output.mkdir(parents=True)
    outputs = {
        "forecast_comparisons": forecast,
        "component_comparisons": components,
        "sensitivity": perturbations,
        "representative_chains": representative_chains(forecast, traces, logs, config),
        "allocation_sources": allocation_sources(logs),
    }
    outputs.update({f"action_trace_{v}": df for v, df in traces.items()})
    for name, df in outputs.items():
        df.to_csv(args.output / f"{name}.csv", index=False)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    with ZipFile(NETWORK_ROOT / "environment/eta_heating_networks.fmu") as archive:
        xml = ET.fromstring(archive.read("modelDescription.xml"))
    signals = {v.attrib["name"]: v.attrib for v in xml.find("ModelVariables")}
    state = pd.read_csv(NETWORK_ROOT / "experiments/mbc/state_variables.csv", sep=";").fillna("")
    signal_rows = []
    for name, (prefix, _, _) in COMPONENTS.items():
        matching = state[state.name.str.startswith(prefix) & state.is_agent_action.astype(str).str.lower().eq("true")]
        for row in matching.itertuples():
            variable = signals[row.ext_id]
            signal_rows.append(
                {
                    "component": name,
                    "python_action": row.name,
                    "fmu_action": row.ext_id,
                    "value_reference": variable["valueReference"],
                }
            )
    pd.DataFrame(signal_rows).to_csv(args.output / "fmu_action_contract.csv", index=False)
    sources = [
        NETWORK_ROOT / "controller/mbc_controller.py",
        NETWORK_ROOT / "heating_network_utils/action_maps.py",
        NETWORK_ROOT / "heating_network_utils/mbc_interface.py",
        NETWORK_ROOT / "environment/eta_heating_networks_sim.py",
        REPO_ROOT / "eta_factory_thermal_system_operation/eta_hnht_only/controller/mbc_controller.py",
    ]
    sources += list((REPO_ROOT / "eta_factory_thermal_system_operation/utils/mbc_utils/components").glob("*.py"))
    sources += list((REPO_ROOT / "eta_factory_thermal_system_operation/utils/mbc_utils/models").glob("*.py"))
    systems = REPO_ROOT / "eta_factory_thermal_system_operation/simulation_models/ETAFactoryThemalSupplySystems/Systems"
    sources += list(systems.glob("*/*.mo"))
    sources += [Path(__file__)]
    inputs = list((args.results / "per_run").glob("*/baseline_bidding_log.csv"))
    inputs += list((args.results / "per_run").glob("*/baseline_000-01_episode.csv"))
    (args.output / "provenance.json").write_text(
        json.dumps({str(p.relative_to(REPO_ROOT)): digest(p) for p in sources + inputs}, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))  # noqa: T201


if __name__ == "__main__":
    main()
