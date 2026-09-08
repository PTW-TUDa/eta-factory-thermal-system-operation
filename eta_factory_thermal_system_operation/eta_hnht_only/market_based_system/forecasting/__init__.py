"""Configurable demand-forecast boundary for MBC consumer agents."""

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.contracts import (
    DemandForecast,
    DemandForecastProvider,
    DemandForecastRequest,
    ForecastStatus,
    ForecastUnavailableError,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.providers import (
    LEGACY_SCENARIO_WINDOW_PROVIDER,
    LegacyScenarioWindowForecastProvider,
    build_demand_forecast_provider,
)

__all__ = [
    "LEGACY_SCENARIO_WINDOW_PROVIDER",
    "DemandForecast",
    "DemandForecastProvider",
    "DemandForecastRequest",
    "ForecastStatus",
    "ForecastUnavailableError",
    "LegacyScenarioWindowForecastProvider",
    "build_demand_forecast_provider",
]
