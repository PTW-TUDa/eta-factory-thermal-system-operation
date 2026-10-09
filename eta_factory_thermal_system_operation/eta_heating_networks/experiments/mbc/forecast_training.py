"""Chronological artifact fitting for the existing standardized Ridge provider."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

PRODUCTS = ((900, 0), (3600, 0), (3600, 3600), (3600, 7200))
FEATURE_NAMES = (
    "load_latest",
    "load_mean_900s",
    "load_mean_3600s",
    "load_target_lag_86400s",
    "load_target_lag_604800s",
    "ambient_latest",
    "ambient_mean_3600s",
    "utc_time_of_day_sin",
    "utc_time_of_day_cos",
    "utc_time_of_week_sin",
    "utc_time_of_week_cos",
)


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read_scenario(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, sep=";", decimal=",")
    frame.index = pd.to_datetime(frame.pop("Time (UTC)"), utc=True)
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError("Scenario timestamps must be unique and increasing")
    return frame


def validate_source_window(frame: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> None:
    expected = pd.date_range(start, end, freq="min", inclusive="left")
    actual = frame.index[(frame.index >= start) & (frame.index < end)]
    if not actual.equals(expected):
        raise ValueError(f"Incomplete 60 s source cadence in required window [{start}, {end})")


def feature_frame(frame: pd.DataFrame, signal: str, lead_s: int) -> pd.DataFrame:
    """Match RidgeForecastProvider._feature_row; observation at issue is excluded."""
    load, ambient = frame[signal], frame["t_amb"]
    features = pd.DataFrame(index=frame.index)
    features["load_latest"] = load.shift(1)
    features["load_mean_900s"] = load.shift(1).rolling(15).mean()
    features["load_mean_3600s"] = load.shift(1).rolling(60).mean()
    for lag in (86400, 604800):
        features[f"load_target_lag_{lag}s"] = load.shift((lag - lead_s) // 60)
    features["ambient_latest"] = ambient.shift(1)
    features["ambient_mean_3600s"] = ambient.shift(1).rolling(60).mean()
    target_time = features.index + pd.Timedelta(seconds=lead_s)
    seconds = target_time.hour * 3600 + target_time.minute * 60 + target_time.second
    for name, phase in (
        ("utc_time_of_day", seconds / 86400),
        ("utc_time_of_week", (target_time.dayofweek * 86400 + seconds) / 604800),
    ):
        features[f"{name}_sin"] = np.sin(2 * np.pi * phase)
        features[f"{name}_cos"] = np.cos(2 * np.pi * phase)
    return features.loc[:, FEATURE_NAMES]


def train_artifact(
    frame: pd.DataFrame,
    signal: str,
    cutoff: pd.Timestamp,
    *,
    source_hash: str,
    days: int = 14,
) -> dict:
    """Fit four direct horizon models using only observations strictly before cutoff."""
    cutoff = pd.Timestamp(cutoff)
    start = cutoff - pd.Timedelta(days=days)
    validate_source_window(frame, start - pd.Timedelta(days=7), cutoff)
    history = frame.loc[frame.index < cutoff]
    if history.empty or history.index[-1] != cutoff - pd.Timedelta(minutes=1):
        raise ValueError("Missing training observations immediately before evaluation")
    if history.index[0] > start - pd.Timedelta(days=7):
        raise ValueError("Insufficient history for seven-day lag features")
    if history[signal].max() > 1e-9:
        raise ValueError("Existing Ridge sign clipping cannot represent positive thermal injections")
    products = []
    for duration, lead in PRODUCTS:
        features = feature_frame(history, signal, lead)
        target = history[signal].rolling(duration // 60).mean().shift(-(duration // 60 - 1 + lead // 60))
        mask = (
            (history.index >= start)
            & (history.index + pd.Timedelta(seconds=duration + lead) <= cutoff)
            & (history.index.minute % 15 == 0)
        )
        joined = features.assign(target=target).loc[mask].dropna()
        if len(joined) < 100:
            raise ValueError(f"Insufficient complete training examples for {(duration, lead)}")
        x = joined.loc[:, FEATURE_NAMES].to_numpy()
        y = joined["target"].to_numpy()
        mean, scale = x.mean(axis=0), x.std(axis=0)
        scale = np.where(scale > 0, scale, 1.0)
        z = (x - mean) / scale
        intercept = float(y.mean())
        coefficients = np.linalg.solve(z.T @ z + np.eye(z.shape[1]), z.T @ (y - intercept))
        products.append(
            {
                "product_duration_s": duration,
                "lead_time_s": lead,
                "train_sample_count": len(joined),
                "first_issue_utc": joined.index[0].isoformat(),
                "last_issue_utc": joined.index[-1].isoformat(),
                "last_target_end_utc": (joined.index[-1] + pd.Timedelta(seconds=duration + lead)).isoformat(),
                "scaler_mean": mean.tolist(),
                "scaler_scale": scale.tolist(),
                "coefficients": coefficients.tolist(),
                "intercept": intercept,
            }
        )
    return {
        "schema_version": 1,
        "model_id": f"coupled-{signal}-ridge-{cutoff.strftime('%Y%m%d')}-v1",
        "estimator": "standardized_ridge",
        "ridge_alpha": 1.0,
        "source_sha256": source_hash,
        "target_signal": signal,
        "ambient_signal": "t_amb",
        "source_cadence_s": 60,
        "unit": "kW",
        "sign_convention": "negative_for_consumption",
        "scenario_origin_utc": frame.index[0].isoformat(),
        "train_start_utc": start.isoformat(),
        "training_cutoff_utc": cutoff.isoformat(),
        "training_observations_end_exclusive": cutoff.isoformat(),
        "feature_names": list(FEATURE_NAMES),
        "load_trailing_mean_windows_s": [900, 3600],
        "load_target_relative_lags_s": [86400, 604800],
        "ambient_trailing_mean_windows_s": [3600],
        "calendar_features": ["utc_time_of_day", "utc_time_of_week"],
        "future_weather_policy": "observed_at_issue_only",
        "output_constraint": "clip_to_demand_sign",
        "training_issue_stride_s": 900,
        "random_split": False,
        "products": products,
    }


def write_artifact(path: Path, artifact: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(path)
    path.write_text(json.dumps(artifact, indent=2, allow_nan=False) + "\n", encoding="utf-8")
