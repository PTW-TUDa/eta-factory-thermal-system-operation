from __future__ import annotations

from copy import deepcopy
from typing import Any

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.base.messages import trade_msg


def _double_auction_clearing(
    market_id: str, buys: dict[str, dict[str, Any]], sells: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    trades: list[dict[str, Any]] = []
    for sell_id, sell in sells.copy().items():
        if sell_id not in sells:
            continue
        break_loop = False
        for buy_id, buy in buys.copy().items():
            if buy_id not in buys:
                continue
            if buy["price"] < sell["price"]:
                break
            if buy["rest_quantity"] <= sell["rest_quantity"]:
                clearing_qty = buy["rest_quantity"]
                clearing_price = (buy["price"] + sell["price"]) / 2
                buy["rest_quantity"] -= clearing_qty
                sell["rest_quantity"] -= clearing_qty
                coupled = buy["coupled_order"]
                if coupled:
                    for order in coupled:
                        buys.pop(order, None)
                del buys[buy_id]
            else:
                clearing_qty = sell["rest_quantity"]
                clearing_price = (buy["price"] + sell["price"]) / 2
                buy["rest_quantity"] -= clearing_qty
                sell["rest_quantity"] -= clearing_qty
                coupled = sell["coupled_order"]
                if coupled:
                    for order in coupled:
                        sells.pop(order, None)
                del sells[sell_id]
                break_loop = True
            trades.append(
                trade_msg(
                    sender_id=market_id,
                    reciever_id=buy["sender_id"],
                    trade_type="buy",
                    product_type=buy["product_type"],
                    product_lead_time=buy["product_lead_time"],
                    quantity=clearing_qty,
                    price=clearing_price,
                )
            )
            trades.append(
                trade_msg(
                    sender_id=market_id,
                    reciever_id=sell["sender_id"],
                    trade_type="sell",
                    product_type=sell["product_type"],
                    product_lead_time=sell["product_lead_time"],
                    quantity=clearing_qty,
                    price=clearing_price,
                )
            )
            if break_loop:
                break
    return trades


def double_auction(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    market_id = parameters["model_inputs"]["market_id"]
    order_book = pd.DataFrame(parameters["model_inputs"]["order_book"])
    if order_book.empty:
        return []
    buys = order_book[order_book["order_type"] == "buy"]
    sells = order_book[order_book["order_type"] == "sell"]
    if buys.empty or sells.empty:
        return []
    buys = buys.sort_values(by=["price"], ascending=False, ignore_index=True).set_index("id", drop=False)
    sells = sells.sort_values(by=["price"], ascending=True, ignore_index=True).set_index("id", drop=False)
    buys["rest_quantity"] = buys["quantity"]
    sells["rest_quantity"] = sells["quantity"]
    buys_stored = buys.to_dict("index")
    sells_stored = sells.to_dict("index")
    while buys_stored or sells_stored:
        buys_run = deepcopy(buys_stored)
        sells_run = deepcopy(sells_stored)
        trades = _double_auction_clearing(market_id=market_id, buys=buys_run, sells=sells_run)
        sells_accepted = False
        buys_accepted = False
        try:
            last_sell = next(iter(sells_run.values()))
            ratio = 1 - last_sell["rest_quantity"] / last_sell["quantity"]
            if ratio >= last_sell["min_acceptance_ratio"] or ratio == 0:
                sells_accepted = True
            else:
                del sells_stored[last_sell["id"]]
                if len(trades) > 0 and len(sells_stored) == 0:
                    return trades
        except (IndexError, StopIteration):
            sells_accepted = True
        try:
            last_buy = next(iter(buys_run.values()))
            ratio = 1 - last_buy["rest_quantity"] / last_buy["quantity"]
            if ratio >= last_buy["min_acceptance_ratio"] or ratio == 0:
                buys_accepted = True
            else:
                del buys_stored[last_buy["id"]]
                if len(trades) > 0 and len(buys_stored) == 0:
                    return trades
        except (IndexError, StopIteration):
            buys_accepted = True
        if sells_accepted and buys_accepted:
            return trades
    return []


def double_auction_uniform_pricing(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    trades = double_auction(parameters)
    if not trades:
        return []
    uniform_price = trades[-1]["price"]
    for trade in trades:
        trade["price"] = uniform_price
    return trades
