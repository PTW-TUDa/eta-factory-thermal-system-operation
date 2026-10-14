"""Read-only adapters for the validated coupled forecast and Boiler artifacts."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.utils.evaluation_utils.metrics import (
    abs_temperature_error_cooling_network,
    abs_temperature_error_heating_network,
)
from eta_factory_thermal_system_operation.utils.visualization.artifacts import file_hash
from eta_factory_thermal_system_operation.utils.visualization.comparison import metrics_from_evaluation
from eta_factory_thermal_system_operation.utils.visualization.contracts import (
    ActionTraceView,
    ClearingView,
    CollapseView,
    DispatchView,
    ForecastView,
    KPIView,
    PeriodEnergyView,
    PowerView,
    RunContext,
    SettlementView,
    SignalSpec,
    Stage,
    TemperatureView,
)
from eta_factory_thermal_system_operation.utils.visualization.forecast import forecast_scores
from eta_factory_thermal_system_operation.utils.visualization.market import balancing_summary
from eta_factory_thermal_system_operation.utils.visualization.validation import episode_intervals, require_columns

FORECAST_SERIES = "EXP-2026-10-09-coupled-forecast-v3"
AUDIT_SERIES = "bid_to_action_audit_20261009_v4"
BOILER_SERIES = "EXP-2026-10-09-coupled-boiler-mechanism-v2"
VARIANTS = ("B0", "F1", "F2", "F3")
BOILER_VARIANTS = tuple(f"{mode}_{provider}" for mode in ("C0", "C1") for provider in ("F1", "F2", "F3"))
HP = "HeatPump1System"
HEX = "HeatExchanger1System"
BOILER = "CondensingBoilerSystem"


def spec(unit, kind, stage, *, phase="delivery_interval", evidence="derived", source="", positive=None):
    return SignalSpec(unit, kind, stage, phase, evidence, source_column=source, positive_direction=positive)


def ordered(frame, view):
    return frame.sort_values(list(view.identity), kind="stable").reset_index(drop=True)


def forecast_view(native: pd.DataFrame, context: RunContext, *, scenario_offset_s: float) -> ForecastView:
    require_columns(
        native,
        (
            "agent",
            "network",
            "issued_at_s",
            "target_start_s",
            "target_end_s",
            "product_duration_s",
            "lead_time_s",
            "predicted_raw_kw",
            "actual_raw_kw",
            "provider",
            "information_cutoff_s",
        ),
    )
    data = native.rename(
        columns={
            "issued_at_s": "issue_s",
            "target_start_s": "start_s",
            "target_end_s": "end_s",
            "product_duration_s": "duration_s",
            "lead_time_s": "lead_s",
            "predicted_raw_kw": "prediction_kw",
            "actual_raw_kw": "actual_kw",
        }
    ).copy()
    data["variant"] = context.variant
    for column in ("issue_s", "start_s", "end_s", "information_cutoff_s"):
        data[column] -= scenario_offset_s
    if not np.isfinite(data.information_cutoff_s).all():
        raise ValueError("Missing or nonfinite forecast information cutoff")
    if context.variant in {"F1", "F2"} and (data.information_cutoff_s > data.issue_s).any():
        raise ValueError("Causal provider contains future information")
    return ForecastView(
        ordered(data, ForecastView),
        {
            "prediction_kw": spec(
                "kW",
                "power",
                Stage.DERIVED,
                source="predicted_raw_kw",
                positive="thermal injection; consumption negative",
            ),
            "actual_kw": spec(
                "kW",
                "power",
                Stage.EXOGENOUS,
                evidence="scenario_window_truth",
                source="actual_raw_kw",
                positive="thermal injection; consumption negative",
            ),
        },
        (context,),
    )


def market_views(native, context, agents, selected_agents, *, duration_s=86400, require_complete=True):  # noqa: PLR0912 -- explicit artifact/side validation
    require_columns(
        native,
        (
            "market_id",
            "record_type",
            "time",
            "product_type",
            "lead_time",
            "settlement_start_s",
            "settlement_end_s",
            "settlement_status",
            "clearing_price",
        ),
    )
    if not set(native.market_id) <= {"HNHT", "HNLT"}:
        raise ValueError("Unexpected thermal market")
    clears = native[native.record_type == "clearing"]
    if clears.duplicated(["market_id", "time", "product_type", "lead_time"]).any():
        raise ValueError("Duplicated clearing identity")
    settled = native[native.settlement_start_s.notna()]
    for network in ("HNHT", "HNLT"):
        group = settled[settled.market_id == network].sort_values("settlement_start_s")
        expected = int(duration_s // 900)
        if (
            (require_complete and len(group) != expected)
            or len(group) > expected
            or not np.array_equal(group.settlement_start_s.to_numpy(), np.arange(len(group)) * 900)
        ):
            raise ValueError(f"Expected {expected} unique contiguous settlements per network")
        if not np.array_equal(group.settlement_end_s.to_numpy(), np.arange(1, len(group) + 1) * 900):
            raise ValueError("Invalid settlement duration")
        terminal = group[group.record_type == "terminal_reconstruction"]
        if (
            (require_complete and len(terminal) != 1)
            or len(terminal) > 1
            or (len(terminal) and terminal.settlement_end_s.iloc[0] != expected * 900)
        ):
            raise ValueError("Expected exactly one final terminal settlement per network")
    clearing_rows, settlement_rows = [], []
    for agent in agents:
        name, kind = agent["name"], agent["type"]
        networks = agent["config"]["base_config"]["connections_markets"]
        for network in networks:
            for row in clears[clears.market_id == network].to_dict("records"):
                clearing_rows.append(
                    {
                        "variant": context.variant,
                        "network": network,
                        "agent": name,
                        "issue_s": row["time"],
                        "duration_s": row["product_type"],
                        "lead_s": row["lead_time"],
                        "bid_buy_kwh": row[f"buy_bid_{name}"],
                        "bid_sell_kwh": row[f"sell_bid_{name}"],
                        "cleared_buy_kwh": row[f"cleared_buy_{name}"],
                        "cleared_sell_kwh": row[f"cleared_sell_{name}"],
                        "clearing_price": row["clearing_price"],
                        "record_type": "clearing",
                    }
                )
            if kind == "system_operator":
                continue
            cohort = (
                "selected_consumer"
                if name in selected_agents
                else "unchanged_consumer"
                if kind == "consumer"
                else "structural"
            )
            for row in settled[settled.market_id == network].to_dict("records"):
                injection, withdrawal = row[f"settled_real_energy_pos_{name}"], row[f"settled_real_energy_neg_{name}"]
                if (name == HP and network == "HNHT") or (name == HEX and network == "HNLT"):
                    withdrawal = 0.0
                elif name in {HP, HEX}:
                    injection = 0.0
                settlement_rows.append(
                    {
                        "variant": context.variant,
                        "network": network,
                        "agent": name,
                        "start_s": row["settlement_start_s"],
                        "end_s": row["settlement_end_s"],
                        "buy_kwh": row[f"settled_buy_{name}"],
                        "sell_kwh": row[f"settled_sell_{name}"],
                        "balance_kwh": row[f"settled_balancing_energy_{name}"],
                        "physical_injection_kwh": injection,
                        "physical_withdrawal_kwh": withdrawal,
                        "balance_price": row[f"settled_balancing_price_{name}"],
                        "cohort": cohort,
                        "status": row["settlement_status"],
                    }
                )
    clear_specs = {
        key: spec("kWh", "interval_energy", Stage.DERIVED, phase="product_at_issue")
        for key in ("bid_buy_kwh", "bid_sell_kwh", "cleared_buy_kwh", "cleared_sell_kwh")
    }
    clear_specs["clearing_price"] = spec("EUR/kWh", "price", Stage.DERIVED, phase="product_at_issue")
    settlement_specs = {
        key: spec("kWh", "interval_energy", Stage.DERIVED)
        for key in ("buy_kwh", "sell_kwh", "balance_kwh", "physical_injection_kwh", "physical_withdrawal_kwh")
    }
    settlement_specs["balance_price"] = spec("EUR/kWh", "price", Stage.DERIVED)
    settlement_specs["balance_kwh"] = spec(
        "kWh",
        "interval_energy",
        Stage.DERIVED,
        positive="(SELL - BUY) - (physical injection - withdrawal); contracted net injection above physical",
    )
    return (
        ClearingView(
            ordered(pd.DataFrame(clearing_rows, columns=(*ClearingView.required, "record_type")), ClearingView),
            clear_specs,
            (context,),
        ),
        SettlementView(
            ordered(
                pd.DataFrame(settlement_rows)
                if settlement_rows
                else pd.DataFrame(columns=(*SettlementView.required, "balance_price")),
                SettlementView,
            ),
            settlement_specs,
            (context,),
        ),
    )


def action_view(native, context, *, boiler=False):
    data = native.copy()
    if boiler:
        data["component"] = BOILER
        data["variant"] = context.variant
        data = data.rename(
            columns={
                "written_setpoint_c": "written_temperature_c",
                "selected_setpoint_c": "selected_temperature_c",
                "physical_on": "physical_status",
            }
        )
        data["request_origin"] = "recorded"
    else:
        data["written_temperature_c"] = data.written_setpoint
        data["selected_temperature_c"] = data.selected_setpoint
        hp = data.component == HP
        data["hp_off_sentinel"] = hp & (data.written_setpoint.eq(0) | data.selected_setpoint.eq(0))
        for column in ("written_temperature_c", "selected_temperature_c"):
            off_sentinel = hp & data[column].eq(0)
            data.loc[hp, column] -= 273.15
            data.loc[off_sentinel, column] = np.nan
            data.loc[data.component.isin(["VSIStorageSystem", "HVFAStorageSystem"]), column] = np.nan
        data["request_origin"] = "REPLAYED"
    data["heat_meter_side"] = data.component.map(
        {
            HP: "HNHT-side heat-pump output (WMZ342), not HNLT source withdrawal",
            HEX: "HNLT-side transferred heat (WMZ215)",
            BOILER: "HNHT-side Boiler heat meter (WMZ331)",
        }
    )
    data["allocation_network"] = data.component.map(
        {
            "CHP1System": "HNHT",
            "CHP2System": "HNHT",
            BOILER: "HNHT",
            "VSIStorageSystem": "HNHT",
            HP: "HNHT",
            HEX: "HNLT",
            "HVFAStorageSystem": "HNLT",
            "OuterCapillaryTubeMatsSystem": "HNLT",
        }
    )
    data["selected_setpoint_scope"] = data.component.map(
        {
            HP: "Nested HeatPump setpoint selector readback",
        }
    )
    data["endpoint_s"] = data.time_s + context.sampling_time_s
    for _, group in data.groupby("component"):
        if len(group) != 480 or not np.array_equal(group.time_s.to_numpy(), np.arange(480) * 180):
            raise ValueError("Action trace must have exactly 480 ordered control intervals")
    specs = {
        "requested_power_kw": spec(
            "kW", "power", Stage.REQUESTED, phase="command_start", evidence="recorded" if boiler else "REPLAYED"
        ),
        "written_temperature_c": spec(
            "degC", "temperature", Stage.WRITTEN, phase="subsequent_endpoint", evidence="recorded"
        ),
        "selected_temperature_c": spec(
            "degC", "temperature", Stage.SELECTED, phase="subsequent_endpoint", evidence="measured"
        ),
        "physical_heat_kw": spec(
            "kW",
            "power",
            Stage.PHYSICAL,
            phase="subsequent_endpoint",
            evidence="measured",
            source="physical_heat_kw",
            positive="native heat-meter sign; physical side declared in heat_meter_side",
        ),
        "physical_status": spec(
            "1", "boolean", Stage.PHYSICAL, phase="subsequent_endpoint", evidence="measured_system_or_component_status"
        ),
        "allocated_sell_kwh": spec("kWh", "interval_energy", Stage.DERIVED),
    }
    for column, stage in (("written_on", Stage.WRITTEN), ("selected_on", Stage.SELECTED)):
        if column in data:
            specs[column] = spec("1", "boolean", stage, phase="subsequent_endpoint", evidence="measured")
    return ActionTraceView(ordered(data, ActionTraceView), specs, (context,))


def period_view(native, context):
    data = native.rename(columns={"requested_energy_kwh": "requested_kwh", "delivered_kwh": "delivered_kwh"}).copy()
    data["variant"], data["component"] = context.variant, BOILER
    data["start_s"] = data.period * 900
    data["end_s"] = data.start_s + 900
    if len(data) != 96 or not np.array_equal(data.start_s.to_numpy(), np.arange(96) * 900):
        raise ValueError("Boiler periods must contain 96 completed delivery intervals")
    return PeriodEnergyView(
        ordered(data, PeriodEnergyView),
        {
            "requested_kwh": spec("kWh", "interval_energy", Stage.REQUESTED, evidence="allocated_request"),
            "delivered_kwh": spec("kWh", "interval_energy", Stage.PHYSICAL, evidence="endpoint_integral"),
        },
        (context,),
    )


@dataclass(frozen=True)
class CoupledPlotData:
    forecast: ForecastView
    clearing: ClearingView
    settlements: SettlementView
    actions: ActionTraceView
    boiler_actions: ActionTraceView
    boiler_periods: PeriodEnergyView
    kpis: KPIView
    sources: tuple[Path, ...]
    provenance: dict
    checks: dict


@dataclass(frozen=True)
class CoupledV2PlotData:
    baseline: CoupledPlotData
    dispatch: DispatchView
    powers: PowerView
    temperatures: TemperatureView
    collapse: CollapseView
    sources: tuple[Path, ...]
    checks: dict


class CoupledArtifactReader:
    """Load only files; no environment, forecast provider or action adapter imports."""

    def __init__(self, root: Path):
        self.root = root
        self.sources: list[Path] = []

    def load_single_run(self, *, run_name=None):
        # Imported lazily because the normal-run adapter reuses this module's pure mappings.
        from .visualization_run_adapter import load_single_run  # noqa: PLC0415

        return load_single_run(self, run_name=run_name)

    def read(self, path: Path, *, episode=False):
        self.sources.append(path)
        if path.suffix == ".json":
            return json.loads(path.read_text(encoding="utf-8"))
        return pd.read_csv(
            path, sep=";" if episode else ",", decimal="," if episode else ".", float_precision="round_trip"
        )

    def load_v2(self) -> CoupledV2PlotData:
        baseline = self.load()
        dispatch, powers, temperatures = [], [], []
        for context in baseline.forecast.contexts:
            episode = self.read(
                self.root / FORECAST_SERIES / "per_run" / context.variant / "baseline_000-01_episode.csv",
                episode=True,
            )
            state, power, temperature = episode_views(episode, context)
            dispatch.append(state)
            powers.append(power)
            temperatures.append(temperature)
        collapse = collapse_view(
            self.read(self.root / AUDIT_SERIES / "forecast_comparisons.csv"),
            self.read(self.root / AUDIT_SERIES / "component_comparisons.csv"),
        )
        checks = dict(baseline.checks)
        counts = collapse.frame.groupby(["variant", "cohort"]).size()
        expected = {"consumer_product": 504, "component_step": 3840, "component_period": 768}
        for variant in ("F2", "F3"):
            for cohort, size in expected.items():
                if counts.get((variant, cohort)) != size:
                    raise ValueError("Saved audit cohort sizes differ from validated evidence")
        native_counts = collapse.frame.groupby(["cohort", "variant", "native_stage"]).size()
        summary = baseline.provenance["audit_summary"]
        for cohort, key in (
            ("consumer_product", "forecast_counts"),
            ("component_step", "component_step_counts"),
            ("component_period", "component_period_counts"),
        ):
            for variant, values in summary[key].items():
                actual = native_counts.loc[cohort, variant].to_dict()
                if actual != values:
                    raise ValueError("Collapse counts differ from saved audit summary")
        checks["collapse_cohort_counts"] = [
            {"variant": v, "cohort": c, "count": int(n)} for (v, c), n in counts.items()
        ]
        checks["collapse_counts_match_saved_summary"] = True
        return CoupledV2PlotData(
            baseline,
            combine(dispatch),
            combine(powers),
            combine(temperatures),
            collapse,
            tuple(sorted(set(self.sources))),
            checks,
        )

    def load(self) -> CoupledPlotData:  # noqa: PLR0912 -- distinct evidence validation paths
        forecast_root, boiler_root, audit_root = (
            self.root / name for name in (FORECAST_SERIES, BOILER_SERIES, AUDIT_SERIES)
        )
        manifest, boiler_manifest = self.read(forecast_root / "manifest.json"), self.read(boiler_root / "manifest.json")
        for value in (manifest, boiler_manifest):
            if value.get("status") != "complete" or value.get("simulation_only") is not True:
                raise ValueError("Only completed simulation evidence is supported")
        if manifest.get("sampling_time_s") != 180 or manifest.get("duration_hours") != 24:
            raise ValueError("This coupled recipe requires the recorded 24 h / 180 s timing contract")
        for key, value in manifest["source_hashes"].items():
            if (
                key.endswith(("ScenarioData.csv", ".fmu", "fmu_params_baseline.json", "mbc_agents.json"))
                and boiler_manifest["source_hashes"].get(key) != value
            ):
                raise ValueError(f"Incompatible experiment sources: {key}")
        comparison, boiler_comparison = (
            self.read(forecast_root / "comparison.json"),
            self.read(boiler_root / "comparison.json"),
        )
        if not comparison["baseline_gate"]["passed"] or not boiler_comparison["baseline_gate"]["passed"]:
            raise ValueError("Baseline reproduction gate did not pass")
        forecasts, clearings, settlements, actions, boiler_actions, periods, kpis = [], [], [], [], [], [], []
        start = pd.Timestamp(manifest["evaluation_start_utc"])
        selected = manifest["selected_agents"]
        contexts = {}
        episode_hashes = []
        for variant in (*VARIANTS, *BOILER_VARIANTS):
            directory = (forecast_root if variant in VARIANTS else boiler_root) / "per_run" / variant
            context = RunContext(
                directory.parents[1].name, str(start), variant, "baseline", "eta_heating_networks", start, 180
            )
            contexts[variant] = context
            native_episode = self.read(directory / "baseline_000-01_episode.csv", episode=True)
            episode_intervals(native_episode, 180, 86400)
            if variant in VARIANTS:
                episode_hashes.append(file_hash(directory / "baseline_000-01_episode.csv"))
                config = self.read(forecast_root / f"{variant}_agents_config.json")
                market = self.read(directory / "baseline_bidding_log.csv")
                offset = float(market.scenario_time.iloc[0] - market.time.iloc[0])
                if not np.isfinite(offset) or not np.allclose(
                    (market.scenario_time - market.time).dropna(), offset, atol=1e-9, rtol=0
                ):
                    raise ValueError("Inconsistent scenario/evaluation clock offset")
                forecasts.append(
                    forecast_view(self.read(directory / "forecast_records.csv"), context, scenario_offset_s=offset)
                )
                clear, settle = market_views(market, context, config["agents"], selected)
                clearings.append(clear)
                settlements.append(settle)
            else:
                boiler_actions.append(action_view(self.read(directory / "boiler_trace.csv"), context, boiler=True))
                period = period_view(self.read(directory / "boiler_periods.csv"), context)
                periods.append(period)
                expected = boiler_comparison["variants"][variant]["boiler"]
                verify_boiler_quantities(period, expected, variant)
                kpis.append(
                    {
                        "variant": variant,
                        "metric": "boiler/absolute_delivery_error",
                        "value": expected["sum_absolute_interval_delivery_error_kwh"],
                        "unit": "kWh",
                        "origin": "supplemental",
                        "scope": "24 h coupled standard scenario",
                    }
                )
            evaluation = self.read(directory / "baseline_000-01_episode_evaluation.json")
            kpis.extend(metrics_from_evaluation(evaluation, variant, scope="24 h coupled standard scenario"))
        if len(set(episode_hashes)) != 1:
            raise ValueError("Validated C0 forecast physical episodes are no longer identical")
        audit_provenance, audit_summary = (
            self.read(audit_root / "provenance.json"),
            self.read(audit_root / "summary.json"),
        )
        for path in self.sources:
            if path.parent.name in VARIANTS and path.name in {
                "baseline_bidding_log.csv",
                "baseline_000-01_episode.csv",
            }:
                suffix = f"{FORECAST_SERIES}/per_run/{path.parent.name}/{path.name}"
                recorded = [value for key, value in audit_provenance.items() if key.replace("\\", "/").endswith(suffix)]
                if recorded != [file_hash(path)]:
                    raise ValueError(f"Audit source mismatch: {suffix}")
        for variant in ("B0", "F2", "F3"):
            actions.append(action_view(self.read(audit_root / f"action_trace_{variant}.csv"), contexts[variant]))
        forecast, clearing, settlement, action, boiler_action, period = (
            combine(views) for views in (forecasts, clearings, settlements, actions, boiler_actions, periods)
        )
        scores = forecast_scores(forecast)
        targets = forecast.frame.groupby(["network", "agent", "duration_s", "lead_s", "issue_s"]).actual_kw
        if ((targets.max() - targets.min()).abs() > 1e-12).any():
            raise ValueError("Variants do not share the same actual forecast target")
        totals = balancing_summary(settlement)
        verify_saved_scores(scores, comparison)
        verify_saved_balancing(totals, comparison)
        for row in totals.itertuples():
            kpis.append(
                {
                    "variant": row.variant,
                    "metric": f"balancing/{row.network}/{row.cohort}",
                    "value": row.gross_kwh,
                    "unit": "kWh",
                    "origin": "supplemental",
                    "scope": "24 h coupled standard scenario",
                }
            )
        return CoupledPlotData(
            forecast,
            clearing,
            settlement,
            action,
            boiler_action,
            period,
            KPIView(ordered(pd.DataFrame(kpis), KPIView), {}),
            tuple(self.sources),
            {
                "forecast": manifest,
                "boiler": boiler_manifest,
                "audit": audit_provenance,
                "audit_summary": audit_summary,
            },
            {
                "forecast_scores_match": True,
                "settlement_counts": {v: dict.fromkeys(("HNHT", "HNLT"), 96) for v in VARIANTS},
                "c0_physical_episodes_identical": True,
                "boiler_saved_quantities_match": True,
                "forecast_counts": scores.to_dict("records"),
            },
        )


def combine(views):
    view_type = type(views[0])
    return view_type(
        ordered(pd.concat([view.frame for view in views], ignore_index=True), view_type),
        views[0].specs,
        tuple(context for view in views for context in view.contexts),
    )


def verify_saved_scores(scores, comparison):
    for variant, result in comparison["variants"].items():
        for expected in result["forecast_scores"]:
            if "agent" not in expected:
                continue
            row = scores[
                (scores.variant == variant)
                & (scores.agent == expected["agent"])
                & (scores.duration_s == expected["product_duration_s"])
                & (scores.lead_s == expected["lead_time_s"])
            ]
            if len(row) != 1 or int(row.iloc[0]["count"]) != expected["count"]:
                raise ValueError("Forecast score identity/count mismatch")
            for metric in ("mae_kw", "rmse_kw"):
                if not np.isclose(row.iloc[0][metric], expected[metric], atol=1e-12, rtol=0):
                    raise ValueError(f"Forecast score mismatch: {variant}/{metric}")


def verify_boiler_quantities(period, expected, variant):
    quantities = {
        "requested_energy_kwh": period.frame.requested_kwh.sum(),
        "delivered_energy_kwh": period.frame.delivered_kwh.sum(),
        "sum_absolute_interval_delivery_error_kwh": (period.frame.delivered_kwh - period.frame.requested_kwh)
        .abs()
        .sum(),
    }
    for key, value in quantities.items():
        if not np.isclose(value, expected[key], atol=1e-9, rtol=0):
            raise ValueError(f"Boiler saved analysis mismatch: {variant}/{key}")


def verify_saved_balancing(totals, comparison):
    keys = {
        "selected_consumer": "forecast_consumer_balancing_kwh",
        "unchanged_consumer": "unchanged_consumer_balancing_kwh",
        "structural": "structural_balancing_kwh",
    }
    for row in totals.itertuples():
        expected = comparison["variants"][row.variant]["markets"][row.network][keys[row.cohort]]
        if not np.isclose(row.gross_kwh, expected, atol=1e-9, rtol=0):
            raise ValueError("Balancing cohort mismatch")


# Native names and meter boundaries belong here, never in shared renderers.
COMPONENT_SIGNALS = {
    "CHP1System": ("HNHT", "HNHT_CHP1System", "WMZ32x", "CHP_bStatusOn", None, "HNHT injection"),
    "CHP2System": ("HNHT", "HNHT_CHP2System", "WMZ32x", "CHP_bStatusOn", None, "HNHT injection"),
    BOILER: ("HNHT", "HNHT_CondensingBoilerSystem", "WMZ331", "controlState_bStatusOn", None, "HNHT injection"),
    "VSIStorageSystem": (
        "HNHT",
        "HNHT_VSIStorageSystem",
        "WMZ305",
        "controlState_bStatusOn",
        "localState_bLoading",
        "HNHT storage meter; native sign, loading shown separately",
    ),
    HP: (
        "HNHT",
        "HNHT_HNLT_HeatPump1System",
        "WMZ342",
        None,
        None,
        "HNHT sink output; HNLT source is not independently measured here",
    ),
    HEX: ("HNLT", "HNHT_HNLT_HeatExchanger1System", "WMZ215", "controlState_bStatusOn", None, "HNLT delivered heat"),
    "HVFAStorageSystem": (
        "HNLT",
        "HNLT_HVFASystem",
        "WMZx05",
        "controlState_bStatusOn",
        "bLoading",
        "HNLT network-side meter, not storage-energy proxy",
    ),
    "OuterCapillaryTubeMatsSystem": (
        "HNLT",
        "HNLT_OuterCapillaryTubeMats",
        "WMZ235",
        "controlState_bStatusOn",
        None,
        "HNLT native meter; positive withdrawal in this setup",
    ),
}
ELECTRIC_METERS = {
    "CHP1System": ("P_el",),
    "CHP2System": ("P_el",),
    BOILER: (),
    "VSIStorageSystem": ("PU305_P_el", "PU306_P_el"),
    HP: ("P_el",),
    HEX: ("PU215_P_el", "PU315_P_el"),
    "HVFAStorageSystem": ("PU7x0_P_el", "PUx05_P_el"),
    "OuterCapillaryTubeMatsSystem": ("PU235_P_el", "PU600_P_el"),
}


def episode_views(native, context, *, duration_s=86400, include_temperatures=True):
    intervals = episode_intervals(native, context.sampling_time_s, duration_s)
    dispatch, powers = [], []
    for component, (network, prefix, meter, status, loading, side) in COMPONENT_SIGNALS.items():
        status_column = "diagnostic_HP_internal_physical_bStatusOn" if component == HP else f"{prefix}_{status}"
        for row in intervals.to_dict("records"):
            on = row.get(status_column, np.nan)
            mode = row.get(f"{prefix}_{loading}", np.nan) if loading else np.nan
            if on not in (0, 1) and not pd.isna(on):
                raise ValueError("Recorded dispatch status is not binary")
            if loading and mode not in (0, 1) and not pd.isna(mode):
                raise ValueError("Recorded storage loading is not binary")
            state = "unknown"
            if on == 0:
                state = "off"
            elif on == 1:
                state = (
                    ("loading" if mode == 1 else "discharging" if mode == 0 else "unknown")
                    if loading
                    else ("on" if component in {"CHP1System", "CHP2System", HP} else "system on")
                )
            dispatch.append(
                {
                    "variant": context.variant,
                    "component": component,
                    "time_s": row["time_s"],
                    "endpoint_s": row["endpoint_s"],
                    "state": state,
                    "state_evidence": status_column + (f"; {prefix}_{loading}" if loading else ""),
                    "algorithm_mode": row.get(f"{prefix}_control_bAlgorithmModeActivated", np.nan),
                }
            )
        heat = f"{prefix}_{meter}_sensorState_fHeatFlowRate"
        signals = {"thermal": ((heat,), side)}
        electrical = tuple(f"{prefix}_{name}" for name in ELECTRIC_METERS[component])
        if electrical:
            signals["electrical"] = (
                electrical,
                "native generation/consumption" if len(electrical) == 1 else "sum of listed pump meters",
            )
        if component in {"CHP1System", "CHP2System", BOILER}:
            signals["gas"] = ((f"{prefix}_P_gas",), "component gas consumption")
        for signal, (columns, boundary) in signals.items():
            values = (
                intervals[list(columns)].sum(axis=1, min_count=len(columns))
                if set(columns) <= set(intervals)
                else (pd.Series(np.nan, index=intervals.index))
            )
            for index, value in enumerate(values):
                powers.append(
                    {
                        "variant": context.variant,
                        "network": network,
                        "component": component,
                        "signal": signal,
                        "time_s": intervals.time_s.iloc[index],
                        "endpoint_s": intervals.endpoint_s.iloc[index],
                        "value_kw": value,
                        "side": boundary,
                        "source_column": "; ".join(columns),
                        "evidence_kind": "measured" if len(columns) == 1 else "sum_of_measured_meters",
                    }
                )
    return (
        DispatchView(
            ordered(pd.DataFrame(dispatch), DispatchView),
            {
                "algorithm_mode": spec("1", "boolean", Stage.WRITTEN, phase="subsequent_endpoint", evidence="recorded"),
            },
            (context,),
        ),
        PowerView(
            ordered(pd.DataFrame(powers), PowerView),
            {
                "value_kw": spec(
                    "kW",
                    "power",
                    Stage.PHYSICAL,
                    phase="subsequent_endpoint",
                    evidence="declared_native_meter_boundary",
                ),
            },
            (context,),
        ),
        temperature_view(intervals, context) if include_temperatures else None,
    )


def temperature_view(intervals, context):
    require_columns(intervals, ("bProductionModeActivated", "bHeatingModeActivated"))
    rows = []
    for network in ("HNHT", "HNLT"):
        for row in intervals.to_dict("records"):
            production, heating = row["bProductionModeActivated"], row["bHeatingModeActivated"]
            if production not in (0, 1) or heating not in (0, 1):
                raise ValueError("Temperature modes must be recorded binary values")
            upper = row.get(f"{network}_localState_fUpperTemperature", np.nan)
            middle = row.get(f"{network}_localState_fMidTemperature", np.nan)
            lower = row.get(f"{network}_localState_fLowerTemperature", np.nan)
            # Same requirements and one-sided helpers as EpisodeEvaluator._calculate_supply_security.
            target = (70 if production else 55) if network == "HNHT" else (34 if production else 40)
            cooling = np.nan if network == "HNHT" else (40 if production else 46)
            observed = upper if network == "HNHT" else middle
            rows.append(
                {
                    "variant": context.variant,
                    "network": network,
                    "time_s": row["time_s"],
                    "endpoint_s": row["endpoint_s"],
                    "upper_c": upper,
                    "middle_c": middle,
                    "lower_c": lower,
                    "production_mode": production,
                    "heating_mode": heating,
                    "heating_target_c": target,
                    "cooling_target_c": cooling,
                    "heating_error_k": abs_temperature_error_heating_network(observed, target)
                    if pd.notna(observed)
                    else np.nan,
                    "cooling_error_k": abs_temperature_error_cooling_network(observed, cooling)
                    if network == "HNLT" and pd.notna(observed)
                    else np.nan,
                }
            )
    specs = {
        name: spec(
            "degC",
            "temperature",
            Stage.PHYSICAL if name in {"upper_c", "middle_c", "lower_c"} else Stage.EXOGENOUS,
            phase="subsequent_endpoint",
            evidence="recorded" if name in {"upper_c", "middle_c", "lower_c"} else "existing_evaluator_requirement",
        )
        for name in ("upper_c", "middle_c", "lower_c", "heating_target_c", "cooling_target_c")
    }
    for name in ("heating_error_k", "cooling_error_k"):
        specs[name] = spec(
            "K",
            "temperature_error",
            Stage.DERIVED,
            phase="subsequent_endpoint",
            evidence="existing_one_sided_evaluator_helper",
        )
    for name in ("production_mode", "heating_mode"):
        specs[name] = spec("1", "boolean", Stage.EXOGENOUS, phase="subsequent_endpoint", evidence="recorded")
    return TemperatureView(ordered(pd.DataFrame(rows), TemperatureView), specs, (context,))


def collapse_view(forecast, components):
    require_columns(
        forecast, ("variant", "network", "consumer", "time_s", "product_duration_s", "lead_time_s", "first_stage")
    )
    require_columns(components, ("variant", "component", "time_s", "first_stage", "collapse_location"))
    rows = []
    forecast_labels = {
        "A": "A: forecast -> bid",
        "B": "B: bid -> clearing",
        "continues": "continues beyond clearing",
        "no_forecast_difference": "no forecast difference",
    }
    component_labels = {
        "C": "C: allocation -> local request",
        "D": "D: local request / written adapter",
        "unchanged_allocation": "unchanged allocation",
        "downstream": "continues beyond written (not causal)",
    }
    for row in forecast.to_dict("records"):
        rows.append(
            {
                "variant": row["variant"],
                "cohort": "consumer_product",
                "subject": f"{row['network']}: {row['consumer']}",
                "pair_id": f"{row['time_s']}:{row['product_duration_s']}:{row['lead_time_s']}",
                "first_stage": forecast_labels[row["first_stage"]],
                "native_stage": row["first_stage"],
                "evidence_kind": "saved forecast/bid/clearing comparisons",
            }
        )
    for row in components.to_dict("records"):
        for cohort in ("component_step", "component_period"):
            if cohort == "component_period" and row["time_s"] % 900:
                continue
            rows.append(
                {
                    "variant": row["variant"],
                    "cohort": cohort,
                    "subject": row["component"],
                    "pair_id": str(row["time_s"]),
                    "first_stage": component_labels[row["first_stage"]],
                    "native_stage": row["first_stage"],
                    "evidence_kind": "REPLAYED requests; recorded written/physical",
                    "collapse_location": row["collapse_location"],
                }
            )
    return CollapseView(ordered(pd.DataFrame(rows), CollapseView), {})
