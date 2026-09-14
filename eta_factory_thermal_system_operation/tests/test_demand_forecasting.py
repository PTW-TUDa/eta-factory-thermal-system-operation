import json

import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting import (
    DemandForecast,
    DemandForecastProvider,
    DemandForecastRequest,
    DemandSignConvention,
    FallbackForecastProvider,
    ForecastStatus,
    ForecastUnavailableError,
    LegacyScenarioWindowForecastProvider,
    OracleMeanForecastProvider,
    PersistenceForecastProvider,
    RidgeForecastProvider,
    SimulationScenarioDataSource,
    build_demand_forecast_provider,
)


class RecordingDemandSource:
    def __init__(self, values: list[float]):
        self.values = values
        self.windows: list[tuple[float, float]] = []

    def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
        self.windows.append((start_time, end_time))
        return pd.DataFrame({"value": self.values})


class IndexedDemandSource:
    def __init__(self, values: dict[float, float]):
        self.values = values
        self.windows: list[tuple[float, float]] = []

    def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
        self.windows.append((start_time, end_time))
        selected = {timestamp: value for timestamp, value in self.values.items() if start_time <= timestamp < end_time}
        return pd.DataFrame({"value": selected.values()}, index=selected.keys())


def _data_source(demand_source, *, ambient_source=None):
    historical_sources = {"static_heating_thermal_load": demand_source}
    if ambient_source is not None:
        historical_sources["t_amb"] = ambient_source
    return SimulationScenarioDataSource(
        historical_sources=historical_sources,
        oracle_sources={"static_heating_thermal_load": demand_source},
    )


def _write_ridge_artifact(tmp_path, *, lags=None):
    feature_names = ["load_latest"]
    lags = [] if lags is None else lags
    feature_names.extend(f"load_target_lag_{lag}s" for lag in lags)
    path = tmp_path / "ridge.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "model_id": "DI-3-test",
                "estimator": "standardized_ridge",
                "target_signal": "static_heating_thermal_load",
                "ambient_signal": "t_amb",
                "source_cadence_s": 60,
                "scenario_origin_utc": "2025-01-01T00:00:00Z",
                "training_cutoff_utc": "2025-01-01T00:01:00Z",
                "sign_convention": "negative_for_consumption",
                "feature_names": feature_names,
                "load_trailing_mean_windows_s": [],
                "load_target_relative_lags_s": lags,
                "ambient_trailing_mean_windows_s": [],
                "calendar_features": [],
                "products": [
                    {
                        "product_duration_s": 900,
                        "lead_time_s": 0,
                        "scaler_mean": [1.0] * len(feature_names),
                        "scaler_scale": [2.0] * len(feature_names),
                        "coefficients": [2.0] + [0.0] * len(lags),
                        "intercept": -3.0,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def _request(
    *,
    issued_at_s: float = 30.0,
    product_duration_s: int = 3600,
    lead_time_s: int = 7200,
) -> DemandForecastRequest:
    return DemandForecastRequest(
        agent_id="StaticHeatingSystem",
        signal_id="static_heating_thermal_load",
        issued_at_s=issued_at_s,
        product_duration_s=product_duration_s,
        lead_time_s=lead_time_s,
    )


def test_legacy_provider_preserves_product_window_and_marks_oracle_information():
    source = RecordingDemandSource([-10.0, -20.0, -30.0])
    provider = LegacyScenarioWindowForecastProvider(
        _data_source(source),
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.max(values)),
    )

    forecast = provider.predict(_request())

    assert forecast.point_kw == pytest.approx(-20.0)
    assert forecast.sign_convention is DemandSignConvention.POSITIVE_FOR_CONSUMPTION
    assert forecast.status is ForecastStatus.ORACLE
    assert forecast.information_cutoff_s == 10_830.0
    assert source.windows == [(7230.0, 10_830.0)]


def test_legacy_provider_delegates_short_product_aggregation():
    source = RecordingDemandSource([-10.0, -20.0])
    provider = LegacyScenarioWindowForecastProvider(
        _data_source(source),
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.min(values)) * 1.05,
    )

    forecast = provider.predict(_request(product_duration_s=900, lead_time_s=0))

    assert forecast.point_kw == pytest.approx(-21.0)
    assert source.windows == [(30.0, 930.0)]


def test_legacy_provider_reports_unavailable_window():
    provider = LegacyScenarioWindowForecastProvider(
        _data_source(RecordingDemandSource([])),
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.mean(values)),
    )

    with pytest.raises(ForecastUnavailableError, match="has no demand values"):
        provider.predict(_request())


def test_persistence_uses_last_completed_value_without_future_access():
    indexed_source = IndexedDemandSource({60.0: -8.0})
    provider = PersistenceForecastProvider(
        _data_source(indexed_source),
        source_cadence_s=60,
        sign_convention=DemandSignConvention.NEGATIVE_FOR_CONSUMPTION,
    )

    forecast = provider.predict(_request(issued_at_s=120.0, product_duration_s=3600, lead_time_s=7200))

    assert forecast.point_kw == pytest.approx(-8.0)
    assert forecast.sign_convention is DemandSignConvention.NEGATIVE_FOR_CONSUMPTION
    assert forecast.status is ForecastStatus.OK
    assert forecast.information_cutoff_s == 60.0
    assert forecast.target_start_s == 7320.0
    assert indexed_source.windows == [(60.0, 120.0)]


def test_persistence_reports_unavailable_completed_interval():
    provider = PersistenceForecastProvider(_data_source(RecordingDemandSource([])), source_cadence_s=60)

    with pytest.raises(ForecastUnavailableError, match="no completed demand value"):
        provider.predict(_request())


def test_provider_factory_is_explicit_and_rejects_unknown_modes():
    source = RecordingDemandSource([-1.0])
    provider = build_demand_forecast_provider(
        "legacy_scenario_window",
        data_source=_data_source(source),
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.mean(values)),
    )

    assert isinstance(provider, DemandForecastProvider)
    persistence = build_demand_forecast_provider(
        "persistence",
        data_source=_data_source(source),
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.mean(values)),
        source_cadence_s=60,
    )
    assert isinstance(persistence, PersistenceForecastProvider)
    with pytest.raises(ValueError, match="Unsupported demand forecast provider"):
        build_demand_forecast_provider(
            "DI-3-not-yet-integrated",
            data_source=_data_source(source),
            short_product_s=900,
            short_product_aggregator=lambda values: float(np.mean(values)),
        )


def test_oracle_mean_is_distinct_from_legacy_short_product_heuristic():
    source = RecordingDemandSource([-10.0, -20.0])
    provider = OracleMeanForecastProvider(
        _data_source(source),
        sign_convention=DemandSignConvention.NEGATIVE_FOR_CONSUMPTION,
    )

    forecast = provider.predict(_request(product_duration_s=900, lead_time_s=0))

    assert forecast.point_kw == pytest.approx(-15.0)
    assert forecast.provider_id == "oracle_mean"
    assert forecast.status is ForecastStatus.ORACLE


def test_ridge_provider_reproduces_standardized_linear_inference(tmp_path):
    source = IndexedDemandSource({120.0: -5.0})
    provider = build_demand_forecast_provider(
        "ridge_regression",
        data_source=_data_source(source, ambient_source=source),
        model_artifact_path=_write_ridge_artifact(tmp_path),
        demand_signal="static_heating_thermal_load",
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.mean(values)),
        source_cadence_s=60,
        sign_convention=DemandSignConvention.NEGATIVE_FOR_CONSUMPTION,
    )

    forecast = provider.predict(_request(issued_at_s=180.0, product_duration_s=900, lead_time_s=0))

    assert isinstance(provider, FallbackForecastProvider)
    assert isinstance(provider.primary, RidgeForecastProvider)
    assert forecast.point_kw == pytest.approx(-9.0)
    assert forecast.status is ForecastStatus.OK
    assert forecast.information_cutoff_s == 120.0


def test_ridge_provider_uses_explicit_di1_fallback_when_history_is_incomplete(tmp_path):
    source = IndexedDemandSource({699_940.0: -5.0})
    provider = build_demand_forecast_provider(
        "ridge_regression",
        data_source=_data_source(source, ambient_source=source),
        model_artifact_path=_write_ridge_artifact(tmp_path, lags=[604_800]),
        demand_signal="static_heating_thermal_load",
        short_product_s=900,
        short_product_aggregator=lambda values: float(np.mean(values)),
        source_cadence_s=60,
        sign_convention=DemandSignConvention.NEGATIVE_FOR_CONSUMPTION,
    )

    forecast = provider.predict(_request(issued_at_s=700_000.0, product_duration_s=900, lead_time_s=0))

    assert forecast.point_kw == pytest.approx(-5.0)
    assert forecast.status is ForecastStatus.FALLBACK
    assert forecast.fallback_from == "ridge_regression"


def test_request_rejects_invalid_product_window():
    with pytest.raises(ValueError, match="product_duration_s"):
        _request(product_duration_s=0)


def test_causal_forecast_rejects_future_information_cutoff():
    with pytest.raises(ValueError, match="information exceeds"):
        DemandForecast(
            point_kw=-10.0,
            sign_convention=DemandSignConvention.NEGATIVE_FOR_CONSUMPTION,
            provider_id="persistence",
            model_version="test",
            status=ForecastStatus.OK,
            issued_at_s=30.0,
            target_start_s=30.0,
            target_end_s=930.0,
            information_cutoff_s=31.0,
        )
