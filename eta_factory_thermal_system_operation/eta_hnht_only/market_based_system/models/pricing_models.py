from __future__ import annotations

import uuid
from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.base.messages import order_msg


def heat_producer_pricing(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    duration_hours = parameters["model_inputs"]["product_type"] / 3600
    quantities = np.array(parameters["model_inputs"]["quantities"]["thermal_energy"])
    cost_fuel = (
        np.array(parameters["model_inputs"]["quantities"]["fuel_energy"]) * parameters["model_inputs"]["fuel_price"]
    )
    if np.sum(parameters["model_inputs"]["quantities"]["electric_energy"]) < 0:
        elec_diff = (
            -parameters["model_inputs"]["quantities"]["electric_energy"]
            + parameters["model_inputs"]["electricity_demand"] * duration_hours
        )
        cost_electricity: list[float] = []
        for idx, diff in enumerate(elec_diff):
            if diff > 0:
                cost_electricity.append(
                    parameters["model_inputs"]["electricity_demand"] * parameters["model_inputs"]["electricity_price"]
                    - diff * parameters["model_inputs"]["chp_renumeration"]
                )
            else:
                cost_electricity.append(
                    parameters["model_inputs"]["quantities"]["electric_energy"][idx]
                    * parameters["model_inputs"]["electricity_price"]
                )
    else:
        cost_electricity = [0.0 for _ in range(len(parameters["model_inputs"]["quantities"]["electric_energy"]))]
    cost_electricity = np.array(cost_electricity)
    cost_operating_hours = parameters["model_parameters"]["cost_operating_hours"] * duration_hours
    cost_ramp_up = float(not parameters["model_inputs"]["is_running"]) * parameters["model_parameters"]["cost_ramp_up"]
    total_costs = cost_fuel + cost_electricity + cost_operating_hours + cost_ramp_up
    max_quantity = max(quantities) if len(quantities) else 0.0
    min_acceptance: list[float] = []
    for quantity in quantities:
        if (
            quantity * parameters["model_parameters"]["min_acceptance_ratio"]
            >= max_quantity * parameters["model_parameters"]["minimal_load"]
        ):
            min_acceptance.append(parameters["model_parameters"]["min_acceptance_ratio"])
        elif quantity != 0:
            min_acceptance.append(min(1, (parameters["model_parameters"]["minimal_load"] * max_quantity) / quantity))
        else:
            min_acceptance.append(0.0)
    prices = np.minimum(
        np.divide(total_costs, quantities, out=np.zeros_like(total_costs), where=quantities != 0),
        parameters["model_inputs"]["positive_market_limit"],
    )
    prices = np.maximum(prices, parameters["model_inputs"]["negative_market_limit"])
    ids = [uuid.uuid4() for _ in range(len(quantities))]
    coupled_orders: list[list[uuid.UUID]] = []
    for idx, quantity in enumerate(quantities):
        quantities_add = quantities + quantity
        idx_coupled = np.nonzero(quantities_add > max_quantity)[0]
        idx_coupled = idx_coupled[idx_coupled != idx]
        coupled_orders.append([ids[i] for i in idx_coupled])
    msgs: list[dict[str, Any]] = []
    for idx in range(len(quantities)):
        msgs.append(
            order_msg(
                sender_id=parameters["model_parameters"]["name"],
                reciever_id=parameters["model_parameters"]["markets"][0],
                order_type="sell",
                product_type=parameters["model_inputs"]["product_type"],
                product_lead_time=parameters["model_inputs"]["product_lead_time"],
                quantity=quantities[idx],
                price=prices[idx],
                min_acceptance_ratio=min_acceptance[idx],
                coupled_order=coupled_orders[idx],
                id=ids[idx],
            )
        )
    return msgs


def cool_producer_pricing(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    """Bid for heat withdrawal without introducing a separate cooling commodity."""

    quantity = float(parameters["model_inputs"]["quantities"]["thermal_energy"][0])
    price = parameters["model_inputs"]["positive_market_limit"] * parameters["model_parameters"].get(
        "willingness_to_pay_ratio", 1.0
    )
    return [
        order_msg(
            sender_id=parameters["model_parameters"]["name"],
            reciever_id=parameters["model_parameters"]["markets"][0],
            order_type="buy",
            product_type=parameters["model_inputs"]["product_type"],
            product_lead_time=parameters["model_inputs"]["product_lead_time"],
            quantity=quantity,
            price=float(price),
            min_acceptance_ratio=parameters["model_parameters"]["min_acceptance_ratio"],
            coupled_order=None,
        )
    ]


def storage_pricing(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    quantities = parameters["model_inputs"]["quantities"]
    if not parameters["model_inputs"]["shorttime_product"]:
        if parameters["model_parameters"]["is_heat_storage"]:
            market_limit = (
                parameters["model_inputs"]["positive_market_limit"]
                * parameters["model_parameters"]["market_limit_ratio"]
            )
            price = np.interp(
                parameters["model_inputs"]["quantities"]["soc"],
                parameters["model_parameters"]["soc_range"],
                [market_limit, 0],
            )
            order_type = "buy"
        else:
            market_limit = (
                parameters["model_inputs"]["negative_market_limit"]
                * parameters["model_parameters"]["market_limit_ratio"]
            )
            price = np.interp(
                parameters["model_inputs"]["quantities"]["soc"],
                parameters["model_parameters"]["soc_range"],
                [0, market_limit],
            )
            order_type = "sell"
        quantity = float(np.sum(quantities["thermal_energy"]))
    else:
        stored_energy = quantities["stored_energy"]
        costs_stored = np.array([parameters["model_inputs"]["energy_costs"]], dtype=np.float64)
        price_stored = np.divide(costs_stored, stored_energy, out=np.zeros_like(costs_stored), where=stored_energy != 0)
        quantity = float(np.sum(quantities["stored_energy"]) + np.sum(quantities["thermal_energy"]))
        if parameters["model_parameters"]["is_heat_storage"]:
            market_limit = parameters["model_inputs"]["positive_market_limit"]
            price_traded = parameters["model_inputs"]["price_neg"]
            order_type = "sell"
            price = np.mean(
                np.divide(
                    (price_stored * stored_energy + price_traded * quantities["thermal_energy"]),
                    quantity,
                    out=np.zeros_like(quantities["thermal_energy"]),
                    where=quantity != 0,
                )
            )
            price = min(price, market_limit)
        else:
            market_limit = parameters["model_inputs"]["negative_market_limit"]
            price_traded = parameters["model_inputs"]["price_pos"]
            order_type = "buy"
            price = np.mean(
                np.divide(
                    (price_stored * stored_energy + price_traded * quantities["thermal_energy"]),
                    quantity,
                    out=np.zeros_like(quantities["thermal_energy"]),
                    where=quantity != 0,
                )
            )
            price = max(price, market_limit)
    return [
        order_msg(
            sender_id=parameters["model_parameters"]["name"],
            reciever_id=parameters["model_parameters"]["markets"][0],
            order_type=order_type,
            product_type=parameters["model_inputs"]["product_type"],
            product_lead_time=parameters["model_inputs"]["product_lead_time"],
            quantity=abs(quantity),
            price=float(price),
            min_acceptance_ratio=parameters["model_parameters"]["min_acceptance_ratio"],
            coupled_order=None,
        )
    ]


def demand_pricing(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    thermal_energy = parameters["model_inputs"]["quantities"]["thermal_energy"][0]
    if thermal_energy > 0:
        bids = {thermal_energy: parameters["model_inputs"]["positive_market_limit"]}
        order_type = "buy"
    else:
        bids = {thermal_energy: parameters["model_inputs"]["negative_market_limit"]}
        order_type = "sell"
    return [
        order_msg(
            sender_id=parameters["model_parameters"]["name"],
            reciever_id=parameters["model_parameters"]["markets"][0],
            order_type=order_type,
            product_type=parameters["model_inputs"]["product_type"],
            product_lead_time=parameters["model_inputs"]["product_lead_time"],
            quantity=abs(quantity),
            price=price,
            min_acceptance_ratio=parameters["model_parameters"]["min_acceptance_ratio"],
            coupled_order=None,
        )
        for quantity, price in bids.items()
    ]


def thermal_network_pricing(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    quantity = parameters["model_inputs"]["quantities"]["thermal_energy"]
    price = np.interp(
        parameters["model_inputs"]["quantities"]["soc"],
        parameters["model_parameters"]["soc_range"],
        [parameters["model_inputs"]["positive_market_limit"], parameters["model_inputs"]["negative_market_limit"]],
    )
    order_type = "buy" if quantity > 0 else "sell"
    return [
        order_msg(
            sender_id=parameters["model_parameters"]["name"],
            reciever_id=parameters["model_parameters"]["markets"][0],
            order_type=order_type,
            product_type=parameters["model_inputs"]["product_type"],
            product_lead_time=parameters["model_inputs"]["product_lead_time"],
            quantity=abs(quantity),
            price=float(price),
            min_acceptance_ratio=parameters["model_parameters"]["min_acceptance_ratio"],
            coupled_order=None,
        )
    ]


def heat_exchanger_pricing(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    """Create the asymmetric heat-exchanger orders defined by Borst."""

    model = parameters["model_parameters"]
    inputs = parameters["model_inputs"]
    hot_market, cold_market = model["markets"]
    if not model["additional_producer"] and model["heating_use_case"]:
        bids = [(cold_market, "sell", inputs["positive_market_limit"])]
    elif not model["additional_producer"]:
        bids = [(hot_market, "buy", inputs["negative_market_limit"])]
    else:
        bids = [(hot_market, "buy", 0.0), (cold_market, "sell", 0.0)]
    quantity = abs(float(inputs["quantities"]["thermal_energy"][0]))
    return [
        order_msg(
            sender_id=model["name"],
            reciever_id=market,
            order_type=order_type,
            product_type=inputs["product_type"],
            product_lead_time=inputs["product_lead_time"],
            quantity=quantity,
            price=float(price),
            min_acceptance_ratio=model["min_acceptance_ratio"],
            coupled_order=None,
        )
        for market, order_type, price in bids
    ]


def heat_pump_pricing(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    """Create Borst-compatible, paired heat-pump orders for both thermal markets."""

    model = parameters["model_parameters"]
    inputs = parameters["model_inputs"]
    quantities = np.asarray(inputs["quantities"]["thermal_energy_heat"], dtype=np.float64)
    electricity_costs = np.asarray(inputs["quantities"]["electric_energy"]) * inputs["electricity_price"]
    duration_hours = inputs["product_type"] / 3600
    operating_costs = model["cost_operating_hours"] * duration_hours
    ramp_costs = float(not inputs["is_running"]) * model["cost_ramp_up"]
    total_costs = electricity_costs + operating_costs + ramp_costs

    max_quantity = float(max(quantities, default=0.0))
    min_acceptance_ratios = []
    for quantity in quantities:
        if quantity * model["min_acceptance_ratio"] >= max_quantity * model["minimal_load"]:
            min_acceptance_ratios.append(model["min_acceptance_ratio"])
        elif quantity != 0:
            min_acceptance_ratios.append(min(1.0, model["minimal_load"] * max_quantity / quantity))
        else:
            min_acceptance_ratios.append(0.0)

    ids = [uuid.uuid4() for _ in quantities]
    coupled_orders = []
    for idx, quantity in enumerate(quantities):
        alternatives = np.nonzero(quantities + quantity > max_quantity)[0]
        coupled_orders.append([ids[item] for item in alternatives if item != idx])

    hot_market, cold_market = model["markets"]
    prices = np.minimum(
        np.divide(total_costs, quantities, out=np.zeros_like(total_costs), where=quantities != 0),
        inputs["positive_market_limit"],
    )
    prices = np.maximum(prices, inputs["negative_market_limit"])
    messages: list[dict[str, Any]] = []
    for idx, identifier in enumerate(ids):
        if not model["additional_producer"]:
            market = hot_market if model["heating_use_case"] else cold_market
            order_type = "sell" if model["heating_use_case"] else "buy"
            quantity_key = "thermal_energy_heat" if model["heating_use_case"] else "thermal_energy_cool"
            price = inputs["positive_market_limit"] if model["heating_use_case"] else inputs["negative_market_limit"]
            market_orders = [(market, order_type, quantity_key, price)]
        else:
            market_orders = [
                (hot_market, "sell", "thermal_energy_heat", prices[idx]),
                (cold_market, "buy", "thermal_energy_cool", 0.0),
            ]
        for market, order_type, quantity_key, price in market_orders:
            messages.append(
                order_msg(
                    sender_id=model["name"],
                    reciever_id=market,
                    order_type=order_type,
                    product_type=inputs["product_type"],
                    product_lead_time=inputs["product_lead_time"],
                    quantity=abs(float(inputs["quantities"][quantity_key][idx])),
                    price=float(price),
                    min_acceptance_ratio=min_acceptance_ratios[idx],
                    coupled_order=coupled_orders[idx],
                    id=identifier,
                )
            )
    return messages
