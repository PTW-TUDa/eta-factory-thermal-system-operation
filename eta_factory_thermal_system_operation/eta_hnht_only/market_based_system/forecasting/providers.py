from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np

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
    OracleForecastDataSource,
    OracleTargetRequest,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.ridge import (
    RIDGE_REGRESSION_PROVIDER,
    RidgeForecastProvider,
    load_ridge_model_artifact,
)

LEGACY_SCENARIO_WINDOW_PROVIDER = "legacy_scenario_window"
PERSISTENCE_PROVIDER = "persistence"
ORACLE_MEAN_PROVIDER = "oracle_mean"


class LegacyScenarioWindowForecastProvider:
    """Preserve the existing future-scenario demand lookup behind the provider port."""

    provider_id = LEGACY_SCENARIO_WINDOW_PROVIDER
    model_version = "eftso-legacy-window-v1"

    def __init__(
        self,
        data_source: OracleForecastDataSource,
        *,
        short_product_s: int,
        short_product_aggregator: Callable[[np.ndarray], float],
        sign_convention: DemandSignConvention = DemandSignConvention.POSITIVE_FOR_CONSUMPTION,
    ) -> None:
        self._data_source = data_source
        self._short_product_s = short_product_s
        self._short_product_aggregator = short_product_aggregator
        self._sign_convention = DemandSignConvention(sign_convention)

    def predict(self, request: DemandForecastRequest) -> DemandForecast:
        demand_values = self._data_source.oracle_target_values(
            OracleTargetRequest(
                signal_id=request.signal_id,
                start_time_s=request.target_start_s,
                end_time_s=request.target_end_s,
                as_of_time_s=request.issued_at_s,
            )
        )
        if demand_values.empty or "value" not in demand_values:
            raise ForecastUnavailableError(
                f"{self.provider_id} has no demand values for [{request.target_start_s}, {request.target_end_s})"
            )

        values = demand_values["value"].to_numpy(dtype=float)
        point_kw = (
            self._short_product_aggregator(values)
            if request.product_duration_s == self._short_product_s
            else float(np.mean(values))
        )
        return DemandForecast(
            point_kw=point_kw,
            sign_convention=self._sign_convention,
            provider_id=self.provider_id,
            model_version=self.model_version,
            status=ForecastStatus.ORACLE,
            issued_at_s=request.issued_at_s,
            target_start_s=request.target_start_s,
            target_end_s=request.target_end_s,
            information_cutoff_s=request.target_end_s,
        )


class PersistenceForecastProvider:
    """Use the last fully completed source value before the forecast origin."""

    provider_id = PERSISTENCE_PROVIDER

    def __init__(
        self,
        data_source: ForecastDataSource,
        *,
        source_cadence_s: int,
        sign_convention: DemandSignConvention = DemandSignConvention.POSITIVE_FOR_CONSUMPTION,
    ) -> None:
        if isinstance(source_cadence_s, bool) or not isinstance(source_cadence_s, int) or source_cadence_s <= 0:
            raise ValueError("source_cadence_s must be a positive integer")
        self._data_source = data_source
        self._source_cadence_s = source_cadence_s
        self._sign_convention = DemandSignConvention(sign_convention)
        self.model_version = f"last-completed-{source_cadence_s}s-v1"

    def predict(self, request: DemandForecastRequest) -> DemandForecast:
        history_start_s = request.issued_at_s - self._source_cadence_s
        demand_values = self._data_source.historical_observations(
            HistoricalObservationRequest(
                signal_id=request.signal_id,
                start_time_s=history_start_s,
                end_time_s=request.issued_at_s,
                as_of_time_s=request.issued_at_s,
            )
        )
        if demand_values.empty or "value" not in demand_values:
            raise ForecastUnavailableError(
                f"{self.provider_id} has no completed demand value for [{history_start_s}, {request.issued_at_s})"
            )

        valid_values = demand_values["value"].dropna()
        if valid_values.empty:
            raise ForecastUnavailableError(
                f"{self.provider_id} has no finite completed demand value before {request.issued_at_s}"
            )
        point_kw = float(valid_values.iloc[-1])
        information_cutoff_s = float(valid_values.index[-1])
        if not np.isfinite(point_kw) or not np.isfinite(information_cutoff_s):
            raise ForecastUnavailableError(f"{self.provider_id} returned a non-finite demand value or timestamp")

        return DemandForecast(
            point_kw=point_kw,
            sign_convention=self._sign_convention,
            provider_id=self.provider_id,
            model_version=self.model_version,
            status=ForecastStatus.OK,
            issued_at_s=request.issued_at_s,
            target_start_s=request.target_start_s,
            target_end_s=request.target_end_s,
            information_cutoff_s=information_cutoff_s,
        )


class OracleMeanForecastProvider:
    """Return the arithmetic target-window mean as an explicit DI-0 oracle."""

    provider_id = ORACLE_MEAN_PROVIDER
    model_version = "arithmetic-product-mean-v1"

    def __init__(
        self,
        data_source: OracleForecastDataSource,
        *,
        sign_convention: DemandSignConvention,
    ) -> None:
        self._data_source = data_source
        self._sign_convention = DemandSignConvention(sign_convention)

    def predict(self, request: DemandForecastRequest) -> DemandForecast:
        demand_values = self._data_source.oracle_target_values(
            OracleTargetRequest(
                signal_id=request.signal_id,
                start_time_s=request.target_start_s,
                end_time_s=request.target_end_s,
                as_of_time_s=request.issued_at_s,
            )
        )
        if demand_values.empty or "value" not in demand_values:
            raise ForecastUnavailableError(
                f"{self.provider_id} has no demand values for [{request.target_start_s}, {request.target_end_s})"
            )
        values = demand_values["value"].to_numpy(dtype=float)
        if not len(values) or not np.all(np.isfinite(values)):
            raise ForecastUnavailableError(f"{self.provider_id} has incomplete target values")
        return DemandForecast(
            point_kw=float(np.mean(values)),
            sign_convention=self._sign_convention,
            provider_id=self.provider_id,
            model_version=self.model_version,
            status=ForecastStatus.ORACLE,
            issued_at_s=request.issued_at_s,
            target_start_s=request.target_start_s,
            target_end_s=request.target_end_s,
            information_cutoff_s=request.target_end_s,
        )


class FallbackForecastProvider:
    """Use DI-1 only when the configured causal primary model is unavailable."""

    model_version = "fallback-chain-v1"

    def __init__(self, primary: DemandForecastProvider, fallback: DemandForecastProvider) -> None:
        self.primary = primary
        self.fallback = fallback
        self.provider_id = f"{primary.provider_id}-with-{fallback.provider_id}-fallback"

    def predict(self, request: DemandForecastRequest) -> DemandForecast:
        try:
            return self.primary.predict(request)
        except ForecastUnavailableError:
            forecast = self.fallback.predict(request)
            return replace(
                forecast,
                status=ForecastStatus.FALLBACK,
                fallback_from=self.primary.provider_id,
            )


def build_demand_forecast_provider(
    provider_id: str,
    *,
    data_source: ForecastDataSource,
    short_product_s: int,
    short_product_aggregator: Callable[[np.ndarray], float],
    source_cadence_s: int = 60,
    sign_convention: DemandSignConvention = DemandSignConvention.POSITIVE_FOR_CONSUMPTION,
    demand_signal: str | None = None,
    model_artifact_path: str | Path | None = None,
) -> DemandForecastProvider:
    """Build a configured provider while rejecting unknown information modes."""

    normalized = provider_id.strip().lower()
    if normalized == LEGACY_SCENARIO_WINDOW_PROVIDER:
        if not isinstance(data_source, OracleForecastDataSource):
            raise ValueError("legacy_scenario_window requires an oracle-capable data source")
        return LegacyScenarioWindowForecastProvider(
            data_source,
            short_product_s=short_product_s,
            short_product_aggregator=short_product_aggregator,
            sign_convention=sign_convention,
        )
    if normalized == PERSISTENCE_PROVIDER:
        return PersistenceForecastProvider(
            data_source,
            source_cadence_s=source_cadence_s,
            sign_convention=sign_convention,
        )
    if normalized == ORACLE_MEAN_PROVIDER:
        if not isinstance(data_source, OracleForecastDataSource):
            raise ValueError("oracle_mean requires an oracle-capable data source")
        return OracleMeanForecastProvider(
            data_source,
            sign_convention=sign_convention,
        )
    if normalized == RIDGE_REGRESSION_PROVIDER:
        if demand_signal is None or model_artifact_path is None:
            raise ValueError("ridge_regression requires demand_signal and model_artifact_path")
        artifact = load_ridge_model_artifact(model_artifact_path)
        primary = RidgeForecastProvider(
            data_source,
            artifact,
            demand_signal=demand_signal,
            sign_convention=sign_convention,
        )
        fallback = PersistenceForecastProvider(
            data_source,
            source_cadence_s=source_cadence_s,
            sign_convention=sign_convention,
        )
        return FallbackForecastProvider(primary, fallback)
    raise ValueError(f"Unsupported demand forecast provider: {provider_id!r}")
