"""Audit saved market-to-action evidence; never run a controller, forecast or native FMU."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_analysis import (
    ROOT,
    require,
    sha256,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import load_replay_dataset
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_safety_analysis import (
    authorization_review,
    sampled_episodes,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_unit_safety_audit import (
    git_read,
    protected_hashes,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_unit_trace import (
    compiled_metadata,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week_analysis import (
    DEFAULT_RUN,
    audit_provenance,
    audit_settlements,
    load_week,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    MBCActionMap,
    MBCComponentActionAdapter,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_exchanger import HeatExchangerAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_pump import HeatPumpAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.storage import StorageAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.trader import TraderAgent

PERMISSIONS = {
    "HNHT": "Strategy_localState_bAlgorithmPermission_HNHT",
    "HNLT": "Strategy_localState_bAlgorithmPermission_HNLT",
    "HP": "diagnostic_HP_internal_bAlgorithmPermission",
}
STATUS = {
    "CHP1System": "HNHT_CHP1System_CHP_bStatusOn",
    "CHP2System": "HNHT_CHP2System_CHP_bStatusOn",
    "CondensingBoilerSystem": "HNHT_CondensingBoilerSystem_controlState_bStatusOn",
    "VSIStorageSystem": "HNHT_VSIStorageSystem_controlState_bStatusOn",
    "HVFAStorageSystem": "HNLT_HVFASystem_controlState_bStatusOn",
    "OuterCapillaryTubeMatsSystem": "HNLT_OuterCapillaryTubeMats_controlState_bStatusOn",
    "HeatExchanger1System": "HNHT_HNLT_HeatExchanger1System_controlState_bStatusOn",
    "HeatPump1System": "HNHT_HNLT_HeatPump1System_controlState_bStatusOn",
}
SELECTED = {
    "CondensingBoilerSystem": "diagnostic_CB_selected_on",
    "HeatPump1System": "diagnostic_HP_internal_top_selectControlMode_bSetStatusOn",
}
HP1_ON = "HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm"
HP1_SETPOINT = "HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm"
HISTORICAL_HP1_PROFILE = "s1-977f0fa-hp1-recorded-numeric-338.15-v1"


def historical_hp1_setpoint(run) -> float:
    """Identify the audited erroneous numeric command, not a corrected physical unit."""
    require(
        run.report.get("git", {}).get("commit") == "977f0fab2048caf02cde73ffc013ff240ebe0450"
        and run.report["git"].get("status_porcelain") == ""
        and run.report.get("fmu_sha256") == "916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84"
        and run.report.get("data_sha256") == "59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4",
        "Unsupported historical HP1 provenance; do not infer a legacy setpoint from a mismatch",
    )
    require(
        sha256(run.directory / "actions.csv") == "8b4b29b31c676916ae4ceb8828c299041a6f433605d36ce84860642822f609d1",
        "Historical HP1 action artifact hash differs",
    )
    # The clean execution commit's action_maps.py defines HP1_SETPOINT_K = 338.15.
    return 338.15


def allocation_schedule(run) -> dict:
    """Expand saved incremental trades into delivery slots, without new market decisions."""
    slots = len(run.actions) // 5
    schedules = {}
    market = run.traces["market"]
    clearing = market.loc[market.record_type.eq("clearing")]
    for agent in run.config["agents"]:
        name = agent["name"]
        for network in agent["config"]["base_config"]["connections_markets"]:
            for product in run.config["environment_specific"]["products"][0]:
                trades = clearing.loc[clearing.market_id.eq(network) & clearing.product_type.eq(product)]
                for side in ("buy", "sell"):
                    values = np.zeros(slots)
                    for trade in trades.itertuples():
                        start_s = int(trade.time + trade.lead_time)
                        require(start_s % 900 == 0 and product % 900 == 0, "Nonaligned allocation")
                        start, count = start_s // 900, product // 900
                        require(start >= 0 and start + count <= slots, "Allocation outside saved horizon")
                        quantity = getattr(trade, f"cleared_{side}_{name}")
                        require(np.isfinite(quantity) and quantity >= 0, "Invalid saved allocation")
                        values[start : start + count] += quantity / count
                    schedules[name, network, product, side] = np.repeat(values, 5)
    return schedules


def reconstruct_actions(run, schedules, *, historical_hp1: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Use current mappings by default; opt in to the verified historical numeric profile."""
    legacy_setpoint = historical_hp1_setpoint(run) if historical_hp1 else None
    config = run.config["environment_specific"]
    require(config["is_power_controlled"] is True, "Audit requires power-controlled agent semantics")
    agents = []
    classes = {
        "converter": TraderAgent,
        "storage": StorageAgent,
        "heat_pump": HeatPumpAgent,
        "heat_exchanger": HeatExchangerAgent,
    }
    for definition in run.config["agents"]:
        if definition["name"] not in STATUS:
            continue
        agent = object.__new__(classes[definition["type"]])
        agent.agent_config = definition["config"]
        agent.experiment_config = config
        agent.products = config["products"][0]
        agent.trading_time = 900
        if definition["type"] == "storage":
            require(
                not agent.agent_config["model_config"]["model_parameters"]["orientation_storage_mode"],
                "Storage audit would require measured within-period energy",
            )
        agents.append((definition, agent))
    adapter = MBCComponentActionAdapter(run.actions.columns, boiler_dispatch_mode="quantity_temperature")
    mapping = MBCActionMap(list(run.actions.columns))
    hp_on_index = list(run.actions.columns).index(HP1_ON)
    hp_setpoint_index = list(run.actions.columns).index(HP1_SETPOINT)
    raw_rows, mapped_rows = [], []
    for index, (time_s, observation) in enumerate(run.episode.iloc[:-1].iterrows()):
        raw = {}
        for definition, agent in agents:
            name, markets = definition["name"], definition["config"]["base_config"]["connections_markets"]
            slot = {
                f"cleared_energy_{suffix}": sum(
                    schedules[name, net, p, side][index] for net in markets for p in agent.products
                )
                for suffix, side in (("pos", "sell"), ("neg", "buy"))
            }
            for network in markets:
                for product in agent.products:
                    slot[f"{product}_{network}"] = sum(
                        schedules[name, network, product, side][index] for side in ("buy", "sell")
                    )
            agent.trading_table = [slot]
            agent.observations = [observation.to_dict()]
            raw.update(agent.set_actions())
        mapped = adapter.adapt(raw, observation.to_dict())
        if legacy_setpoint is not None:
            mapped[hp_setpoint_index] = legacy_setpoint if mapped[hp_on_index] >= 0.5 else 0.0
        mapped = mapping.map_action(mapped)
        raw_rows.append({"time_s": time_s, **raw})
        mapped_rows.append(mapped)
    return pd.DataFrame(raw_rows).set_index("time_s"), pd.DataFrame(
        mapped_rows, index=run.actions.index, columns=run.actions.columns
    )


def selector_wiring(variables: dict, prefix: str) -> dict:
    """Report compiled alias wiring, not a fabricated runtime mode observation."""
    base = f"{prefix}.selectControlMode"
    pairs = {
        "algorithm_to_u1": ("switch_block.u1", "control.bSetStatusOnAlgorithm"),
        "automatic_to_u3": ("switch_block.u3", "bSetStatusOnAutomatic"),
        "activation_to_and": ("and_block.u1", "control.bAlgorithmModeActivated"),
        "permission_to_and": ("and_block.u2", "bAlgorithmPermission"),
        "and_to_switch": ("and_block.y", "switch_block.u2"),
        "switch_to_selected": ("switch_block.y", "bSetStatusOn"),
    }
    return {
        key: (variables[f"{base}.{a}"]["valueReference"] == variables[f"{base}.{b}"]["valueReference"])
        if f"{base}.{a}" in variables and f"{base}.{b}" in variables
        else None
        for key, (a, b) in pairs.items()
    }


def component_review(run, raw: pd.DataFrame, variables: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    response = run.episode.iloc[1:]
    decisions = run.episode.iloc[:-1]
    rows, observations = [], []
    config = pd.read_csv(ROOT / "experiments/mbc/state_variables.csv", sep=";").set_index("name")

    def aliases(fmi_name):
        target = variables.get(fmi_name)
        return [
            name
            for name, row in config.iterrows()
            if name in run.episode
            and row.ext_id in variables
            and target
            and variables[row.ext_id]["type"] == target["type"]
            and variables[row.ext_id]["valueReference"] == target["valueReference"]
        ]

    for definition in run.config["agents"]:
        name = definition["name"]
        if name not in STATUS:
            continue
        outputs = definition["config"]["base_config"]["env_outputs"]
        command_name = outputs["bSetStatusOn"]
        stem = command_name.removesuffix("_bSetStatusOnAlgorithm")
        activation = f"{stem}_bAlgorithmModeActivated"
        fmi_action = config.loc[command_name, "ext_id"]
        prefix = fmi_action.removesuffix(".control.bSetStatusOnAlgorithm")
        markets = definition["config"]["base_config"]["connections_markets"]
        derived = np.logical_and.reduce([response[PERMISSIONS[m]].ge(0.5).to_numpy() for m in markets])
        decision_permission = np.logical_and.reduce([decisions[PERMISSIONS[m]].ge(0.5).to_numpy() for m in markets])
        command = run.actions[command_name].ge(0.5).to_numpy()
        status = response[STATUS[name]].ge(0.5).to_numpy()
        permission_aliases = aliases(f"{prefix}.bAlgorithmPermission")
        if permission_aliases:
            require(np.array_equal(response[permission_aliases[0]].ge(0.5), derived), "Permission wiring differs")
        selected_aliases = aliases(f"{prefix}.selectControlMode.bSetStatusOn")
        selected_name = SELECTED.get(name, selected_aliases[0] if selected_aliases else None)
        selected = response[selected_name].ge(0.5).to_numpy() if selected_name else None
        for allowed in (True, False):
            mask = derived == allowed
            selected_diff = int(((selected != command) & mask).sum()) if selected is not None else None
            rows.append(
                {
                    "agent": name,
                    "markets": "+".join(markets),
                    "response_permission": allowed,
                    "permission_evidence": "compiled alias of saved observation"
                    if permission_aliases
                    else "derived network conjunction; no independent component permission recorded",
                    "permission_saved_aliases": " | ".join(permission_aliases),
                    "selected_saved_signal": selected_name,
                    "samples": int(mask.sum()),
                    "sample_hours": float(mask.sum() * 0.05),
                    "command_on_samples": int((command & mask).sum()),
                    "status_on_samples": int((status & mask).sum()),
                    "status_command_mismatches": int(((status != command) & mask).sum()),
                    "selected_command_mismatches": selected_diff,
                    "activation_all_one": bool(response[activation].eq(1).all()),
                    "fallback": "observed alternative selection"
                    if selected_diff
                    else "not proven: selected command unavailable"
                    if selected is None
                    else "not distinguished by ON values",
                    **selector_wiring(variables, prefix),
                }
            )
        for index, t in enumerate(run.actions.index):
            observations.append(
                {
                    "agent": name,
                    "decision_time_s": t,
                    "response_time_s": t + 180,
                    "decision_permission_derived": bool(decision_permission[index]),
                    "response_permission_derived": bool(derived[index]),
                    "command_on": int(command[index]),
                    "status_on": int(status[index]),
                    "selected_on": int(selected[index]) if selected is not None else None,
                    "reconstructed_agent_on": raw.iloc[index][command_name],
                }
            )
    return pd.DataFrame(rows), pd.DataFrame(observations)


def permission_tables(run) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, events = [], []
    for name, column in PERMISSIONS.items():
        values = run.episode[column].iloc[:-1]
        episodes = sampled_episodes(values.lt(0.5))
        for event in episodes.to_dict("records"):
            events.append({"signal": column, **event})
        rows.append(
            {
                "signal": column,
                "scope": name,
                "decision_samples": len(values),
                "denied_samples": int(values.lt(0.5).sum()),
                "denied_sample_hours": float(values.lt(0.5).sum() * 0.05),
                "active_sample_hours": float(values.ge(0.5).sum() * 0.05),
                "denied_episodes": len(episodes),
                "switches_including_terminal": int(run.episode[column].diff().dropna().ne(0).sum()),
            }
        )
    return pd.DataFrame(rows), pd.DataFrame(events)


def market_permission_table(run) -> pd.DataFrame:
    rows = []
    for network in ("HNHT", "HNLT"):
        for allowed in (True, False):
            times = run.episode.index[run.episode[PERMISSIONS[network]].ge(0.5).eq(allowed)]
            market = run.traces["market"]
            local = market.loc[market.market_id.eq(network) & market.time.isin(times)]
            clearing = local.loc[local.record_type.eq("clearing")]
            for agent in run.config["agents"]:
                name = agent["name"]
                if network not in agent["config"]["base_config"]["connections_markets"]:
                    continue
                rows.append(
                    {
                        "market": network,
                        "decision_permission": allowed,
                        "agent": name,
                        "clearing_rows": len(clearing),
                        "settlement_rows": int(local.settlement_status.eq("completed").sum()),
                        **{
                            f"{field}_{side}_kwh": float(clearing[f"{field}_{side}_{name}"].sum())
                            for field, sides in (("cleared", ("buy", "sell")),)
                            for side in sides
                        },
                        "buy_bid_kwh": float(clearing[f"buy_bid_{name}"].sum()),
                        "sell_bid_kwh": float(clearing[f"sell_bid_{name}"].sum()),
                    }
                )
    return pd.DataFrame(rows)


def analyze(directory: Path) -> Path:
    before = protected_hashes()
    run = load_week(directory)
    variables, fmu = compiled_metadata()
    dataset = load_replay_dataset(run.report["scenario"], run.report["variant"])
    provenance = audit_provenance(run)
    settlements, _ = audit_settlements(run)
    _, event_tables = authorization_review(run, dataset)
    schedules = allocation_schedule(run)
    raw, reconstructed = reconstruct_actions(run, schedules, historical_hp1=True)
    _, current_mapping = reconstruct_actions(run, schedules)
    error = float(np.max(abs(reconstructed.to_numpy() - run.actions.to_numpy())))
    retained_error = float(np.max(abs(run.episode[run.actions.columns].iloc[1:].to_numpy() - run.actions.to_numpy())))
    components, alignment = component_review(run, raw, variables)
    permissions, episodes = permission_tables(run)
    config = pd.read_csv(ROOT / "experiments/mbc/state_variables.csv", sep=";")
    by_ext = dict(zip(config.ext_id.dropna(), config.loc[config.ext_id.notna(), "name"], strict=True))
    inventory = pd.DataFrame(
        [
            {
                "fmi_variable": name,
                "value_reference": value["valueReference"],
                "python_name": by_ext.get(name),
                "saved": by_ext.get(name) in run.episode,
                "role": "permission" if "bAlgorithmPermission" in name else "access_mode",
            }
            for name, value in variables.items()
            if "bAlgorithmPermission" in name or name.endswith(("nAccessMode", "sAccessMode"))
        ]
    )
    output = (
        ROOT
        / "results/permission_fallback_audit"
        / (f"audit_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')}_{uuid4().hex[:8]}")
    )
    output.mkdir(parents=True, exist_ok=False)
    tables = {
        "component_response": components,
        "action_alignment": alignment,
        "reconstructed_agent_actions": raw.reset_index(),
        "reconstructed_mapped_actions": reconstructed.reset_index(),
        "current_mapping_on_historical_observations": current_mapping.reset_index(),
        "current_vs_recorded_differences": action_differences(run.actions, current_mapping),
        "permissions": permissions,
        "permission_episodes": episodes,
        "fmu_signal_inventory": inventory,
        "authorization_episodes": event_tables["authorization_episodes"],
        "market_during_denied": event_tables["authorization_market"],
        "market_permission": market_permission_table(run),
        "hp_selection_context": run.episode[
            [c for c in run.episode if c.startswith("diagnostic_HP_") or c.startswith("HNHT_HNLT_HeatPump1System_")]
        ].reset_index(),
    }
    for name, table in tables.items():
        table.to_csv(output / f"{name}.csv", index=False)
    summary = {
        "head": git_read("rev-parse", "HEAD"),
        "branch": git_read("branch", "--show-current"),
        "run": str(directory),
        "fmu": fmu,
        "provenance": provenance,
        "settlements": settlements,
        "maximum_reconstructed_action_error": error,
        "reconstruction_profile": HISTORICAL_HP1_PROFILE,
        "historical_hp1_numeric_on_setpoint": 338.15,
        "current_hp1_on_setpoint_c": MBCComponentActionAdapter.HP1_SETPOINT_C,
        "current_mapping_note": "Offline mapping on old observations/allocations, not a corrected physical replay",
        "maximum_retained_action_error": retained_error,
        "raw_native_setter_and_parameter_readbacks": (
            "NOT RECORDED; retained action fields are not independent FMU readbacks"
        ),
        "unit_update": "User reports independent FMPy runtime verification; model owner correcting FMU. "
        "No probe repeated here.",
        "thermal_results": "DIAGNOSTIC ONLY",
        "native_execution": False,
    }
    after = protected_hashes()
    require(before == after, "Protected originals changed")
    summary["protected_files_unchanged"] = len(before)
    for name, value in (("summary", summary), ("integrity_before", before), ("integrity_after", after)):
        (output / f"{name}.json").write_text(json.dumps(value, indent=2), encoding="utf-8")
    return output


def action_differences(recorded: pd.DataFrame, reconstructed: pd.DataFrame) -> pd.DataFrame:
    """Keep each material mismatch auditable without changing comparison tolerances."""
    require(
        recorded.columns.equals(reconstructed.columns) and recorded.index.equals(reconstructed.index),
        "Action ordering or timestamps differ",
    )
    rows, columns = np.where(abs(recorded.to_numpy() - reconstructed.to_numpy()) > 1e-10)
    return pd.DataFrame(
        {
            "controller_step_zero_based": rows,
            "decision_time_s": recorded.index.to_numpy()[rows],
            "response_time_s": recorded.index.to_numpy()[rows] + 180,
            "action_channel": recorded.columns.to_numpy()[columns],
            "recorded_numeric_value": recorded.to_numpy()[rows, columns],
            "current_mapping_numeric_value": reconstructed.to_numpy()[rows, columns],
            "recorded_minus_current": recorded.to_numpy()[rows, columns] - reconstructed.to_numpy()[rows, columns],
        }
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    args = parser.parse_args(argv)
    print(f"Saved-run permission/action audit: {analyze(args.run_dir)}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
