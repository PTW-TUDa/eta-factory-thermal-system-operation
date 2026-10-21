"""Audit an existing physical S1 week without executing controllers, training or FMUs."""

from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_analysis import (
    INPUT_SIGNALS,
    ROOT,
    TRACE_FILES,
    SavedRun,
    constraint_review,
    provenance_and_causality,
    require,
    sha256,
    temperatures,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import load_replay_dataset
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    load_startup_context,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract import (
    HORIZON_S,
    METRIC_PATH,
    POLICY_PATH,
    PRICE_COLUMNS,
    PRODUCTS,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.evaluation import EpisodeEvaluator
from eta_factory_thermal_system_operation.eta_heating_networks.paths import MBC_AGENTS_CONFIG_PATH

RUN_NAME = "S1_ORIGINAL_PERSISTENCE_20261021T080805_324027Z_8a2b4dd2"
DEFAULT_RUN = ROOT / "results/replay_week" / RUN_NAME
STEP_S = 180
JOINS = tuple(range(86400, HORIZON_S, 86400))


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_week(directory: Path) -> SavedRun:
    directory = directory.resolve()
    report = read_json(directory / "weekly_run.json")
    require(
        report["status"] == "COMPLETE"
        and report["simulation_executed"] is True
        and report["fmu_instantiated"] is True
        and report["physical_execution_approved"] is True
        and (report["scenario"], report["variant"], report["provider"]) == ("S1", "ORIGINAL", "persistence"),
        "Not a completed approved physical S1 ORIGINAL Persistence week",
    )
    require(
        report["requested_duration_s"] == report["simulated_duration_s"] == HORIZON_S
        and report["completed_controller_steps"] == report["step_budget"] == 3360
        and report["sampling_time_s"] == STEP_S
        and report["expected_states"] == 3361
        and report["environment_reset_calls"] == report["simulator_initialization_calls"] == 1,
        "Invalid duration, transitions or initialization/reset count",
    )
    traces = {key: pd.read_csv(directory / file) for key, file in TRACE_FILES.items()}
    life = traces["lifecycle"]
    require(
        life.time_s.tolist() == list(range(0, HORIZON_S + 1, STEP_S))
        and life.n_steps.tolist() == list(range(3361))
        and life.simulator_identity.eq(life.simulator_identity.iloc[0]).all(),
        "Discontinuous physical lifecycle",
    )
    episode = pd.read_csv(
        directory / "week_000-01_episode.csv", sep=";", decimal=",", index_col=0, float_precision="round_trip"
    )
    require(episode.index.tolist() == list(range(3361)), "Missing, duplicate or reordered episode states")
    require(np.isfinite(episode.to_numpy(dtype=float)).all(), "Nonfinite episode states")
    episode.index = pd.Index(life.time_s, name="time_s")
    actions = pd.read_csv(directory / "actions.csv", index_col="time_s", float_precision="round_trip")
    expected = pd.DataFrame([row["values"] for row in report["actions"]], columns=report["action_names"])
    require(actions.index.tolist() == list(range(0, HORIZON_S, STEP_S)), "Missing or extra control decisions")
    require(np.array_equal(actions.to_numpy(), expected.to_numpy()), "CSV and native action records differ")
    require(traces["inputs"].time_s.tolist() == actions.index.tolist(), "Applied input timeline differs")
    forecasts = pd.read_csv(directory / "forecasts.csv", float_precision="round_trip")
    native_forecasts = pd.DataFrame(report["forecasts"]).fillna("")
    pd.testing.assert_frame_equal(forecasts.fillna(""), native_forecasts, check_dtype=False)
    for name, value in report["initial_observed_states"].items():
        if name != "absolute_temperature_error":
            require(np.isclose(episode[name].iloc[0], value, atol=1e-12, rtol=0), f"Initial state differs: {name}")
    config = read_json(directory / "effective_agents_config.json")
    return SavedRun(directory, report, episode, traces, actions, forecasts, config)


def audit_provenance(run: SavedRun) -> dict:
    result = provenance_and_causality(run)
    require(sha256(MBC_AGENTS_CONFIG_PATH) == run.report["controller_config_sha256"], "Base agent config changed")
    dataset = load_replay_dataset("S1", "ORIGINAL")
    context = load_startup_context(dataset)
    pd.testing.assert_frame_equal(
        pd.read_csv(run.directory / "source_day_mapping.csv", dtype=str), dataset.source_mapping.astype(str)
    )
    pd.testing.assert_frame_equal(
        pd.read_csv(run.directory / "startup_context_mapping.csv", dtype=str), context.mapping.astype(str)
    )
    for name, digest in run.report["executor_sources"].items():
        require(sha256(Path(__file__).with_name(name)) == digest, f"Executor source changed: {name}")
    require(sha256(POLICY_PATH) == run.report["policy_sha256"], "Market policy changed")
    require(sha256(METRIC_PATH) == run.report["metric_inventory_sha256"], "Metric inventory changed")
    preflight = read_json(run.directory / "preflight.json")
    for key in ("scenario", "variant", "data_sha256", "fmu_sha256", "requested_duration_s"):
        require(preflight[key] == run.report[key], f"Preflight identity differs: {key}")
    activation = [c for c in run.episode if c.endswith("control_bAlgorithmModeActivated")]
    require(len(activation) == 8 and run.episode[activation].eq(1).all().all(), "Algorithm activation missing")
    require(run.episode.terminate_step.eq(0).all(), "Recorded physical termination")
    result.update(
        git=run.report["git"],
        executor_sources=run.report["executor_sources"],
        activation_signals=activation,
        states=len(run.episode),
        transitions=len(run.actions),
        simulator_instances=int(run.traces["lifecycle"].simulator_identity.nunique()),
        warnings=run.report["python_warnings"],
        output_errors=run.report["output_errors"],
        internal_wall_s=run.report["wall_clock_s"],
        raw_initial_metric_exclusion="absolute_temperature_error is backfilled, not independent initial evidence",
    )
    return result


def audit_products_and_prices(run: SavedRun) -> dict:
    offers = pd.read_csv(run.directory / "product_eligibility.csv")
    expected = {
        (issue, duration, lead): issue + lead + duration <= HORIZON_S
        for duration, lead in PRODUCTS
        for issue in range(0, HORIZON_S, duration)
    }
    require(len(offers) == len(expected), "Missing/duplicate product eligibility evidence")
    observed = {}
    for row in offers.itertuples():
        key = (row.issue_s, row.duration_s, row.lead_s)
        require(key not in observed, "Duplicate offer identity")
        observed[key] = row.eligible
        require(
            row.delivery_start_s == row.issue_s + row.lead_s
            and row.delivery_end_s == row.delivery_start_s + row.duration_s
            and not row.accepted_commitments_cancelled,
            "Changed delivery coordinates or cancelled accepted commitments",
        )
    require(observed == expected, "Incorrect terminal product eligibility")
    eligible = {key for key, allowed in expected.items() if allowed}
    forecast_keys = []
    for row in run.forecasts.itertuples():
        key = (
            row.forecast_issued_at_s,
            row.forecast_target_end_s - row.forecast_target_start_s,
            row.forecast_target_start_s - row.forecast_issued_at_s,
        )
        forecast_keys.append((row.agent, *key))
    require(
        len(forecast_keys) == len(set(forecast_keys)) == len(INPUT_SIGNALS) * len(eligible)
        and set(forecast_keys) == {(agent, *key) for agent in INPUT_SIGNALS for key in eligible},
        "Forecast product/horizon coverage differs from eligible offers",
    )
    clearing = run.traces["market"].loc[lambda frame: frame.record_type.eq("clearing")]
    for network in ("HNHT", "HNLT"):
        rows = clearing.loc[clearing.market_id.eq(network)]
        keys = list(zip(rows.time, rows.product_type, rows.lead_time, strict=True))
        require(len(keys) == len(set(keys)) and set(keys) == eligible, "Clearing product identity mismatch")
    for agent in run.config["agents"]:
        name = agent["name"]
        for network in agent["config"]["base_config"]["connections_markets"]:
            rows = clearing.loc[clearing.market_id.eq(network)]
            for side in ("buy", "sell"):
                bid, allocation = rows[f"{side}_bid_{name}"], rows[f"cleared_{side}_{name}"]
                require(
                    np.isfinite(bid).all()
                    and np.isfinite(allocation).all()
                    and bid.ge(-1e-10).all()
                    and allocation.ge(-1e-10).all()
                    and (allocation <= bid + 1e-8).all(),
                    f"Invalid bid/allocation for {network}/{name}",
                )
    contract = read_json(run.directory / "market_terminal_contract.json")
    require(
        contract["assumption_acknowledged"] is True
        and contract["policy"]["price_information_policy"] == "assumed_exogenous_known_ahead_tariff_v1"
        and contract["policy_sha256"] == run.report["policy_sha256"]
        and contract["policy"]["historical_publication_availability"] == "NOT_VERIFIED",
        "Missing acknowledged known-ahead tariff assumption",
    )
    reads = pd.read_csv(run.directory / "price_access.csv")
    require(
        set(reads.signal) == set(PRICE_COLUMNS)
        and reads.unit.eq("EUR/kWh").all()
        and reads.availability.eq("ASSUMED_EXOGENOUS_NOT_HISTORICALLY_VERIFIED").all()
        and reads.publication_time.isna().all(),
        "Unexpected price channel or publication assertion",
    )
    for row in reads.itertuples():
        require(
            (row.issue_s, row.end_s - row.start_s, row.start_s - row.issue_s) in eligible
            and row.samples == (row.end_s - row.start_s) / 60,
            "Price access has no complete eligible delivery window",
        )
    return {
        "status": "PASS",
        "eligible_product_identities": len(eligible),
        "rejected_offers": len(expected) - len(eligible),
        "forecast_records": len(forecast_keys),
        "price_reads": len(reads),
        "tariff_policy": contract["policy"]["price_information_policy"],
        "historical_tariff_availability": "UNDETERMINED; explicitly assumed, not established by load causality",
    }


def physical_interval_energy(run: SavedRun, agent: dict) -> tuple[np.ndarray, np.ndarray]:
    """Reconstruct existing 900-s ledger semantics from saved endpoint observations."""
    base = agent["config"]["base_config"]
    inputs = base["env_inputs"]
    parameters = agent["config"]["model_config"]["model_parameters"]
    episode = run.episode
    if agent["type"] in {"storage", "system_operator"}:
        mean = (episode[inputs["fUpperTemperature"]] + episode[inputs["fLowerTemperature"]]) / 2
        net = -np.diff(mean.iloc[::5]) * parameters["heat_capacity"] / 3600
        return np.maximum(net, 0), np.maximum(-net, 0)

    def integrate(signal: str, *, magnitude: bool = False) -> np.ndarray:
        power = episode[signal].iloc[1:].to_numpy()
        return (abs(power) if magnitude else power).reshape(672, 5).sum(axis=1) * STEP_S / 3600

    if agent["type"] in {"heat_pump", "heat_exchanger"}:
        hot = integrate(inputs["fHeatFlowRate"], magnitude=True)
        cold = hot.copy()
        if agent["type"] == "heat_pump":
            cold = np.maximum(hot - integrate(inputs["fElectricPower"], magnitude=True), 0)
        return hot, cold
    signal = inputs["fHeatEnergy"]
    measurement = base["physical_measurements"][signal]
    require(measurement["kind"] == "power" and measurement["unit"] == "kW", "Unsupported measurement kind")
    net = integrate(signal) * (1 if measurement["positive_direction"] == "injection" else -1)
    return np.maximum(net, 0), np.maximum(-net, 0)


def audit_settlements(run: SavedRun) -> tuple[dict, pd.DataFrame]:
    market = run.traces["market"]
    receipt = read_json(run.directory / "terminal_market_audit.json")
    digest = hashlib.sha256(
        json.dumps(list(run.episode.columns)).encode("utf-8") + run.episode.to_numpy(dtype="<f8").tobytes()
    ).hexdigest()
    require(receipt["numeric_state_log_sha256"] == digest, "Terminal physical state digest differs")
    require(
        receipt["status"] == "SETTLED"
        and not receipt["outstanding_post_terminal_commitments"]
        and not receipt["accepted_commitments_cancelled"]
        and not receipt["extra_terminal_bid_or_action"]
        and not receipt["extra_physical_step"],
        "Incomplete or nonexclusive terminal settlement",
    )
    require(
        (market.total_cleared_buy_qty - market.total_cleared_sell_qty).abs().max() < 1e-8,
        "Unbalanced BUY/SELL clearing",
    )
    rows, errors, networks = [], [], {}
    for network in ("HNHT", "HNLT"):
        cleared = market.loc[market.market_id.eq(network) & market.record_type.eq("clearing")]
        settled = market.loc[market.market_id.eq(network) & market.settlement_status.eq("completed")]
        require(
            settled.settlement_end_s.tolist() == list(range(900, HORIZON_S + 1, 900))
            and settled.settlement_start_s.tolist() == list(range(0, HORIZON_S, 900)),
            "Missing, duplicate or unordered settlement intervals",
        )
        terminal = market.loc[market.market_id.eq(network) & market.record_type.eq("terminal_settlement")]
        require(len(terminal) == 1 and terminal.time.iloc[0] == HORIZON_S, "Missing/duplicate terminal settlement")
        require(receipt["markets"][network]["completed_900s_periods"] == 672, "Receipt coverage differs")
        for agent in run.config["agents"]:
            name, kind = agent["name"], agent["type"]
            if network not in agent["config"]["base_config"]["connections_markets"]:
                continue
            arrays = {}
            for side in ("sell", "buy"):
                allocation = np.zeros(672)
                for trade in cleared.itertuples():
                    start = int((trade.time + trade.lead_time) / 900)
                    count = int(trade.product_type / 900)
                    allocation[start : start + count] += getattr(trade, f"cleared_{side}_{name}") / count
                actual = settled[f"settled_{side}_{name}"].to_numpy()
                require(np.allclose(allocation, actual, rtol=0, atol=1e-8), f"Cleared/settled {side} differs: {name}")
                arrays[side] = actual
            positive, negative = physical_interval_energy(run, agent)
            for suffix, values in (("pos", positive), ("neg", negative)):
                actual = settled[f"settled_real_energy_{suffix}_{name}"].to_numpy()
                error = float(np.max(abs(actual - values)))
                errors.append(error)
                require(np.isfinite(actual).all() and error < 1e-8, f"Measured ledger differs: {network}/{name}")
            if kind == "system_operator":
                balance = None  # Existing SO is not self-billed.
            else:
                balance = settled[f"settled_balancing_energy_{name}"].to_numpy()
                net = positive - negative
                if kind == "heat_pump":
                    net = positive if network == "HNHT" else -negative
                elif kind == "heat_exchanger":
                    net = -negative if network == "HNHT" else positive
                expected = arrays["sell"] - arrays["buy"] - net
                require(np.isfinite(balance).all(), f"Missing financial settlement: {network}/{name}")
                require(np.allclose(expected, balance, rtol=0, atol=1e-8), f"Balancing formula differs: {name}")
                require(np.isfinite(settled[f"settled_balancing_price_{name}"]).all(), "Unpriced completed settlement")
                for suffix, values in (("pos", positive), ("neg", negative)):
                    value = receipt["markets"][network]["terminal_records"][name][f"real_energy_{suffix}"]
                    require(abs(value - values[-1]) < 1e-8, "Terminal receipt differs from measured energy")
            rows.append(
                {
                    "market": network,
                    "agent": name,
                    "type": kind,
                    "settled_buy_kwh": float(arrays["buy"].sum()),
                    "settled_sell_kwh": float(arrays["sell"].sum()),
                    "real_pos_kwh": float(positive.sum()),
                    "real_neg_kwh": float(negative.sum()),
                    "balancing_positive_kwh": float(np.maximum(balance, 0).sum()) if balance is not None else None,
                    "balancing_negative_kwh": float(np.minimum(balance, 0).sum()) if balance is not None else None,
                    "balancing_gross_kwh": float(abs(balance).sum()) if balance is not None else None,
                }
            )
        networks[network] = {
            "completed_periods": len(settled),
            "terminal_records": len(terminal),
            "balancing_positive_kwh": float(settled.settled_balancing_positive.sum()),
            "balancing_negative_kwh": float(settled.settled_balancing_negative.sum()),
        }
    return {
        "status": "PASS",
        "networks": networks,
        "maximum_measured_interval_error_kwh": max(errors),
        "numeric_state_log_sha256": digest,
        "semantics": "Existing end-sample 180-s power integration, storage energy change; HP/HEX magnitude convention",
    }, pd.DataFrame(rows)


def thermal_tables(run: SavedRun) -> dict[str, pd.DataFrame]:
    temp = temperatures(run.episode)
    stats = pd.DataFrame(
        [
            {
                "signal": name,
                "unit": "degC",
                "initial": v.iloc[0],
                "minimum": v.min(),
                "maximum": v.max(),
                "final": v.iloc[-1],
                "maximum_at_s": int(v.idxmax()),
                "startup_max_delta_K": v.loc[:1800].diff().abs().max(),
            }
            for name, v in temp.items()
        ]
    )
    joins = []
    inputs = run.traces["inputs"].set_index("time_s")
    for join in JOINS:
        row = {"join_s": join, "join_h": join / 3600}
        for signal in (
            "t_amb",
            "static_heating_thermal_load",
            "underfloor_heating_thermal_load",
            "inner_capillary_tube_mats_thermal_load",
            "compressor_thermal_load",
            "hnht_central_machine_heating_thermal_load",
            "hnlt_central_machine_supply_thermal_load",
            "bproductionmodeactivated",
            "bheatingmodeactivated",
        ):
            row[f"input_delta_{signal}"] = inputs.loc[join, signal] - inputs.loc[join - STEP_S, signal]
        for network in ("HNHT", "HNLT"):
            series = temp[f"{network}_localState_fMidTemperature"]
            row[f"{network}_first_post_join_delta_K"] = series.loc[join + STEP_S] - series.loc[join]
            row[f"{network}_window_max_delta_K"] = series.loc[join - 1800 : join + 1800].diff().abs().max()
        joins.append(row)
    switching = []
    for name, command in run.actions.items():
        if "bSetStatusOn" not in name:
            continue
        prefix = name.split("_control_")[0]
        physical = f"{prefix}_controlState_bStatusOn"
        if "CHP" in prefix:
            physical = f"{prefix}_CHP_bStatusOn"
        actual = run.episode[physical].iloc[:-1]
        switching.append(
            {
                "component": prefix,
                "command_on_h": command.ge(0.5).sum() * 0.05,
                "command_edges": int(command.diff().dropna().ne(0).sum()),
                "physical_status_on_h_left_held": actual.ge(0.5).sum() * 0.05,
                "physical_status_edges": int(actual.diff().dropna().ne(0).sum()),
            }
        )
    flows = []
    for name in run.episode:
        if "fHeatFlowRate" not in name and not name.endswith("_P_el"):
            continue
        values = run.episode[name]
        flows.append(
            {
                "signal": name,
                "kind": "instantaneous power",
                "unit": "kW",
                "minimum": values.min(),
                "maximum": values.max(),
                "right_endpoint_signed_kwh": values.iloc[1:].sum() * 0.05,
                "right_endpoint_magnitude_kwh": values.iloc[1:].abs().sum() * 0.05,
            }
        )
    return {
        "temperatures": stats,
        "joins": pd.DataFrame(joins),
        "switching": pd.DataFrame(switching),
        "flows": pd.DataFrame(flows),
    }


def consumer_bid_table(run: SavedRun) -> pd.DataFrame:
    rows = []
    market = run.traces["market"]
    for agent in run.config["agents"]:
        if agent["type"] != "consumer":
            continue
        name = agent["name"]
        network = agent["config"]["base_config"]["connections_markets"][0]
        forecasts = run.forecasts.loc[run.forecasts.agent.eq(name)].copy()
        forecasts["duration"] = forecasts.forecast_target_end_s - forecasts.forecast_target_start_s
        forecasts["lead"] = forecasts.forecast_target_start_s - forecasts.forecast_issued_at_s
        clearing = market.loc[market.market_id.eq(network) & market.record_type.eq("clearing")]
        joined = forecasts.merge(
            clearing,
            left_on=["forecast_issued_at_s", "duration", "lead"],
            right_on=["time", "product_type", "lead_time"],
            validate="one_to_one",
        )
        require(len(joined) == len(forecasts), "Forecast missing from consumer auction records")
        for field in ("forecast_point_kw", "forecast_market_demand_kw", "forecast_information_cutoff_s"):
            require(
                np.allclose(joined[field], joined[f"{field}_{name}"], rtol=0, atol=1e-10),
                f"Auction uses different recorded forecast: {name}/{field}",
            )
        require(
            np.allclose(joined.forecast_market_demand_kw, -joined.forecast_point_kw, atol=1e-10, rtol=0),
            "Consumer forecast sign translation differs",
        )
        rows.append(
            {
                "agent": name,
                "market": network,
                "forecast_records": len(joined),
                "buy_bid_positive_products": int(joined[f"buy_bid_{name}"].gt(1e-10).sum()),
                "sell_bid_positive_products": int(joined[f"sell_bid_{name}"].gt(1e-10).sum()),
                "forecast_injection_positive_products": int(joined.forecast_point_kw.gt(1e-10).sum()),
                "forecast_withdrawal_negative_products": int(joined.forecast_point_kw.lt(-1e-10).sum()),
                "note": "Unsigned bids [kWh/product]; point [kW], market demand = -signed point",
            }
        )
    return pd.DataFrame(rows)


def event_table(run: SavedRun) -> pd.DataFrame:
    e = run.episode
    source = e.diagnostic_HP_internal_conditionCheck_T1
    masks = {
        "HNLT_permission_denied": e.Strategy_localState_bAlgorithmPermission_HNLT.eq(0),
        "HP_T1_outside": (source < e.diagnostic_HP_internal_conditionCheck_T1_min)
        | (source > e.diagnostic_HP_internal_conditionCheck_T1_max),
    }
    rows = []
    for kind, mask in masks.items():
        groups = mask.ne(mask.shift()).cumsum()
        for _, series in mask.loc[mask].groupby(groups):
            rows.append(
                {
                    "kind": kind,
                    "first_sample_s": int(series.index[0]),
                    "last_sample_s": int(series.index[-1]),
                    "samples": len(series),
                    "equivalent_sample_hours": len(series) * 0.05,
                    "meaning": "Consecutive flagged saved samples, not continuous-time event bounds",
                }
            )
    return pd.DataFrame(rows)


def load_integration_table(run: SavedRun) -> pd.DataFrame:
    """Expose a source-level unit-contract discrepancy, not an inferred continuous heat balance."""
    fmu = ROOT / "environment/eta_heating_networks.fmu"
    with zipfile.ZipFile(fmu) as archive:
        xml = ET.fromstring(archive.read("modelDescription.xml"))
    variables = {variable.get("name"): variable for variable in xml.find("ModelVariables")}
    state = pd.read_csv(ROOT / "experiments/mbc/state_variables.csv", sep=";").set_index("name")
    model = ROOT.parent / "simulation_models/ETAFactoryThemalSupplySystems/ThermalNetworks/HNLT_CN_simple.mo"
    model_text = model.read_text(encoding="utf-8")
    rows = []
    for component in ("UnderfloorHeating", "InnerCapillaryTubeMats"):
        signal = f"fHeatFlowRate_{component}"
        internal = f"HNLT_CN.{component}.Q_flow"
        meter = f"HNLT_CN_{component}_WMZxxx_sensorState_fHeatFlowRate"
        require(internal in variables, f"Missing FMU internal load connector: {internal}")
        direct = f"connect({component}.Q_flow, {signal})" in model_text
        profile = run.episode[signal].iloc[1:]
        measured = run.episode[meter].iloc[1:]
        row = state.loc[signal]
        rows.append(
            {
                "component": component,
                "profile_input": signal,
                "documented_profile_unit": "kW",
                "internal_connector": internal,
                "fmu_internal_unit": variables[internal][0].get("unit"),
                "scenario_scale_multiplier": 1.0 if pd.isna(row.scenario_scale_mult) else row.scenario_scale_mult,
                "external_scale_multiplier": 1.0 if pd.isna(row.ext_scale_mult) else row.ext_scale_mult,
                "visible_modelica_direct_connection": direct,
                "modelica_sha256": sha256(model),
                "profile_signed_kwh": float(profile.sum() * 0.05),
                "meter_signed_kwh": float(measured.sum() * 0.05),
                "meter_magnitude_kwh": float(measured.abs().sum() * 0.05),
                "qualification": "Missing kW/W conversion strongly indicated by static contract; internal Q_flow "
                "not recorded, exact compiled runtime factor not independently measured",
            }
        )
    return pd.DataFrame(rows)


def hp_review(run: SavedRun) -> dict:
    e = run.episode
    source = e.diagnostic_HP_internal_conditionCheck_T1
    outside = (source < e.diagnostic_HP_internal_conditionCheck_T1_min) | (
        source > e.diagnostic_HP_internal_conditionCheck_T1_max
    )
    denied = e.diagnostic_HP_internal_bAlgorithmPermission.eq(0)
    command = e.HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm
    selected = e.diagnostic_HP_internal_top_selectControlMode_bSetStatusOn
    q = e.HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate.iloc[1:]
    return {
        "T1_outside_samples": int(outside.sum()),
        "T1_outside_equivalent_sample_hours": float(outside.iloc[:-1].sum() * 0.05),
        "T1_max_degC": float(source.max() - 273.15),
        "T1_max_at_s": int(source.idxmax()),
        "outside_mbc_on_samples": int((outside & command.ge(0.5)).sum()),
        "outside_selected_on_samples": int((outside & selected.ge(0.5)).sum()),
        "outside_physical_status_on_samples": int(
            (outside & e.diagnostic_HP_internal_physical_bStatusOn.ge(0.5)).sum()
        ),
        "outside_zero_source_flow_samples": int(
            (outside & e.diagnostic_HP_internal_physical_source_mass_flow.abs().le(1e-8)).sum()
        ),
        "outside_internal_request_max_abs": float(
            e.loc[outside, "diagnostic_HP_internal_conditionCheck_fSetPointInternal"].abs().max()
        ),
        "outside_electric_power_max_abs_kw": float(e.loc[outside, "HNHT_HNLT_HeatPump1System_P_el"].abs().max()),
        "permission_denied_samples": int(denied.sum()),
        "permission_denied_selected_differs_from_mbc_samples": int((denied & selected.ne(command)).sum()),
        "permission_granted_selected_differs_from_mbc_samples": int((~denied & selected.ne(command)).sum()),
        "permission_granted_post_initial_selection_mismatches": int(
            ((~denied & selected.ne(command)) & (e.index > 0)).sum()
        ),
        "hot_side_signed_kwh": float(q.sum() * 0.05),
        "hot_side_magnitude_kwh": float(q.abs().sum() * 0.05),
        "hot_side_negative_kwh": float(q.clip(upper=0).sum() * 0.05),
        "worst_negative_heat_kw": float(q.min()),
        "worst_negative_heat_at_s": int(q.idxmin()),
        "interpretation": "Sampled interlock response; no claim of continuous exceedance duration or certified safety",
    }


def analyze(directory: Path) -> Path:
    original = {file.name: sha256(file) for file in directory.iterdir() if file.is_file()}
    run = load_week(directory)
    provenance = audit_provenance(run)
    products = audit_products_and_prices(run)
    market, agents = audit_settlements(run)
    tables = thermal_tables(run)
    tables["consumer_bids"] = consumer_bid_table(run)
    tables["events"] = event_table(run)
    tables["load_integration"] = load_integration_table(run)
    constraints = constraint_review(run)
    evaluator = EpisodeEvaluator(None, run.episode.reset_index(drop=True), STEP_S, HORIZON_S)
    official = evaluator.evaluate_hnht_only_episode()
    saved_kpis = read_json(directory / "week_000-01_episode_evaluation.json")
    require(official == saved_kpis, "Official KPI recomputation differs from saved evaluation")
    tables["official_kpis"] = pd.DataFrame(
        [
            {"category": category, "metric": metric, **value}
            for category, metrics in official.items()
            for metric, value in metrics.items()
        ]
    )
    quality = read_json(directory / "thermal_quality.json")
    summary = {
        "physical_execution": "PASS",
        "controller_forecast_causality": "PASS",
        "market_terminal": "PASS",
        "scientific_reference": "BLOCKED pending UFH/ICTM unit-contract verification, thermal acceptance "
        "and HP reverse-flow review",
        "provenance": provenance,
        "products_and_prices": products,
        "market": market,
        "hp": hp_review(run),
        "official_kpis": official,
        "constraints": constraints,
        "controller_tracking": quality["controller_tracking"],
        "load_integration_review": tables["load_integration"].to_dict("records"),
        "source_days_utc": run.report["source_days_utc"],
        "original_artifact_sha256": original,
        "caveats": [
            "Known-ahead tariffs are an acknowledged assumption, not historically demonstrated availability",
            "No finite StateConfig abort bounds; model SOC bands are not network safety limits",
            "99.97% official completion is len(states)-2 legacy counting; actual transitions are 3360",
            "Point-sampled diagnostics do not establish between-sample maxima or continuous durations",
        ],
    }
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    output = ROOT / "results/replay_week_analysis" / directory.name / f"audit_{stamp}_{uuid4().hex[:8]}"
    output.mkdir(parents=True, exist_ok=False)
    tables["agent_settlements"] = agents
    for name, table in tables.items():
        table.to_csv(output / f"{name}.csv", index=False)
    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week_analysis_plots import (  # noqa: PLC0415
        save_plots,
    )

    save_plots(run, output)
    require(
        {file.name: sha256(file) for file in directory.iterdir() if file.is_file()} == original,
        "Original run artifacts changed during read-only analysis",
    )
    with (output / "analysis.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, indent=2, allow_nan=False)
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    args = parser.parse_args(argv)
    output = analyze(args.run_dir)
    print(f"Saved-week audit only (no physical execution): {output}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
