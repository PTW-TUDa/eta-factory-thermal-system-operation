from __future__ import annotations

import numpy as np
import pytest

from eta_factory_thermal_system_operation.utils.mbc_utils.models.quantity_models import (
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


@pytest.mark.parametrize(
    ("demand", "cleared_sell", "cleared_buy", "expected_energy"),
    [
        (10.0, [0.0], [0.0], 2.5),
        (10.0, [0.0], [1.0], 1.5),
        (5.0, [0.0], [2.0], 0.0),
        (-10.0, [1.0], [0.0], -1.5),
        (-5.0, [2.0], [0.0], 0.0),
        (0.0, [1.0], [0.0], 0.0),
        (0.0, [0.0], [1.0], 0.0),
        (10.0, [0.5], [1.5], 1.5),
    ],
)
def test_demand_prescribed_residual_uses_existing_buy_sell_buckets(demand, cleared_sell, cleared_buy, expected_energy):
    result = demand_prescribed(
        {
            "model_inputs": {
                "demand": demand,
                "cleared_energy_pos": cleared_sell,
                "cleared_energy_neg": cleared_buy,
                "trading_time": 900,
                "product_type": 900,
                "product_allocation": 0.5,
            }
        }
    )

    np.testing.assert_allclose(result["thermal_energy_min"], [expected_energy])
    np.testing.assert_allclose(result["thermal_energy"], [expected_energy * 0.5])


@pytest.mark.parametrize("direction", [1.0, -1.0])
def test_demand_prescribed_residual_covers_least_covered_product_slot(direction):
    coverage = [power * 900 / 3600 for power in (4.0, 6.0, 4.0, 5.0)]
    result = demand_prescribed(
        {
            "model_inputs": {
                "demand": direction * 10.0,
                "cleared_energy_pos": coverage if direction < 0 else [0.0] * 4,
                "cleared_energy_neg": coverage if direction > 0 else [0.0] * 4,
                "trading_time": 900,
                "product_type": 3600,
                "product_allocation": 1.0,
            }
        }
    )

    np.testing.assert_allclose(result["thermal_energy_min"], [direction * 6.0])
    np.testing.assert_allclose(result["thermal_energy"], [direction * 6.0])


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
