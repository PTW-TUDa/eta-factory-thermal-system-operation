from __future__ import annotations

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.models.quantity_models import (
    demand_prescribed,
    heating_utility,
    storage,
    thermal_network,
)


def test_heating_utility_returns_positive_thermal_energy():
    params = {
        "model_parameters": {
            "thermal_efficiencies": [[30.0, 60.0], [0.68, 0.55]],
            "electric_efficiencies": [[0.5, 1], [0.2, 0.27]],
            "nominal_fuel_power": 22.2,
            "minimal_load": 0.55,
            "bid_discretization": 1,
        },
        "model_inputs": {
            "fReturnTemperature": 50.0,
            "cleared_energy_pos": [0],
            "cleared_energy_neg": [0],
            "trading_time": 900,
            "product_type": 900,
            "product_allocation": 1.0,
            "shorttime_product": True,
        },
    }
    result = heating_utility(params)
    assert "thermal_energy" in result
    assert "fuel_energy" in result
    assert "electric_energy" in result
    assert np.all(result["thermal_energy"] >= 0)
    assert np.all(result["fuel_energy"] >= 0)


def test_storage_soc_within_bounds():
    params = {
        "model_parameters": {
            "heat_capacity": 29260,
            "temperature_limits": [60.0, 70.0],
            "is_heat_storage": True,
        },
        "model_inputs": {
            "fUpperTemperature": 65.0,
            "fLowerTemperature": 60.0,
            "cleared_energy_pos": [0],
            "cleared_energy_neg": [0],
            "shorttime_product": False,
            "buy_product_allocation": 0.5,
            "sell_product_allocation": 0.5,
        },
    }
    result = storage(params)
    assert 0.0 <= result["soc"] <= 1.0


def test_demand_prescribed_returns_thermal_energy():
    params = {
        "model_parameters": {},
        "model_inputs": {
            "demand": -10.0,
            "cleared_energy_pos": [0],
            "cleared_energy_neg": [0],
            "trading_time": 900,
            "product_type": 900,
            "product_allocation": 1.0,
            "shorttime_product": True,
        },
    }
    result = demand_prescribed(params)
    assert "thermal_energy" in result
    assert "thermal_energy_min" in result


def test_thermal_network_production_mode_uses_higher_target():
    base = {
        "model_parameters": {
            "target_temperature_production": 68.0,
            "target_temperature_heating": 56.0,
            "temperature_limits": [55.0, 69.0],
            "heat_capacity": 4180,
        },
        "model_inputs": {
            "fUpperTemperature": 65.0,
            "fLowerTemperature": 60.0,
            "bProductionModeActivated": 1.0,
            "product_type": 900,
            "buy_product_allocation": 1.0,
            "sell_product_allocation": 1.0,
        },
    }
    result_prod = thermal_network(base)
    base["model_inputs"]["bProductionModeActivated"] = 0.0
    result_heat = thermal_network(base)
    assert float(result_prod["thermal_energy"]) > float(result_heat["thermal_energy"])
