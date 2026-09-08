import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting import (
    DemandForecast,
    DemandForecastProvider,
    DemandForecastRequest,
    ForecastStatus,
    ForecastUnavailableError,
    LegacyScenarioWindowForecastProvider,
    build_demand_forecast_provider,
)


class RecordingDemandSource:
    def __init__(self, values: list[float]):
        self.values = values
        self.windows: list[tuple[float, float]] = []

    def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
        self.windows.append((start_time, end_time))
        return pd.DataFrame({"value": self.values})


def _request(*, product_duration_s: int = 3600, lead_time_s: int = 7200) -> DemandForecastRequest:
    return DemandForecastRequest(
        agent_id="StaticHeatingSystem",
        signal_id="static_heating_thermal_load",
        issued_at_s=30.0,
        product_duration_s=product_duration_s,
        lead_time_s=lead_time_s,
    )


def test_legacy_provider_preserves_product_window_and_marks_oracle_information():
    source = RecordingDemandSource([-10.0, -20.0, -30.0])
    provider = LegacyScenarioWindowForecastProvider(
        source,
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.max(values)),
    )

    forecast = provider.predict(_request())

    assert forecast.point_kw == pytest.approx(-20.0)
    assert forecast.status is ForecastStatus.ORACLE
    assert forecast.information_cutoff_s == 10_830.0
    assert source.windows == [(7230.0, 10_830.0)]


def test_legacy_provider_delegates_short_product_aggregation():
    source = RecordingDemandSource([-10.0, -20.0])
    provider = LegacyScenarioWindowForecastProvider(
        source,
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.min(values)) * 1.05,
    )

    forecast = provider.predict(_request(product_duration_s=900, lead_time_s=0))

    assert forecast.point_kw == pytest.approx(-21.0)
    assert source.windows == [(30.0, 930.0)]


def test_legacy_provider_reports_unavailable_window():
    provider = LegacyScenarioWindowForecastProvider(
        RecordingDemandSource([]),
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.mean(values)),
    )

    with pytest.raises(ForecastUnavailableError, match="has no demand values"):
        provider.predict(_request())


def test_provider_factory_is_explicit_and_rejects_unknown_modes():
    source = RecordingDemandSource([-1.0])
    provider = build_demand_forecast_provider(
        "legacy_scenario_window",
        demand_source=source,
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.mean(values)),
    )

    assert isinstance(provider, DemandForecastProvider)
    with pytest.raises(ValueError, match="Unsupported demand forecast provider"):
        build_demand_forecast_provider(
            "DI-3-not-yet-integrated",
            demand_source=source,
            short_product_s=900,
            short_product_aggregator=lambda values: float(np.mean(values)),
        )


def test_request_rejects_invalid_product_window():
    with pytest.raises(ValueError, match="product_duration_s"):
        _request(product_duration_s=0)


def test_causal_forecast_rejects_future_information_cutoff():
    with pytest.raises(ValueError, match="information exceeds"):
        DemandForecast(
            point_kw=-10.0,
            provider_id="persistence",
            model_version="test",
            status=ForecastStatus.OK,
            issued_at_s=30.0,
            target_start_s=30.0,
            target_end_s=930.0,
            information_cutoff_s=31.0,
        )
