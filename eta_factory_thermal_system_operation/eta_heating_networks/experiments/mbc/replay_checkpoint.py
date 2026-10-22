"""Read-only market checkpoint for an intermediate physical prefix of the frozen week."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import require
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract import HORIZON_S


def save_market_checkpoint(controller, directory: Path, endpoint_s: int) -> dict:
    """Persist already billed records and pending books; never roll, bill, clear or finalize."""
    contract = controller.market_episode_contract
    require(
        0 < endpoint_s < HORIZON_S
        and endpoint_s % 900 == 0
        and controller.time == endpoint_s
        and not contract.finalized
        and contract.decisions == list(range(0, endpoint_s, 180)),
        "Incomplete or final-week execution is not an intermediate checkpoint",
    )
    targets = ("market_checkpoint.json", "market_terminal_contract.json", "product_eligibility.csv", "price_access.csv")
    require(not any((directory / name).exists() for name in targets), "Checkpoint destination already exists")
    require(controller._bidding_log_file is not None, "Checkpoint requires the existing bidding log")
    controller._bidding_log_file.flush()
    logged = pd.read_csv(controller._bidding_log_path)
    require(logged.record_type.eq("clearing").all(), "Intermediate checkpoint must not contain terminal transactions")
    # The endpoint observation has not entered the next normal control/clearing cycle.
    expected = list(range(900, endpoint_s, 900))
    markets = {}
    books = {}
    for name, trader in controller.traders.items():
        require(trader.observations[-1]["time"] == endpoint_s - 180, "Unexpected last accounted physical observation")
        books[name] = {
            "markets": trader.agent_config["base_config"]["connections_markets"],
            "settled_records": trader.trading_table_longtime,
            "pending_book": trader.trading_table,
            "last_observation": trader.observations[-1],
        }
    for market in controller.markets:
        settled = logged.loc[logged.market_id.eq(market) & logged.settlement_status.eq("completed")]
        require(settled.settlement_end_s.tolist() == expected, f"Missing or duplicate normal settlement: {market}")
        for name, trader in controller.traders.items():
            if market not in books[name]["markets"]:
                continue
            records = [row for row in trader.trading_table_longtime if row["time"] > 0]
            require([row["time"] for row in records] == expected, f"Incomplete normal ledger: {name}/{market}")
            if trader.type != "system_operator":
                keys = (f"balancing_energy_{market}", f"cost_balancing_energy_{market}")
                require(
                    all(key in row and math.isfinite(float(row[key])) for row in records for key in keys),
                    f"Unpriced completed interval: {name}/{market}",
                )
        markets[market] = {
            "completed_settlement_periods": len(expected),
            "last_priced_settlement_end_s": expected[-1] if expected else 0,
            "physically_completed_periods": endpoint_s // 900,
            "awaiting_normal_settlement_interval_s": [endpoint_s - 900, endpoint_s],
        }
    receipt = {
        "status": "PARTIAL_WEEK_CHECKPOINT",
        "physical_stop_s": endpoint_s,
        "economic_horizon_s": HORIZON_S,
        "market_policy_id": contract.policy["contract_id"],
        "week_finalized": False,
        "terminal_settlement_performed": False,
        "extra_control_decision": False,
        "accepted_commitments_cancelled": False,
        "last_accounted_observation_s": endpoint_s - 180,
        "final_observation_not_yet_in_ledger_s": endpoint_s,
        "pending_book_slot_zero_interval_s": [endpoint_s - 900, endpoint_s],
        "pending_book_slot_duration_s": 900,
        "controller_control_step": controller.control_step,
        "controller_trading_step": controller.trading_step,
        "markets": markets,
        "traders": books,
        "limitation": "Accounting checkpoint, not a native FMU restart state. Final physical observation is separate; "
        "the next normal control cycle would finish its accounting and price settlement. No price is invented here.",
    }
    # Serialize before publishing any artifact, so unsupported/nonfinite ledger values fail closed.
    payload = json.dumps(receipt, indent=2, allow_nan=False)
    contract.save(directory)
    with (directory / "market_checkpoint.json").open("x", encoding="utf-8") as stream:
        stream.write(payload)
    return receipt
