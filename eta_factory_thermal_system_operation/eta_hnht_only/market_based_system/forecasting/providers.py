from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.contracts import (
    DemandForecast,
    DemandForecastProvider,
    DemandForecastRequest,
    DemandSignConvention,
    ForecastStatus,
    ForecastUnavailableError,
)

LEGACY_SCENARIO_WINDOW_PROVIDER = "legacy_scenario_window"
PERSISTENCE_PROVIDER = "persistence"


class LegacyScenarioWindowForecastProvider:
    """Preserve the existing future-scenario demand lookup behind the provider port."""

    provider_id = LEGACY_SCENARIO_WINDOW_PROVIDER
    model_version = "eftso-legacy-window-v1"

    def __init__(
        self,
        demand_source: Any,
        *,
        short_product_s: int,
        short_product_aggregator: Callable[[np.ndarray], float],
        sign_convention: DemandSignConvention = DemandSignConvention.POSITIVE_FOR_CONSUMPTION,
    ) -> None:
        self._demand_source = demand_source
        self._short_product_s = short_product_s
        self._short_product_aggregator = short_product_aggregator
        self._sign_convention = DemandSignConvention(sign_convention)

    def predict(self, request: DemandForecastRequest) -> DemandForecast:
        demand_values = self._demand_source.get_values(
            start_time=request.target_start_s,
            end_time=request.target_end_s,
        )
        if demand_values.empty or "value" not in demand_values:
            raise ForecastUnavailableError(
                f"{self.provider_id} has no demand values for "
                f"[{request.target_start_s}, {request.target_end_s})"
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
        demand_source: Any,
        *,
        source_cadence_s: int,
        sign_convention: DemandSignConvention = DemandSignConvention.POSITIVE_FOR_CONSUMPTION,
    ) -> None:
        if isinstance(source_cadence_s, bool) or not isinstance(source_cadence_s, int) or source_cadence_s <= 0:
            raise ValueError("source_cadence_s must be a positive integer")
        self._demand_source = demand_source
        self._source_cadence_s = source_cadence_s
        self._sign_convention = DemandSignConvention(sign_convention)
        self.model_version = f"last-completed-{source_cadence_s}s-v1"

    def predict(self, request: DemandForecastRequest) -> DemandForecast:
        history_start_s = request.issued_at_s - self._source_cadence_s
        demand_values = self._demand_source.get_values(
            start_time=history_start_s,
            end_time=request.issued_at_s,
        )
        if demand_values.empty or "value" not in demand_values:
            raise ForecastUnavailableError(
                f"{self.provider_id} has no completed demand value for "
                f"[{history_start_s}, {request.issued_at_s})"
            )

        valid_values = demand_values["value"].dropna()
        if valid_values.empty:
            raise ForecastUnavailableError(
                f"{self.provider_id} has no finite completed demand value before {request.issued_at_s}"
            )
        point_kw = float(valid_values.iloc[-1])
        information_cutoff_s = float(valid_values.index[-1])
        if not np.isfinite(point_kw) or not np.isfinite(information_cutoff_s):
            raise ForecastUnavailableError(
                f"{self.provider_id} returned a non-finite demand value or timestamp"
            )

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


def build_demand_forecast_provider(
    provider_id: str,
    *,
    demand_source: Any,
    short_product_s: int,
    short_product_aggregator: Callable[[np.ndarray], float],
    source_cadence_s: int = 60,
    sign_convention: DemandSignConvention = DemandSignConvention.POSITIVE_FOR_CONSUMPTION,
) -> DemandForecastProvider:
    """Build a configured provider while rejecting unknown information modes."""

    normalized = provider_id.strip().lower()
    if normalized == LEGACY_SCENARIO_WINDOW_PROVIDER:
        return LegacyScenarioWindowForecastProvider(
            demand_source,
            short_product_s=short_product_s,
            short_product_aggregator=short_product_aggregator,
            sign_convention=sign_convention,
        )
    if normalized == PERSISTENCE_PROVIDER:
        return PersistenceForecastProvider(
            demand_source,
            source_cadence_s=source_cadence_s,
            sign_convention=sign_convention,
        )
    raise ValueError(f"Unsupported demand forecast provider: {provider_id!r}")
