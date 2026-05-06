"""Shared test helpers for MAS tests."""

from __future__ import annotations


def make_observation(
    time: float = 0.0,
    upper_temp: float = 65.0,
    lower_temp: float = 55.0,
    heat_energy: float = 0.0,
    **extra: float,
) -> dict[str, float]:
    """Build a minimal observation dict for MAS tests."""
    obs: dict[str, float] = {
        "time": time,
        "scenario_time": time,
        "HNHT_localState_fUpperTemperature": upper_temp,
        "HNHT_localState_fLowerTemperature": lower_temp,
        "bProductionModeActivated": 1.0,
        "price_electricity_00h": 0.2,
        "price_gas_00h": 0.08,
        "eta_without_hnht_electric_power": 0.0,
        "feed_in_tariff": 0.0,
        "chp_remuneration_self_consumption": 0.0,
    }
    obs.update(extra)
    if heat_energy != 0.0:
        for key in [
            "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate",
            "HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate",
            "HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate",
            "fHeatEnergy_StaticHeating",
            "fHeatEnergy_CentralMachineHeating",
            "fHeatEnergy_HeatExchanger1",
        ]:
            obs.setdefault(key, heat_energy)
    return obs
