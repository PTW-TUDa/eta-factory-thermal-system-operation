from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.environment.eta_hnht_only_sim import (
    HeatingNetworkHighTemperature,
)


def test_constant_energy_prices_override_reward_and_log_state():
    environment = object.__new__(HeatingNetworkHighTemperature)
    environment.constant_energy_prices = {
        "electricity_eur_per_kwh": 0.25,
        "fuel_eur_per_kwh": 0.08,
        "feed_in_eur_per_kwh": 0.12,
        "self_consumption_eur_per_kwh": 0.04,
    }
    environment.state = {
        "price_electricity_00h": 0.99,
        "price_gas_00h": 0.99,
        "feed_in_tariff": 0.99,
        "chp_remuneration_self_consumption": 0.99,
    }

    environment._apply_constant_energy_prices()

    assert environment.state == {
        "price_electricity_00h": 0.25,
        "price_gas_00h": 0.08,
        "feed_in_tariff": 0.12,
        "chp_remuneration_self_consumption": 0.04,
    }
