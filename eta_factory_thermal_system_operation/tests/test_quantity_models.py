from __future__ import annotations

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.multi_agent_system.models.quantity_models import (
    demand_prescribed,
    heating_utility,
    storage,
    thermal_network,
)


def test_heating_utility_returns_positive_thermal_energy():
    params = {
        "model_parameters": {
            "thermal_efficiencies": [[303.15, 333.15], [0.68, 0.55]],
            "electric_efficiencies": [[0.5, 1], [0.2, 0.27]],
            "nominal_fuel_power": 22.2,
            "minimal_load": 0.55,
            "bid_discretization": 1,
        },
        "model_inputs": {
            "fReturnTemperature": 323.15,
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
            "temperature_limits": [333.15, 343.15],
            "is_heat_storage": True,
        },
        "model_inputs": {
            "fUpperTemperature": 338.15,
            "fLowerTemperature": 333.15,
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
            "target_temperature_production": 341.15,
            "target_temperature_heating": 329.15,
            "temperature_limits": [328.15, 342.15],
            "heat_capacity": 4180,
        },
        "model_inputs": {
            "fUpperTemperature": 335.0,
            "fLowerTemperature": 330.0,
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
