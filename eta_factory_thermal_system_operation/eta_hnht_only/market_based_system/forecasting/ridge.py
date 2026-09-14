from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import cos, isfinite, pi, sin
from pathlib import Path

import numpy as np

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.contracts import (
    DemandForecast,
    DemandForecastRequest,
    DemandSignConvention,
    ForecastContractError,
    ForecastStatus,
    ForecastUnavailableError,
)
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.data_sources import (
    ForecastDataSource,
    HistoricalObservationRequest,
)

RIDGE_REGRESSION_PROVIDER = "ridge_regression"


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class RidgeProductModel:
    product_duration_s: int
    lead_time_s: int
    scaler_mean: np.ndarray
    scaler_scale: np.ndarray
    coefficients: np.ndarray
    intercept: float


@dataclass(frozen=True, slots=True)
class RidgeModelArtifact:
    model_id: str
    target_signal: str
    ambient_signal: str
    source_cadence_s: int
    scenario_origin_utc: datetime
    training_cutoff_utc: datetime
    sign_convention: DemandSignConvention
    feature_names: tuple[str, ...]
    load_trailing_mean_windows_s: tuple[int, ...]
    load_target_relative_lags_s: tuple[int, ...]
    ambient_trailing_mean_windows_s: tuple[int, ...]
    calendar_features: tuple[str, ...]
    products: dict[tuple[int, int], RidgeProductModel]


def load_ridge_model_artifact(path: str | Path) -> RidgeModelArtifact:
    artifact_path = Path(path)
    try:
        payload = json.loads(artifact_path.read_text(encoding="utf-8"))
        if payload["schema_version"] != 1 or payload["estimator"] != "standardized_ridge":
            raise ForecastContractError("unsupported ridge artifact schema or estimator")
        feature_names = tuple(payload["feature_names"])
        if not feature_names or len(feature_names) != len(set(feature_names)):
            raise ForecastContractError("ridge artifact feature names must be unique and non-empty")

        products: dict[tuple[int, int], RidgeProductModel] = {}
        for item in payload["products"]:
            key = (int(item["product_duration_s"]), int(item["lead_time_s"]))
            if key in products:
                raise ForecastContractError(f"duplicate ridge product model: {key}")
            arrays = tuple(
                np.asarray(item[name], dtype=np.float64) for name in ("scaler_mean", "scaler_scale", "coefficients")
            )
            if any(array.shape != (len(feature_names),) for array in arrays):
                raise ForecastContractError(f"ridge product {key} has inconsistent dimensions")
            if any(not np.all(np.isfinite(array)) for array in arrays):
                raise ForecastContractError(f"ridge product {key} contains non-finite parameters")
            if np.any(arrays[1] <= 0):
                raise ForecastContractError(f"ridge product {key} has non-positive scales")
            intercept = float(item["intercept"])
            if not isfinite(intercept):
                raise ForecastContractError(f"ridge product {key} has a non-finite intercept")
            products[key] = RidgeProductModel(
                product_duration_s=key[0],
                lead_time_s=key[1],
                scaler_mean=arrays[0],
                scaler_scale=arrays[1],
                coefficients=arrays[2],
                intercept=intercept,
            )
        if not products:
            raise ForecastContractError("ridge artifact contains no product models")

        return RidgeModelArtifact(
            model_id=str(payload["model_id"]),
            target_signal=str(payload["target_signal"]),
            ambient_signal=str(payload["ambient_signal"]),
            source_cadence_s=int(payload["source_cadence_s"]),
            scenario_origin_utc=_parse_utc(payload["scenario_origin_utc"]),
            training_cutoff_utc=_parse_utc(payload["training_cutoff_utc"]),
            sign_convention=DemandSignConvention(payload["sign_convention"]),
            feature_names=feature_names,
            load_trailing_mean_windows_s=tuple(payload["load_trailing_mean_windows_s"]),
            load_target_relative_lags_s=tuple(payload["load_target_relative_lags_s"]),
            ambient_trailing_mean_windows_s=tuple(payload["ambient_trailing_mean_windows_s"]),
            calendar_features=tuple(payload["calendar_features"]),
            products=products,
        )
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        if isinstance(error, ForecastContractError):
            raise
        raise ForecastContractError(f"cannot load ridge artifact {artifact_path}: {error}") from error


class RidgeForecastProvider:
    """Run a causal standardized ridge model without a scikit-learn runtime dependency."""

    provider_id = RIDGE_REGRESSION_PROVIDER

    def __init__(
        self,
        data_source: ForecastDataSource,
        artifact: RidgeModelArtifact,
        *,
        demand_signal: str,
        sign_convention: DemandSignConvention,
    ) -> None:
        if artifact.target_signal != demand_signal:
            raise ForecastContractError(f"artifact target {artifact.target_signal!r} does not match {demand_signal!r}")
        if artifact.sign_convention is not DemandSignConvention(sign_convention):
            raise ForecastContractError("artifact and consumer sign conventions differ")
        self._data_source = data_source
        self._artifact = artifact
        self._sign_convention = artifact.sign_convention
        self.model_version = artifact.model_id
        self._training_cutoff_s = (artifact.training_cutoff_utc - artifact.scenario_origin_utc).total_seconds()

    def _values(
        self,
        signal_id: str,
        start_s: float,
        end_s: float,
        as_of_time_s: float,
        expected: int,
    ) -> np.ndarray:
        frame = self._data_source.historical_observations(
            HistoricalObservationRequest(
                signal_id=signal_id,
                start_time_s=start_s,
                end_time_s=end_s,
                as_of_time_s=as_of_time_s,
            )
        )
        if frame.empty or "value" not in frame:
            raise ForecastUnavailableError(f"missing causal feature window [{start_s}, {end_s})")
        values = frame["value"].to_numpy(dtype=np.float64)
        if len(values) != expected or not np.all(np.isfinite(values)):
            raise ForecastUnavailableError(
                f"incomplete causal feature window [{start_s}, {end_s}); expected {expected} values"
            )
        return values

    def _latest(self, signal_id: str, timestamp_s: float, as_of_time_s: float) -> float:
        cadence = self._artifact.source_cadence_s
        values = self._values(signal_id, timestamp_s, timestamp_s + cadence, as_of_time_s, 1)
        return float(values[0])

    def _mean(self, signal_id: str, start_s: float, end_s: float, as_of_time_s: float) -> float:
        cadence = self._artifact.source_cadence_s
        expected = int((end_s - start_s) / cadence)
        return float(np.mean(self._values(signal_id, start_s, end_s, as_of_time_s, expected)))

    @staticmethod
    def _calendar_values(timestamp_utc: datetime, feature: str) -> tuple[float, float]:
        second_of_day = timestamp_utc.hour * 3600 + timestamp_utc.minute * 60 + timestamp_utc.second
        if feature == "utc_time_of_day":
            phase = second_of_day / 86_400
        elif feature == "utc_time_of_week":
            phase = (timestamp_utc.weekday() * 86_400 + second_of_day) / (7 * 86_400)
        else:
            raise ForecastContractError(f"unsupported calendar feature: {feature!r}")
        return sin(2 * pi * phase), cos(2 * pi * phase)

    def _feature_row(self, request: DemandForecastRequest) -> tuple[np.ndarray, float]:
        cadence = self._artifact.source_cadence_s
        observation_time_s = request.issued_at_s - cadence
        values: dict[str, float] = {
            "load_latest": self._latest(request.signal_id, observation_time_s, request.issued_at_s)
        }
        for window_s in self._artifact.load_trailing_mean_windows_s:
            values[f"load_mean_{window_s}s"] = self._mean(
                request.signal_id,
                request.issued_at_s - window_s,
                request.issued_at_s,
                request.issued_at_s,
            )
        for lag_s in self._artifact.load_target_relative_lags_s:
            lag_time_s = request.target_start_s - lag_s
            if lag_time_s > observation_time_s:
                raise ForecastContractError(f"target-relative lag {lag_s}s is not causal")
            values[f"load_target_lag_{lag_s}s"] = self._latest(
                request.signal_id,
                lag_time_s,
                request.issued_at_s,
            )

        values["ambient_latest"] = self._latest(
            self._artifact.ambient_signal,
            observation_time_s,
            request.issued_at_s,
        )
        for window_s in self._artifact.ambient_trailing_mean_windows_s:
            values[f"ambient_mean_{window_s}s"] = self._mean(
                self._artifact.ambient_signal,
                request.issued_at_s - window_s,
                request.issued_at_s,
                request.issued_at_s,
            )
        target_start_utc = self._artifact.scenario_origin_utc + timedelta(seconds=request.target_start_s)
        for calendar_feature in self._artifact.calendar_features:
            sine, cosine = self._calendar_values(target_start_utc, calendar_feature)
            values[f"{calendar_feature}_sin"] = sine
            values[f"{calendar_feature}_cos"] = cosine

        missing = [name for name in self._artifact.feature_names if name not in values]
        if missing:
            raise ForecastUnavailableError(f"missing ridge features: {', '.join(missing)}")
        row = np.asarray([values[name] for name in self._artifact.feature_names], dtype=np.float64)
        return row, max(self._training_cutoff_s, observation_time_s)

    def predict(self, request: DemandForecastRequest) -> DemandForecast:
        if self._training_cutoff_s > request.issued_at_s:
            raise ForecastUnavailableError("ridge model training cutoff exceeds issued_at_s")
        key = (request.product_duration_s, request.lead_time_s)
        if key not in self._artifact.products:
            raise ForecastUnavailableError(f"ridge artifact has no product model for {key}")
        model = self._artifact.products[key]
        row, information_cutoff_s = self._feature_row(request)
        standardized = (row - model.scaler_mean) / model.scaler_scale
        point_kw = float(model.intercept + np.dot(model.coefficients, standardized))
        if not isfinite(point_kw):
            raise ForecastUnavailableError("ridge model returned a non-finite forecast")
        if self._sign_convention is DemandSignConvention.NEGATIVE_FOR_CONSUMPTION:
            point_kw = min(point_kw, 0.0)
        else:
            point_kw = max(point_kw, 0.0)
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
