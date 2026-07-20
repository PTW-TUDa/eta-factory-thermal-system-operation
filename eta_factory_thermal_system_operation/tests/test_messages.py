from __future__ import annotations

import uuid

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.base.messages import (
    balancing_energy_msg,
    order_msg,
    trade_msg,
)


def test_order_msg_has_required_fields():
    msg = order_msg(
        sender_id="CHP1",
        reciever_id="HNHT",
        order_type="sell",
        product_type=900,
        product_lead_time=0,
        quantity=5.0,
        price=0.1,
        min_acceptance_ratio=0.5,
        coupled_order=None,
    )
    assert msg["type"] == "order_msg"
    assert msg["sender_id"] == "CHP1"
    assert msg["quantity"] == 5.0
    assert isinstance(msg["id"], uuid.UUID)


def test_order_msg_auto_generates_uuid():
    msg1 = order_msg("A", "B", "sell", 900, 0, 1.0, 0.1, 0.5, None)
    msg2 = order_msg("A", "B", "sell", 900, 0, 1.0, 0.1, 0.5, None)
    assert msg1["id"] != msg2["id"]


def test_order_msg_accepts_explicit_id():
    uid = uuid.uuid4()
    msg = order_msg("A", "B", "sell", 900, 0, 1.0, 0.1, 0.5, None, id=uid)
    assert msg["id"] == uid


def test_order_msg_casts_to_float():
    msg = order_msg("A", "B", "sell", 900, 0, 5, 1, 0, None)
    assert isinstance(msg["quantity"], float)
    assert isinstance(msg["price"], float)
    assert isinstance(msg["min_acceptance_ratio"], float)


def test_trade_msg_has_required_fields():
    msg = trade_msg("HNHT", "CHP1", 900, 0, "sell", 3.0, 0.15)
    assert msg["type"] == "trade_msg"
    assert msg["trade_type"] == "sell"
    assert isinstance(msg["quantity"], float)


def test_balancing_energy_msg_has_required_fields():
    msg = balancing_energy_msg("BufferStorage", "CHP1", "HNHT", 0.5, -0.2)
    assert msg["type"] == "balancing_energy_msg"
    assert msg["system_id"] == "HNHT"
    assert isinstance(msg["price_pos"], float)
    assert isinstance(msg["price_neg"], float)
