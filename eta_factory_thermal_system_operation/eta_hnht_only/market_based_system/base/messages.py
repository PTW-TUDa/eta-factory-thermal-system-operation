from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class Product:
    product_type: int
    lead_time: int


def order_msg(
    sender_id: str,
    reciever_id: str,
    order_type: str,
    product_type: int,
    product_lead_time: int,
    quantity: float,
    price: float,
    min_acceptance_ratio: float,
    coupled_order: list[uuid.UUID] | None,
    id: uuid.UUID | None = None,  # noqa: A002
) -> dict[str, Any]:
    return {
        "type": "order_msg",
        "sender_id": sender_id,
        "reciever_id": reciever_id,
        "order_type": order_type,
        "product_type": product_type,
        "product_lead_time": product_lead_time,
        "quantity": float(quantity),
        "price": float(price),
        "min_acceptance_ratio": float(min_acceptance_ratio),
        "coupled_order": coupled_order,
        "id": id or uuid.uuid4(),
    }


def trade_msg(
    sender_id: str,
    reciever_id: str,
    product_type: int,
    product_lead_time: int,
    trade_type: str,
    quantity: float,
    price: float,
) -> dict[str, Any]:
    return {
        "type": "trade_msg",
        "sender_id": sender_id,
        "reciever_id": reciever_id,
        "trade_type": trade_type,
        "product_type": product_type,
        "product_lead_time": product_lead_time,
        "quantity": float(quantity),
        "price": float(price),
    }


def balancing_energy_msg(
    sender_id: str,
    reciever_id: str,
    system_id: str,
    price_pos: float,
    price_neg: float,
) -> dict[str, Any]:
    return {
        "type": "balancing_energy_msg",
        "sender_id": sender_id,
        "reciever_id": reciever_id,
        "system_id": system_id,
        "price_pos": float(price_pos),
        "price_neg": float(price_neg),
    }
