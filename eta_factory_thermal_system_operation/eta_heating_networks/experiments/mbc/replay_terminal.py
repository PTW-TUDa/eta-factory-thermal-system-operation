"""Exactly-once replay closure through existing trader and System Operator methods."""

from __future__ import annotations

import hashlib
import json
import math
from copy import copy, deepcopy
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import require
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract import HORIZON_S


def _ledger_copy(trader):
    staged = copy(trader)
    staged.observations = list(trader.observations)
    staged.trading_table = [dict(row) for row in trader.trading_table]
    staged.trading_table_longtime = [dict(row) for row in trader.trading_table_longtime]
    return staged


def _pending(traders, *, rolled: bool) -> list[dict]:
    outstanding = []
    for name, trader in traders.items():
        keys = {"cleared_energy_pos", "cleared_energy_neg"} | {
            f"{product}_{market}"
            for product in trader.products
            for market in trader.agent_config["base_config"]["connections_markets"]
        }
        for offset, record in enumerate(trader.trading_table):
            if not rolled and offset == 0:
                continue
            require(all(math.isfinite(float(record[key])) for key in keys), "Nonfinite pending accepted commitment")
            if any(float(record[key]) != 0 for key in keys):
                outstanding.append(
                    {
                        "agent": name,
                        "delivery_start_s": HORIZON_S + (offset if rolled else offset - 1) * 900,
                        "record": dict(record),
                    }
                )
    return outstanding


def _operator_messages(traders, markets) -> list[dict]:
    messages = []
    for market in markets:
        operators = [
            trader
            for trader in traders.values()
            if trader.type == "system_operator"
            and trader.agent_config["base_config"]["connections_markets"] == [market]
        ]
        require(len(operators) == 1, f"Missing unique System Operator for {market}")
        operator = operators[0]
        # No new auction: the existing function reads only the rolled accepted book and fixed limit.
        require(
            all(math.isfinite(float(operator.trading_table[0][key])) for key in ("price_pos", "price_neg"))
            and math.isfinite(float(operator.experiment_config["positive_market_limit"])),
            f"Missing valid existing balancing-price inputs for {market}",
        )
        rates = operator.return_balancing_energy_price()
        expected = {
            name
            for name, trader in traders.items()
            if trader.type != "system_operator" and market in trader.agent_config["base_config"]["connections_markets"]
        }
        require(
            len(rates) == len(expected)
            and {msg["reciever_id"] for msg in rates} == expected
            and all(
                msg["system_id"] == market
                and msg["sender_id"] == operator.name
                and msg["type"] == "balancing_energy_msg"
                and all(math.isfinite(float(msg[key])) for key in ("price_pos", "price_neg"))
                for msg in rates
            ),
            f"Missing valid existing balancing messages for {market}",
        )
        messages.extend(rates)
    return messages


def _verify_billed(traders, messages) -> None:
    for msg in messages:
        trader = traders[msg["reciever_id"]]
        record = trader.trading_table_longtime[-1]
        suffix = msg["system_id"]
        keys = (f"balancing_energy_{suffix}", f"cost_balancing_energy_{suffix}")
        require(
            all(key in record and math.isfinite(float(record[key])) for key in keys),
            f"Incomplete terminal billing for {trader.name}/{suffix}",
        )
        checked = _ledger_copy(trader)
        checked._billing(msg)  # Do not repeat StorageAgent.process_msg acquisition-cost updates.
        require(
            all(checked.trading_table_longtime[-1][key] == record[key] for key in keys),
            f"Terminal billing differs from existing rule for {trader.name}/{suffix}",
        )


def _network_receipts(controller, traders) -> dict:
    receipts = {}
    for market in controller.markets:
        connected = {
            name: trader
            for name, trader in traders.items()
            if market in trader.agent_config["base_config"]["connections_markets"]
        }
        records = {name: trader.trading_table_longtime[-1] for name, trader in connected.items()}
        quantities = [
            controller._market_interval_quantities(connected[name], record, market) for name, record in records.items()
        ]
        buy, sell = sum(float(q[1]) for q in quantities), sum(float(q[0]) for q in quantities)
        require(math.isclose(buy, sell, abs_tol=1e-8, rel_tol=1e-12), f"Unbalanced accepted terminal trades: {market}")
        coverage = []
        for trader in connected.values():
            rows = [row for row in trader.trading_table_longtime if row["time"] > 0]
            complete = all(
                row["time"] == (index + 1) * 900
                and (
                    trader.type == "system_operator"
                    or all(
                        key in row and math.isfinite(float(row[key]))
                        for key in (f"balancing_energy_{market}", f"cost_balancing_energy_{market}")
                    )
                )
                for index, row in enumerate(rows)
            )
            coverage.append(complete and len(rows) == 672)
        receipts[market] = {
            "status": "COMPLETE" if all(coverage) else "BLOCKED_EARLIER_ACCOUNTING_GAP",
            "completed_900s_periods": 672 if all(coverage) else None,
            "terminal_interval_s": [603900, 604800],
            "terminal_cleared_buy_kwh": buy,
            "terminal_cleared_sell_kwh": sell,
            "terminal_records": records,
            "supported_products_s": list(controller.products),
            "supported_product_identities_s": [
                [product, lead] for product, leads in controller.products.items() for lead in leads
            ],
            "product_detail": "Unsigned product/network allocations and weighted unit prices retained; "
            "per-product BUY/SELL decomposition is not supported by the existing ledger",
            "operator_billing": "No SO self-billing in existing rules; not a balanced cash-transfer ledger",
        }
    return receipts


def _publish_settlement(controller, staged, *, rolled: bool) -> None:
    require(controller._bidding_log_path is not None, "Terminal settlement requires the existing market log")
    log_path = Path(controller._bidding_log_path)
    if controller._bidding_log_file is not None:
        controller._bidding_log_file.flush()
    existing = pd.read_csv(log_path) if log_path.is_file() else pd.DataFrame()
    terminal_rows = existing.loc[existing.time.eq(HORIZON_S)] if not existing.empty else pd.DataFrame()
    require(
        terminal_rows.empty
        or (
            rolled
            and len(terminal_rows) == 2
            and set(terminal_rows.market_id) == set(controller.markets)
            and terminal_rows.settlement_status.eq("completed").all()
        ),
        "Conflicting terminal market log; do not duplicate a reconstruction or settlement",
    )
    if not rolled:
        for name, trader in controller.traders.items():
            vars(trader).update(vars(staged[name]))
    if terminal_rows.empty:
        for market in controller.markets:
            controller._write_bidding_log_row(
                {
                    "market_id": market,
                    "time": HORIZON_S,
                    "scenario_time": HORIZON_S,
                    "product_type": controller.min_product,
                    "lead_time": 0,
                    "record_type": "terminal_settlement",
                    "settlement_status": "completed",
                    "settlement_records": {name: trader.trading_table_longtime[-1] for name, trader in staged.items()},
                }
            )


def finalize_replay_market(controller, episode: pd.DataFrame, directory: Path) -> dict:
    """Close once, without control_rules, trade, clear, set_actions or FMU calls."""
    contract = controller.market_episode_contract
    require(
        controller.time == HORIZON_S
        and controller.control_step == 0
        and len(episode) == 3361
        and not bool(episode.terminate_step.iloc[-1]),
        "Final physical state/complete episode missing; cannot settle terminal interval",
    )
    require(contract.decisions == list(range(0, HORIZON_S, 180)), "Missing, duplicate or extra terminal decisions")
    require(episode.index.tolist() == list(range(3361)), "Missing or unordered completed state-log rows")
    require(np.isfinite(episode.to_numpy(dtype=float)).all(), "Nonfinite or missing terminal episode measurements")
    state_digest = hashlib.sha256(
        json.dumps(list(episode.columns)).encode("utf-8") + episode.to_numpy(dtype="<f8").tobytes()
    ).hexdigest()
    receipt = getattr(contract, "terminal_receipt", None)
    if receipt is not None:
        require(receipt["terminal_interval_s"] == [603900, HORIZON_S], "Conflicting terminal settlement identity")
        require(receipt["numeric_state_log_sha256"] == state_digest, "Conflicting already-settled physical evidence")
        return deepcopy(receipt)
    require(not contract.finalized, "Terminal contract finalized without a settlement receipt")
    last_times = {trader.observations[-1]["time"] for trader in controller.traders.values() if trader.observations}
    require(
        all(trader.observations for trader in controller.traders.values())
        and last_times in ({HORIZON_S - 180}, {HORIZON_S}),
        "Incomplete last physical accounting interval",
    )
    rolled = last_times == {HORIZON_S}
    outstanding = _pending(controller.traders, rolled=rolled)
    report = {
        "endpoint_s": HORIZON_S,
        "terminal_interval_s": [603900, HORIZON_S],
        "settlement_id": "REVISION-A:603900:604800:HNHT+HNLT",
        "contract_id": contract.policy["contract_id"],
        "policy_sha256": contract.metadata["policy_sha256"],
        "numeric_state_log_sha256": state_digest,
        "evidence": "Accounting on supplied recorded observations; this receipt does not certify physical execution",
        "accepted_commitments_cancelled": False,
        "outstanding_post_terminal_commitments": outstanding,
        "extra_terminal_bid_or_action": False,
        "extra_physical_step": False,
        "price_rule": "SystemOperatorAgent.return_balancing_energy_price on rolled accepted book; no new clearing",
        "terminal_balancing_price": None,
        "markets": {market: {"status": "NOT_SETTLED"} for market in controller.markets},
    }
    staged = {name: _ledger_copy(trader) for name, trader in controller.traders.items()}
    if outstanding:
        report.update(status="BLOCKED_OUTSTANDING_ACCEPTED_COMMITMENTS", financial_status="BLOCKED")
    else:
        observation = controller._observation_to_dict(episode.iloc[-1].to_dict()) | {
            "time": float(HORIZON_S),
            "scenario_time": float(HORIZON_S),
        }
        if not rolled:
            for trader in staged.values():
                trader.get_state(observation, 0)
        require(
            all(trader.trading_table_longtime[-1]["time"] == HORIZON_S for trader in staged.values()),
            "Terminal observation has not archived the completed interval",
        )
        try:
            messages = _operator_messages(staged, controller.markets)
            if not rolled:
                for msg in messages:
                    staged[msg["reciever_id"]].process_msg(msg)
            _verify_billed(staged, messages)
            report["markets"] = _network_receipts(controller, staged)
            require(
                all(row["status"] == "COMPLETE" for row in report["markets"].values()),
                "Earlier completed accounting periods missing or unpriced",
            )
        except (KeyError, TypeError, ValueError) as error:
            report.update(status="BLOCKED_EXISTING_SETTLEMENT_RULE", financial_status="BLOCKED", blocker=str(error))
            for row in report["markets"].values():
                if row["status"] == "COMPLETE":
                    row.update(status="VALIDATED_NOT_PUBLISHED", completed_900s_periods=None)
        else:
            report.update(status="SETTLED", financial_status="COMPLETE_EXISTING_ACCOUNTING", already_settled=rolled)
            report["balancing_messages"] = messages
            report["terminal_balancing_price"] = {
                msg["system_id"]: {key: msg[key] for key in ("price_pos", "price_neg")} for msg in messages
            }

    require(not (directory / "terminal_market_audit.json").exists(), "Terminal receipt destination already exists")
    if report["status"] == "SETTLED":
        _publish_settlement(controller, staged, rolled=rolled)
    with (directory / "terminal_market_audit.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    contract.terminal_receipt = deepcopy(report)
    contract.finalized = True
    return deepcopy(report)
