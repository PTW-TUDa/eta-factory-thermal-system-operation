"""Configurable demand-forecast boundary for MBC consumer agents."""

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.contracts import (
    DemandForecast,
    DemandForecastProvider,
    DemandForecastRequest,
    DemandSignConvention,
    ForecastStatus,
    ForecastUnavailableError,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.providers import (
    LEGACY_SCENARIO_WINDOW_PROVIDER,
    PERSISTENCE_PROVIDER,
    LegacyScenarioWindowForecastProvider,
    PersistenceForecastProvider,
    build_demand_forecast_provider,
)

__all__ = [
    "LEGACY_SCENARIO_WINDOW_PROVIDER",
    "PERSISTENCE_PROVIDER",
    "DemandForecast",
    "DemandForecastProvider",
    "DemandForecastRequest",
    "DemandSignConvention",
    "ForecastStatus",
    "ForecastUnavailableError",
    "LegacyScenarioWindowForecastProvider",
    "PersistenceForecastProvider",
    "build_demand_forecast_provider",
]
