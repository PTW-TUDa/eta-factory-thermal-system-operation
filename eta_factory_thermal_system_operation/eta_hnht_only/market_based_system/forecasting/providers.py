from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.contracts import (
    DemandForecast,
    DemandForecastProvider,
    DemandForecastRequest,
    ForecastStatus,
    ForecastUnavailableError,
)

LEGACY_SCENARIO_WINDOW_PROVIDER = "legacy_scenario_window"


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
    ) -> None:
        self._demand_source = demand_source
        self._short_product_s = short_product_s
        self._short_product_aggregator = short_product_aggregator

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
            provider_id=self.provider_id,
            model_version=self.model_version,
            status=ForecastStatus.ORACLE,
            issued_at_s=request.issued_at_s,
            target_start_s=request.target_start_s,
            target_end_s=request.target_end_s,
            information_cutoff_s=request.target_end_s,
        )


def build_demand_forecast_provider(
    provider_id: str,
    *,
    demand_source: Any,
    short_product_s: int,
    short_product_aggregator: Callable[[np.ndarray], float],
) -> DemandForecastProvider:
    """Build a configured provider while rejecting unknown information modes."""

    normalized = provider_id.strip().lower()
    if normalized == LEGACY_SCENARIO_WINDOW_PROVIDER:
        return LegacyScenarioWindowForecastProvider(
            demand_source,
            short_product_s=short_product_s,
            short_product_aggregator=short_product_aggregator,
        )
    raise ValueError(f"Unsupported demand forecast provider: {provider_id!r}")
