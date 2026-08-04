from __future__ import annotations

from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.base.base_agent import BaseAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.market_models import (
    double_auction_uniform_pricing,
)


class MarketAgent(BaseAgent):
    def setup_agent(self) -> None:
        self.order_books: dict[int, dict[int, list[dict[str, Any]]]] = {
            ptype: {lead_time: [] for lead_time in lead_times} for ptype, lead_times in self.products.items()
        }

    def process_msg(self, msg: dict[str, Any]) -> None:
        if msg["type"] == "order_msg" and msg["quantity"] != 0:
            self.order_books[msg["product_type"]][msg["product_lead_time"]].append(msg)

    def clear(self, product: dict[str, int], experiment_time: float) -> list[dict[str, Any]]:
        order_book = self.order_books[product["product_type"]][product["lead_time"]]
        # Order book summary before clearing (for bidding analysis)
        total_buy_qty = sum(o["quantity"] for o in order_book if o["order_type"] == "buy")
        total_sell_qty = sum(o["quantity"] for o in order_book if o["order_type"] == "sell")
        n_buy_orders = sum(1 for o in order_book if o["order_type"] == "buy")
        n_sell_orders = sum(1 for o in order_book if o["order_type"] == "sell")
        buy_by_sender: dict[str, float] = {}
        sell_by_sender: dict[str, float] = {}
        buy_prices = [o["price"] for o in order_book if o["order_type"] == "buy"]
        sell_prices = [o["price"] for o in order_book if o["order_type"] == "sell"]
        max_buy_price = max(buy_prices) if buy_prices else None
        min_sell_price = min(sell_prices) if sell_prices else None
        for o in order_book:
            sid = o["sender_id"]
            if o["order_type"] == "buy":
                if sid not in buy_by_sender:
                    buy_by_sender[sid] = 0.0
                buy_by_sender[sid] += o["quantity"]
            else:
                if sid not in sell_by_sender:
                    sell_by_sender[sid] = 0.0
                sell_by_sender[sid] += o["quantity"]

        pricing_cfg = self.agent_config["pricing_config"]
        if "model_parameters" not in pricing_cfg:
            raise KeyError("pricing_config must include model_parameters")
        trades = double_auction_uniform_pricing(
            {
                "model_parameters": pricing_cfg["model_parameters"],
                "model_inputs": {"order_book": order_book, "market_id": self.name},
            }
        )
        self.order_books[product["product_type"]][product["lead_time"]].clear()

        buy_trades = [t for t in trades if t["trade_type"] == "buy"]
        quantities = np.array([t["quantity"] for t in buy_trades], dtype=np.float64)
        prices = np.array([t["price"] for t in buy_trades], dtype=np.float64)
        total_qty = float(np.sum(quantities))
        mean_price = float(np.sum(prices * quantities) / total_qty) if total_qty > 0 else None

        cleared_by_seller: dict[str, float] = {}
        cleared_by_buyer: dict[str, float] = {}
        for t in trades:
            rid = t["reciever_id"]
            q = t["quantity"]
            if t["trade_type"] == "sell":
                if rid not in cleared_by_seller:
                    cleared_by_seller[rid] = 0.0
                cleared_by_seller[rid] += q
            else:
                if rid not in cleared_by_buyer:
                    cleared_by_buyer[rid] = 0.0
                cleared_by_buyer[rid] += q

        self.trading_table_longtime.append(
            {
                "time": experiment_time,
                "product": product,
                "product_type": product["product_type"],
                "lead_time": product["lead_time"],
                "quantity": total_qty,
                "price": mean_price,
                "total_buy_qty": total_buy_qty,
                "total_sell_qty": total_sell_qty,
                "n_buy_orders": n_buy_orders,
                "n_sell_orders": n_sell_orders,
                "clearing_price": mean_price,
                "total_cleared_qty": total_qty,
                "cleared_by_seller": cleared_by_seller,
                "cleared_by_buyer": cleared_by_buyer,
                "buy_by_sender": buy_by_sender,
                "sell_by_sender": sell_by_sender,
                "max_buy_price": max_buy_price,
                "min_sell_price": min_sell_price,
            }
        )
        return trades
