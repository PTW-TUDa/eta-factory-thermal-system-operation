"""Quantity models expect temperatures in degrees Celsius (observations and model_parameters)."""

from __future__ import annotations

from typing import Any

import numpy as np


def heating_utility(parameters: dict[str, Any]) -> dict[str, np.ndarray]:
    thermal_eff = np.interp(
        parameters["model_inputs"]["fReturnTemperature"],
        parameters["model_parameters"]["thermal_efficiencies"][0],
        parameters["model_parameters"]["thermal_efficiencies"][1],
    )
    nominal_thermal_power = thermal_eff * parameters["model_parameters"]["nominal_fuel_power"]
    cleared_power = max(parameters["model_inputs"]["cleared_energy_pos"]) / (
        parameters["model_inputs"]["trading_time"] / 3600
    )
    power_max = np.clip(nominal_thermal_power - cleared_power, 0, nominal_thermal_power)
    if parameters["model_parameters"]["minimal_load"] * nominal_thermal_power > cleared_power:
        power_min = parameters["model_parameters"]["minimal_load"] * nominal_thermal_power
    else:
        power_min = 0
    if parameters["model_parameters"]["bid_discretization"] != 1:
        thermal_powers = np.linspace(power_min, power_max, num=parameters["model_parameters"]["bid_discretization"])
    else:
        thermal_powers = np.array([power_max])
    thermal_powers *= parameters["model_inputs"]["product_allocation"]
    fuel_powers = thermal_powers / thermal_eff
    operating_points = np.divide(
        thermal_powers, nominal_thermal_power, out=np.zeros_like(thermal_powers), where=nominal_thermal_power != 0
    )
    electric_eff = np.interp(
        operating_points,
        parameters["model_parameters"]["electric_efficiencies"][0],
        parameters["model_parameters"]["electric_efficiencies"][1],
    )
    electric_powers = -operating_points * electric_eff * parameters["model_parameters"]["nominal_fuel_power"]
    product_seconds = parameters["model_inputs"]["product_type"]
    return {
        "thermal_energy": np.array(thermal_powers * product_seconds / 3600, dtype=np.float64),
        "electric_energy": np.array(electric_powers * product_seconds / 3600, dtype=np.float64),
        "fuel_energy": np.array(fuel_powers * product_seconds / 3600, dtype=np.float64),
    }


def cooling_utility(parameters: dict[str, Any]) -> dict[str, np.ndarray]:
    """Return residual heat-withdrawal capacity for an ambient cooling converter."""

    product_hours = parameters["model_inputs"]["product_type"] / 3600
    trading_hours = parameters["model_inputs"]["trading_time"] / 3600
    cleared_buy_power = max(parameters["model_inputs"]["cleared_energy_neg"], default=0.0) / trading_hours
    nominal_power = parameters["model_parameters"]["nominal_thermal_power"]
    available_power = max(0.0, nominal_power - cleared_buy_power)
    thermal_energy = available_power * product_hours * parameters["model_inputs"]["product_allocation"]
    return {"thermal_energy": np.array([thermal_energy], dtype=np.float64)}


def storage(parameters: dict[str, Any]) -> dict[str, np.ndarray | float]:
    upper = parameters["model_inputs"]["fUpperTemperature"]
    lower = parameters["model_inputs"]["fLowerTemperature"]
    actual_temperature = (upper + lower) / 2
    heat_capacity = parameters["model_parameters"]["heat_capacity"] * (
        parameters["model_parameters"]["temperature_limits"][1]
        - parameters["model_parameters"]["temperature_limits"][0]
    )
    stored_energy_kj = max(
        0,
        parameters["model_parameters"]["heat_capacity"]
        * (actual_temperature - parameters["model_parameters"]["temperature_limits"][0]),
    )
    soc = stored_energy_kj / heat_capacity if heat_capacity != 0 else 0.0
    stored_energy = stored_energy_kj / 3600
    cleared_energy = abs(
        np.array(parameters["model_inputs"]["cleared_energy_pos"])
        - np.array(parameters["model_inputs"]["cleared_energy_neg"])
    )
    if not parameters["model_inputs"]["shorttime_product"]:
        if parameters["model_parameters"]["is_heat_storage"]:
            thermal_energy = (heat_capacity / 3600 / len(cleared_energy) - cleared_energy) * parameters["model_inputs"][
                "buy_product_allocation"
            ]
        else:
            thermal_energy = (heat_capacity / 3600 / len(cleared_energy) - cleared_energy) * parameters["model_inputs"][
                "sell_product_allocation"
            ]
    elif parameters["model_parameters"]["is_heat_storage"]:
        thermal_energy = cleared_energy * parameters["model_inputs"]["sell_product_allocation"]
    else:
        thermal_energy = cleared_energy * parameters["model_inputs"]["buy_product_allocation"]
    return {
        "thermal_energy": np.array(thermal_energy, dtype=np.float64),
        "stored_energy": np.array([stored_energy], dtype=np.float64),
        "soc": soc,
    }


def demand_prescribed(parameters: dict[str, Any]) -> dict[str, np.ndarray]:
    demand = parameters["model_inputs"]["demand"]
    trading_interval_hours = parameters["model_inputs"]["trading_time"] / 3600
    net_cleared_power = (
        np.array(parameters["model_inputs"]["cleared_energy_neg"])
        - np.array(parameters["model_inputs"]["cleared_energy_pos"])
    ) / trading_interval_hours
    # A product must cover every slot: positive demand uses the minimum signed coverage,
    # while negative demand uses the maximum (least coverage in the negative direction).
    if demand > 0:
        thermal_power = max(0.0, demand - min(net_cleared_power))
    elif demand < 0:
        thermal_power = min(0.0, demand - max(net_cleared_power))
    else:
        thermal_power = 0.0
    thermal_energy_min = thermal_power * parameters["model_inputs"]["product_type"] / 3600
    thermal_energy = thermal_energy_min * parameters["model_inputs"]["product_allocation"]
    return {
        "thermal_energy": np.array([thermal_energy], dtype=np.float64),
        "thermal_energy_min": np.array([thermal_energy_min], dtype=np.float64),
    }


def thermal_network(parameters: dict[str, Any]) -> dict[str, np.ndarray | float]:
    actual_temperature = (
        parameters["model_inputs"]["fUpperTemperature"] + parameters["model_inputs"]["fLowerTemperature"]
    ) / 2
    if "bProductionModeActivated" in parameters["model_inputs"]:
        target_temperature = (
            parameters["model_parameters"]["target_temperature_production"]
            if parameters["model_inputs"]["bProductionModeActivated"] >= 0.5
            else parameters["model_parameters"]["target_temperature_heating"]
        )
    else:
        target_temperature = parameters["model_parameters"]["target_temperature"]
    demand_power = (
        parameters["model_parameters"]["heat_capacity"] * (target_temperature - actual_temperature)
    ) / parameters["model_inputs"]["product_type"]
    heat_capacity = parameters["model_parameters"]["heat_capacity"] * (
        parameters["model_parameters"]["temperature_limits"][1]
        - parameters["model_parameters"]["temperature_limits"][0]
    )
    soc = (
        parameters["model_parameters"]["heat_capacity"]
        * (actual_temperature - parameters["model_parameters"]["temperature_limits"][0])
        / heat_capacity
        if heat_capacity != 0
        else 0.0
    )
    if demand_power > 0:
        thermal_energy = (
            np.array(demand_power)
            * parameters["model_inputs"]["product_type"]
            * parameters["model_inputs"]["buy_product_allocation"]
            / 3600
        )
    else:
        thermal_energy = (
            np.array(demand_power)
            * parameters["model_inputs"]["product_type"]
            * parameters["model_inputs"]["sell_product_allocation"]
            / 3600
        )
    return {"thermal_energy": np.array(thermal_energy, dtype=np.float64), "soc": soc}


def heat_exchanger(parameters: dict[str, Any]) -> dict[str, np.ndarray]:
    """Return transferable heat based on Borst's counter-flow NTU model."""

    model = parameters["model_parameters"]
    inputs = parameters["model_inputs"]
    capacity_min = min(model["max_capacity_flow_hot"], model["max_capacity_flow_cold"])
    capacity_max = max(model["max_capacity_flow_hot"], model["max_capacity_flow_cold"])
    temperature_difference = max(inputs["fFeedTemperature_hot"] - inputs["fReturnTemperature_cold"], 0.0)
    if capacity_min <= 0 or capacity_max <= 0 or temperature_difference <= 0:
        effectiveness = 0.0
    else:
        capacity_ratio = capacity_min / capacity_max
        ntu = model["heat_transfer_coefficient"] * model["heat_exchanger_area"] / capacity_min
        if np.isclose(capacity_ratio, 1.0):
            effectiveness = ntu / (1.0 + ntu)
        else:
            decay = np.exp(-(1.0 - capacity_ratio) * ntu)
            effectiveness = (1.0 - decay) / (1.0 - capacity_ratio * decay)
    cleared = inputs["cleared_energy_pos"] if model["heating_use_case"] else inputs["cleared_energy_neg"]
    cleared_power = max(cleared, default=0.0) / (inputs["trading_time"] / 3600)
    available_power = max(capacity_min * temperature_difference * effectiveness - cleared_power, 0.0)
    energy = available_power * inputs["product_type"] * inputs["product_allocation"] / 3600
    return {"thermal_energy": np.array([energy], dtype=np.float64)}


def _interpolate_efficiency_map(values: list[list[float]], hot_temperature: float, cold_temperature: float) -> float:
    """Bilinearly interpolate Borst's rectangular temperature map, clamping at its edges."""

    table = np.asarray(values, dtype=np.float64)
    hot_axis = table[0, 1:]
    cold_axis = table[1:, 0]
    hot_interpolated = np.asarray(
        [np.interp(hot_temperature, hot_axis, row) for row in table[1:, 1:]],
        dtype=np.float64,
    )
    return float(np.interp(cold_temperature, cold_axis, hot_interpolated))


def heat_pump(parameters: dict[str, Any]) -> dict[str, np.ndarray]:
    """Return residual source, sink, and electric energy from Borst's HP maps."""

    model = parameters["model_parameters"]
    inputs = parameters["model_inputs"]
    thermal_efficiency = _interpolate_efficiency_map(
        model["thermal_efficiencies"],
        inputs["fReturnTemperature_hot"],
        inputs["fReturnTemperature_cold"],
    )
    electric_efficiency = _interpolate_efficiency_map(
        model["electric_efficiencies"],
        inputs["fReturnTemperature_hot"],
        inputs["fReturnTemperature_cold"],
    )
    nominal_cooling_power = thermal_efficiency * model["nominal_cooling_power"]
    nominal_electric_power = electric_efficiency * model["nominal_electric_power"]
    nominal_heating_power = nominal_cooling_power + nominal_electric_power
    trading_hours = inputs["trading_time"] / 3600

    if model["heating_use_case"]:
        cleared_power = max(inputs["cleared_energy_pos"], default=0.0) / trading_hours
        max_heating_power = float(np.clip(nominal_heating_power - cleared_power, 0, nominal_heating_power))
        max_electric_power = (
            max_heating_power / nominal_heating_power * nominal_electric_power if nominal_heating_power > 0 else 0.0
        )
        max_cooling_power = max_heating_power - max_electric_power
        min_operating_point = model["minimal_load"] if model["minimal_load"] * max_heating_power > cleared_power else 0
    else:
        cleared_power = max(inputs["cleared_energy_neg"], default=0.0) / trading_hours
        max_cooling_power = float(np.clip(nominal_cooling_power - cleared_power, 0, nominal_cooling_power))
        max_electric_power = (
            max_cooling_power / nominal_cooling_power * nominal_electric_power if nominal_cooling_power > 0 else 0.0
        )
        max_heating_power = max_cooling_power + max_electric_power
        min_operating_point = (
            model["minimal_load"]
            if max_cooling_power > 0 and model["minimal_load"] > cleared_power / max_cooling_power
            else 0
        )

    count = model["bid_discretization"]
    operating_points = np.linspace(min_operating_point, 1.0, num=count) if count != 1 else np.array([1.0])
    product_hours = inputs["product_type"] * inputs["product_allocation"] / 3600
    return {
        "thermal_energy_heat": np.asarray(operating_points * max_heating_power * product_hours, dtype=np.float64),
        "thermal_energy_cool": np.asarray(operating_points * max_cooling_power * product_hours, dtype=np.float64),
        "electric_energy": np.asarray(operating_points * max_electric_power * product_hours, dtype=np.float64),
    }
