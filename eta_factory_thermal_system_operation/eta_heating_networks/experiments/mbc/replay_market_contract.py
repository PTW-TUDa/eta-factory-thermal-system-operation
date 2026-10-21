"""Opt-in replay market policy and nonphysical audit; never instantiate an FMU."""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.data import scenario_replay as builder
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (
    ReplayDataset,
    load_replay_dataset,
    require,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT
from eta_factory_thermal_system_operation.utils.mbc_utils.base.dynamic_object import DynamicObject
from eta_factory_thermal_system_operation.utils.mbc_utils.components.converter import ConverterAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.components.heat_pump import HeatPumpAgent

POLICY_PATH = Path(__file__).with_suffix(".json")
METRIC_PATH = Path(__file__).with_name("replay_metric_inventory.json")
HORIZON_S = 604800
PRODUCTS = ((900, 0), (3600, 0), (3600, 3600), (3600, 7200))
PRICE_COLUMNS = ("electricity_price_euro_per_kWh", "gas_price_euro_per_kWh", "feed_in_tariff_euro_per_kWh")


def load_policy() -> dict:
    policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    require(
        policy["schema_version"] == 2
        and policy["contract_id"] == "REVISION-A-MARKET-TERMINAL-v2"
        and policy["horizon_s"] == HORIZON_S
        and policy["control_interval_s"] == 180
        and policy["products"] == [list(pair) for pair in PRODUCTS]
        and policy["price_columns"] == list(PRICE_COLUMNS)
        and policy["price_information_policy"] == "assumed_exogenous_known_ahead_tariff_v1"
        and policy["forecast_provider_independent"] is True
        and policy["historical_publication_availability"] == "NOT_VERIFIED"
        and policy["requires_explicit_assumption_acknowledgement"] is True
        and policy["new_offer_policy"] == "complete_delivery_end_lte_horizon"
        and policy["price_unit"] == "EUR/kWh"
        and policy["terminal_balancing_price"]
        == "existing SystemOperatorAgent rule on rolled accepted book; no new bid or clearing; fail if invalid"
        and policy["missing_price_policy"] == "raise; no current-price fallback or extrapolation"
        and policy["physical_execution_enabled"] is False,
        "Unsupported replay market/terminal policy",
    )
    return policy


def delivery_fits(issue_s: float, duration_s: int, lead_s: int) -> bool:
    require(all(math.isfinite(value) for value in (issue_s, duration_s, lead_s)), "Nonfinite product coordinates")
    require(duration_s > 0 and lead_s >= 0, "Invalid product duration or lead")
    return 0 <= issue_s < HORIZON_S and issue_s + lead_s + duration_s <= HORIZON_S


def product_cutoffs() -> list[dict]:
    return [
        {
            "duration_s": duration,
            "lead_s": lead,
            "last_eligible_issue_s": ((HORIZON_S - duration - lead) // duration) * duration,
            "first_ineligible_scheduled_issue_s": ((HORIZON_S - duration - lead) // duration + 1) * duration,
        }
        for duration, lead in PRODUCTS
    ]


class ReplayPriceWindow:
    """Only one archived tariff column, never a demand frame or an Oracle interface."""

    def __init__(self, values: pd.Series, signal: str, contract: ReplayMarketContract, reader: str):
        require(signal in PRICE_COLUMNS, "Signal is not an approved external tariff")
        require(
            values.index.tolist() == list(range(0, HORIZON_S, 60)) and np.isfinite(values.to_numpy(dtype=float)).all(),
            "Incomplete/nonfinite archived price schedule",
        )
        self._values = values.rename("value").copy(deep=True)
        self.signal, self.contract, self.reader = signal, contract, reader

    def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
        issue = self.contract.issue_s
        require(
            issue is not None
            and start_time >= issue
            and 0 <= start_time < end_time <= HORIZON_S
            and all(math.isfinite(v) and v % 60 == 0 for v in (start_time, end_time)),
            "Price request exceeds acknowledged finite replay schedule",
        )
        require((start_time, end_time) in self.contract.current_windows, "Price lookup has no eligible product offer")
        result = self._values.loc[(self._values.index >= start_time) & (self._values.index < end_time)]
        require(len(result) == (end_time - start_time) / 60, "Missing complete price window; no fallback")
        self.contract.price_reads.append(
            {
                "reader": self.reader,
                "signal": self.signal,
                "issue_s": issue,
                "start_s": start_time,
                "end_s": end_time,
                "samples": len(result),
                "unit": "EUR/kWh",
                "publication_time": None,
                "availability": "ASSUMED_EXOGENOUS_NOT_HISTORICALLY_VERIFIED",
            }
        )
        return result.to_frame().copy(deep=True)


class ReplayMarketContract:
    def __init__(self, dataset: ReplayDataset, *, acknowledge_assumed_schedule: bool = False):
        self.policy = load_policy()
        require(
            acknowledge_assumed_schedule,
            "Unknown historical price availability: explicitly acknowledge assumed schedule",
        )
        self.issue_s: int | None = None
        self.current_windows: set[tuple[float, float]] = set()
        self.decisions: list[int] = []
        self.offers: list[dict] = []
        self.price_reads: list[dict] = []
        self.finalized = False
        expected = next(
            r["data_sha256"] for r in dataset.provenance["scenarios"] if r["scenario_id"] == dataset.scenario
        )
        require(builder.sha256(dataset.path) == expected, "Frozen replay data changed before price projection")
        # Reuse the ordinary parser and numeric precision; project tariff columns only.
        self._prices = {
            signal: DynamicObject(str(dataset.path), "unused", signal).df["value"].copy(deep=True)
            for signal in PRICE_COLUMNS
        }
        require(builder.sha256(dataset.path) == expected, "Frozen replay data changed during price projection")
        self.metadata = {
            "policy": self.policy,
            "policy_sha256": builder.sha256(POLICY_PATH),
            "metric_inventory_sha256": builder.sha256(METRIC_PATH),
            "scenario": dataset.scenario,
            "variant": dataset.variant,
            "data_sha256": expected,
            "source_sha256": dataset.manifest["source"]["sha256"],
            "source_days_utc": dataset.manifest["scenarios"][dataset.scenario]["source_days_utc"],
            "publication_timestamps_present": False,
            "demand_information": "SEPARATE_VALIDATION_REQUIRED; not exposed or certified by this price adapter",
            "forecast_variant_specific_rules": False,
            "assumption_acknowledged": True,
        }

    def before_decision(self, issue_s: float) -> None:
        require(
            not self.finalized and (not self.decisions or issue_s >= self.decisions[-1]),
            "Finalized or rewound replay market clock",
        )
        require(
            math.isfinite(issue_s) and issue_s % 180 == 0 and 0 <= issue_s < HORIZON_S,
            "No post-terminal, negative or off-grid control action",
        )
        self.issue_s = int(issue_s)
        self.current_windows.clear()
        self.decisions.append(self.issue_s)

    def allow_offer(self, issue_s: float, duration_s: int, lead_s: int) -> bool:
        require(issue_s == self.issue_s and (duration_s, lead_s) in PRODUCTS, "Unrecognized product/decision identity")
        scheduled = issue_s % duration_s == 0
        eligible = scheduled and delivery_fits(issue_s, duration_s, lead_s)
        start, end = issue_s + lead_s, issue_s + lead_s + duration_s
        reason = "complete_delivery" if eligible else "off_schedule" if not scheduled else "delivery_exceeds_horizon"
        self.offers.append(
            {
                "issue_s": issue_s,
                "duration_s": duration_s,
                "lead_s": lead_s,
                "delivery_start_s": start,
                "delivery_end_s": end,
                "eligible": eligible,
                "classification": "eligible_new_offer" if eligible else "rejected_new_offer",
                "reason": reason,
                "accepted_commitments_cancelled": False,
            }
        )
        if eligible:
            self.current_windows.add((start, end))
        return eligible

    def price_reader(self, signal: str, reader: str) -> ReplayPriceWindow:
        require(signal in PRICE_COLUMNS, "Signal is not an approved external tariff")
        return ReplayPriceWindow(self._prices[signal], signal, self, reader)

    def save(self, directory: Path) -> None:
        with (directory / "market_terminal_contract.json").open("x", encoding="utf-8") as stream:
            json.dump(self.metadata, stream, indent=2, allow_nan=False)
        pd.DataFrame(self.offers).to_csv(directory / "product_eligibility.csv", index=False, mode="x")
        pd.DataFrame(self.price_reads).to_csv(directory / "price_access.csv", index=False, mode="x")


def bind_market_contract(controller, dataset: ReplayDataset, *, acknowledge_assumed_schedule: bool = False):
    require(
        controller.time == 0 and not hasattr(controller, "market_episode_contract"),
        "Replay market contract must bind once before the first decision",
    )
    require(
        {(p, lead) for p, leads in controller.products.items() for lead in leads} == set(PRODUCTS),
        "Existing MBC product definitions changed",
    )
    require(
        controller.sampling_time == 180 and controller.min_product == 900, "Replay market/controller interval changed"
    )
    contract = ReplayMarketContract(dataset, acknowledge_assumed_schedule=acknowledge_assumed_schedule)
    for name, trader in controller.traders.items():
        if isinstance(trader, ConverterAgent):
            require(trader._constant_prices is None, "Replay schedule cannot silently replace constant price economics")
            trader._electricity_price_forecast = contract.price_reader(PRICE_COLUMNS[0], name)
            trader._fuel_price_forecast = contract.price_reader(PRICE_COLUMNS[1], name)
            trader._feed_in_tariff_forecast = contract.price_reader(PRICE_COLUMNS[2], name)
        elif isinstance(trader, HeatPumpAgent):
            trader._electricity_price_forecast = contract.price_reader(PRICE_COLUMNS[0], name)
    controller.market_episode_contract = contract
    contract.metadata["consumer_provider_ids_at_binding"] = {
        name: getattr(trader, "demand_forecast_provider_id", None)
        for name, trader in controller.traders.items()
        if trader.type == "consumer"
    }
    return contract


def offline_audit(
    dataset: ReplayDataset, *, acknowledge_assumed_schedule: bool = False
) -> tuple[dict, ReplayMarketContract]:
    contract = ReplayMarketContract(dataset, acknowledge_assumed_schedule=acknowledge_assumed_schedule)
    readers = [contract.price_reader(signal, "offline_price_window_audit") for signal in PRICE_COLUMNS]
    for instant in range(0, HORIZON_S, 180):
        contract.before_decision(instant)
        for duration, lead in PRODUCTS:
            if instant % duration == 0 and contract.allow_offer(instant, duration, lead):
                for reader in readers:
                    reader.get_values(instant + lead, instant + lead + duration)
    return {
        "mode": "NONPHYSICAL_CONTRACT_CHECK",
        "simulation_executed": False,
        "scheduled_control_transitions": len(contract.decisions),
        "extra_terminal_action": False,
        "eligible_products": sum(row["eligible"] for row in contract.offers),
        "rejected_new_products": sum(not row["eligible"] for row in contract.offers),
        "cutoffs": product_cutoffs(),
        "price_windows_verified": len(contract.price_reads),
        "benchmark_status": "BLOCKED",
        "remaining": [
            "real-controller terminal settlement validation (this audit only checks price windows)",
            "separately authorized 168-h physical executor and operating-quality criteria",
        ],
        "not_verified": "physical dynamics, deliveries or actual full-week financial settlement",
    }, contract


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=("S1", "S2", "S3"), required=True)
    parser.add_argument("--variant", choices=("ORIGINAL", "CORRECTED_AMBIENT"), default="ORIGINAL")
    parser.add_argument("--acknowledge-assumed-price-schedule", action="store_true")
    parser.add_argument("--save-report", action="store_true", help="New ignored offline-audit output only, no FMU")
    args = parser.parse_args(argv)
    dataset = load_replay_dataset(args.scenario, args.variant)
    try:
        report, contract = offline_audit(dataset, acknowledge_assumed_schedule=args.acknowledge_assumed_price_schedule)
    except ValueError as error:
        print(f"Market contract BLOCKED: {error}")  # noqa: T201
        return 2
    if args.save_report:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        directory = (
            HEATING_NETWORKS_ROOT / "results/replay_contract_checks" / f"{args.scenario}_{stamp}_{uuid4().hex[:8]}"
        )
        directory.mkdir(parents=True, exist_ok=False)
        contract.save(directory)
        with (directory / "offline_audit.json").open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2)
        report["output_directory"] = str(directory)
    print(json.dumps(report, indent=2))  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
