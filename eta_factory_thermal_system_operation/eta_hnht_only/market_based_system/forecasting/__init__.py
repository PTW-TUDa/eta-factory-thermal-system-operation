"""Configurable demand-forecast boundary for MBC consumer agents."""

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.contracts import (
    DemandForecast,
    DemandForecastProvider,
    DemandForecastRequest,
    DemandSignConvention,
    ForecastStatus,
    ForecastUnavailableError,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.data_sources import (
    ForecastDataSource,
    HistoricalObservationRequest,
    KnownFutureExogenousRequest,
    OracleForecastDataSource,
    OracleTargetRequest,
    SimulationScenarioDataSource,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.providers import (
    LEGACY_SCENARIO_WINDOW_PROVIDER,
    ORACLE_MEAN_PROVIDER,
    PERSISTENCE_PROVIDER,
    FallbackForecastProvider,
    LegacyScenarioWindowForecastProvider,
    OracleMeanForecastProvider,
    PersistenceForecastProvider,
    build_demand_forecast_provider,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.ridge import (
    RIDGE_REGRESSION_PROVIDER,
    RidgeForecastProvider,
    RidgeModelArtifact,
    load_ridge_model_artifact,
)

__all__ = [
    "LEGACY_SCENARIO_WINDOW_PROVIDER",
    "ORACLE_MEAN_PROVIDER",
    "PERSISTENCE_PROVIDER",
    "RIDGE_REGRESSION_PROVIDER",
    "DemandForecast",
    "DemandForecastProvider",
    "DemandForecastRequest",
    "DemandSignConvention",
    "FallbackForecastProvider",
    "ForecastDataSource",
    "ForecastStatus",
    "ForecastUnavailableError",
    "HistoricalObservationRequest",
    "KnownFutureExogenousRequest",
    "LegacyScenarioWindowForecastProvider",
    "OracleForecastDataSource",
    "OracleMeanForecastProvider",
    "OracleTargetRequest",
    "PersistenceForecastProvider",
    "RidgeForecastProvider",
    "RidgeModelArtifact",
    "SimulationScenarioDataSource",
    "build_demand_forecast_provider",
    "load_ridge_model_artifact",
]
