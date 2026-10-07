from __future__ import annotations

from copy import deepcopy

import pytest

from eta_factory_thermal_system_operation.utils.mbc_utils.base.messages import order_msg
from eta_factory_thermal_system_operation.utils.mbc_utils.models.market_models import (
    double_auction,
    double_auction_uniform_pricing,
)


def test_double_auction_empty_order_book():
    result = double_auction({"model_inputs": {"order_book": [], "market_id": "HNHT"}, "model_parameters": {}})
    assert result == []


@pytest.mark.parametrize("clearing", [double_auction, double_auction_uniform_pricing])
@pytest.mark.parametrize("marginal_side", ["buy", "sell"])
@pytest.mark.parametrize(
    ("available_quantity", "minimum_ratio", "expected_quantity"),
    [(0.004409, 1.0, 0.0), (4.0, 0.5, 0.0), (5.0, 0.5, 5.0), (6.0, 0.5, 6.0), (10.0, 1.0, 10.0), (4.0, 0.0, 4.0)],
)
def test_double_auction_enforces_marginal_minimum_acceptance(
    clearing, marginal_side, available_quantity, minimum_ratio, expected_quantity
):
    buy_quantity = 10.0 if marginal_side == "buy" else available_quantity
    sell_quantity = 10.0 if marginal_side == "sell" else available_quantity
    book = [
        order_msg(
            "buyer", "HNHT", "buy", 900, 0, buy_quantity, 0.2, minimum_ratio if marginal_side == "buy" else 0.0, None
        ),
        order_msg(
            "seller",
            "HNHT",
            "sell",
            900,
            0,
            sell_quantity,
            0.1,
            minimum_ratio if marginal_side == "sell" else 0.0,
            None,
        ),
    ]
    original_book = deepcopy(book)

    trades = clearing({"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}})

    assert book == original_book
    for side in ("buy", "sell"):
        assert sum(trade["quantity"] for trade in trades if trade["trade_type"] == side) == pytest.approx(
            expected_quantity
        )
    if expected_quantity == 0:
        assert trades == []
    else:
        assert len(trades) == 2
        assert all(trade["price"] == pytest.approx(0.15) for trade in trades)


@pytest.mark.parametrize("clearing", [double_auction, double_auction_uniform_pricing])
@pytest.mark.parametrize("marginal_side", ["buy", "sell"])
def test_double_auction_reclears_after_rejecting_marginal_order(clearing, marginal_side):
    if marginal_side == "sell":
        book = [
            order_msg("buyer", "HNHT", "buy", 900, 0, 4.0, 0.3, 0.0, None),
            order_msg("invalid", "HNHT", "sell", 900, 0, 10.0, 0.1, 0.5, None),
            order_msg("valid", "HNHT", "sell", 900, 0, 4.0, 0.2, 1.0, None),
        ]
    else:
        book = [
            order_msg("invalid", "HNHT", "buy", 900, 0, 10.0, 0.3, 0.5, None),
            order_msg("valid", "HNHT", "buy", 900, 0, 4.0, 0.2, 1.0, None),
            order_msg("seller", "HNHT", "sell", 900, 0, 4.0, 0.1, 0.0, None),
        ]

    trades = clearing({"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}})

    assert len(trades) == 2
    assert "invalid" not in {trade["reciever_id"] for trade in trades}
    assert "valid" in {trade["reciever_id"] for trade in trades}
    assert all(trade["quantity"] == 4.0 for trade in trades)


@pytest.mark.parametrize("clearing", [double_auction, double_auction_uniform_pricing])
@pytest.mark.parametrize("marginal_side", ["buy", "sell"])
def test_double_auction_reclearing_preserves_valid_prefix(clearing, marginal_side):
    if marginal_side == "sell":
        book = [
            order_msg("buyer", "HNHT", "buy", 900, 0, 6.0, 0.3, 0.0, None),
            order_msg("valid", "HNHT", "sell", 900, 0, 2.0, 0.1, 1.0, None),
            order_msg("invalid", "HNHT", "sell", 900, 0, 10.0, 0.2, 0.5, None),
        ]
    else:
        book = [
            order_msg("valid", "HNHT", "buy", 900, 0, 2.0, 0.3, 1.0, None),
            order_msg("invalid", "HNHT", "buy", 900, 0, 10.0, 0.2, 0.5, None),
            order_msg("seller", "HNHT", "sell", 900, 0, 6.0, 0.1, 0.0, None),
        ]

    trades = clearing({"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}})

    assert len(trades) == 2
    assert "invalid" not in {trade["reciever_id"] for trade in trades}
    assert all(trade["quantity"] == 2.0 for trade in trades)


def test_double_auction_no_overlap_returns_empty():
    book = [
        order_msg("buyer", "HNHT", "buy", 900, 0, 5.0, 0.05, 0, None),
        order_msg("seller", "HNHT", "sell", 900, 0, 5.0, 0.20, 0, None),
    ]
    result = double_auction({"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}})
    assert result == []


def test_double_auction_uniform_price_single_price():
    book = [
        order_msg("buyer", "HNHT", "buy", 900, 0, 5.0, 0.25, 0, None),
        order_msg("seller", "HNHT", "sell", 900, 0, 5.0, 0.10, 0, None),
    ]
    trades = double_auction_uniform_pricing(
        {"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}}
    )
    assert len(trades) > 0
    prices = {t["price"] for t in trades}
    assert len(prices) == 1


def test_double_auction_buy_quantity_equals_sell_quantity():
    book = [
        order_msg("b1", "HNHT", "buy", 900, 0, 10.0, 0.25, 0, None),
        order_msg("s1", "HNHT", "sell", 900, 0, 7.0, 0.10, 0, None),
    ]
    trades = double_auction_uniform_pricing(
        {"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}}
    )
    buy_qty = sum(t["quantity"] for t in trades if t["trade_type"] == "buy")
    sell_qty = sum(t["quantity"] for t in trades if t["trade_type"] == "sell")
    assert abs(buy_qty - sell_qty) < 1e-9


def test_product_horizon_split_math():
    trading_time = 900
    product_type = 3600
    lead_time = 3600
    min_horizon = int(lead_time / trading_time)
    max_horizon = int((lead_time + product_type) / trading_time)
    assert min_horizon == 4
    assert max_horizon == 8
    quantity = 20.0
    per_slot = quantity / (max_horizon - min_horizon)
    assert per_slot == 5.0


def test_double_auction_one_large_buy_many_small_sells_clears_with_strict_min_acceptance():
    """
    Reproduces scenario: one large buy, multiple small sells with min_acceptance_ratio 1.
    Without the fix, the min_acceptance_ratio loop would remove all sells and return no trades.
    Asserts clearing returns trades and total_cleared_qty > 0.
    """
    book = [
        order_msg("consumer", "HNHT", "buy", 900, 0, 300.0, 0.2, 0.0, None),
        order_msg("s1", "HNHT", "sell", 900, 0, 5.0, 0.2, 1.0, None),
        order_msg("s2", "HNHT", "sell", 900, 0, 5.0, 0.2, 1.0, None),
        order_msg("s3", "HNHT", "sell", 900, 0, 5.0, 0.2, 1.0, None),
    ]
    trades = double_auction_uniform_pricing(
        {"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}}
    )
    assert len(trades) > 0, "Market must clear when one large buy matches many small sells (min_acceptance_ratio fix)"
    total_cleared = sum(t["quantity"] for t in trades if t["trade_type"] == "buy")
    assert total_cleared > 0
    assert total_cleared == 15.0, "Should clear all three sell orders (5+5+5)"


def test_double_auction_rejects_tiny_partial_sell_below_strict_minimum():
    book = [
        order_msg("consumer", "HNHT", "buy", 900, 0, 0.004409, 0.2, 0.0, None),
        order_msg("chp", "HNHT", "sell", 900, 0, 6.0, 0.1, 1.0, None),
    ]

    trades = double_auction({"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}})

    assert trades == []


def test_double_auction_accepts_partial_sell_at_or_above_minimum():
    book = [
        order_msg("consumer", "HNHT", "buy", 900, 0, 6.0, 0.2, 0.0, None),
        order_msg("seller", "HNHT", "sell", 900, 0, 10.0, 0.1, 0.5, None),
    ]

    trades = double_auction({"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}})

    assert sum(trade["quantity"] for trade in trades if trade["trade_type"] == "buy") == 6.0


def test_double_auction_rejects_partial_sell_below_minimum():
    book = [
        order_msg("consumer", "HNHT", "buy", 900, 0, 4.0, 0.2, 0.0, None),
        order_msg("seller", "HNHT", "sell", 900, 0, 10.0, 0.1, 0.5, None),
    ]

    trades = double_auction({"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}})

    assert trades == []


def test_double_auction_rejects_partial_buy_below_minimum():
    book = [
        order_msg("buyer", "HNHT", "buy", 900, 0, 10.0, 0.2, 0.5, None),
        order_msg("seller", "HNHT", "sell", 900, 0, 4.0, 0.1, 0.0, None),
    ]

    trades = double_auction({"model_inputs": {"order_book": book, "market_id": "HNHT"}, "model_parameters": {}})

    assert trades == []
