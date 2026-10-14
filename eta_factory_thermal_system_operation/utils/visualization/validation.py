"""Unit, identity and phase validation without importing a use case."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from .contracts import SignalSpec

UNIT_KINDS = {
    "power": {"kW"},
    "interval_energy": {"kWh"},
    "cumulative_energy": {"kWh"},
    "temperature": {"degC", "K"},
    "temperature_error": {"K"},
    "price": {"EUR/kWh"},
    "cost": {"EUR"},
    "boolean": {"1"},
    "emissions": {"kgCO2"},
    "dimensionless": {"1", "%"},
    "duration": {"s", "h"},
}
STAGES = {"REQUESTED", "WRITTEN", "SELECTED", "PHYSICAL", "EXOGENOUS", "DERIVED", "REPLAYED"}


def validate_signal(spec: SignalSpec) -> None:
    if spec.unit not in UNIT_KINDS.get(spec.quantity_kind, set()):
        raise ValueError(f"Incompatible quantity kind/unit: {spec.quantity_kind}/{spec.unit}")
    if spec.stage not in STAGES or not spec.timestamp_phase or not spec.evidence_kind:
        raise ValueError("Signal requires an explicit stage, time phase and evidence origin")
    if spec.stage == "SELECTED" and spec.evidence_kind not in {"measured", "alias"}:
        raise ValueError("SELECTED requires measured readback or a verified alias, never backfill")


def require_columns(frame: pd.DataFrame, columns: tuple[str, ...]) -> None:
    missing = sorted(set(columns) - set(frame.columns))
    if missing:
        raise ValueError(f"Missing required plotting columns: {missing}")


def validate_frame(frame, required, identity, specs) -> None:
    require_columns(frame, required)
    if identity:
        if frame[list(identity)].isna().any().any() or frame.duplicated(list(identity)).any():
            raise ValueError("Missing or duplicated view identity")
        ordered = frame.sort_values(list(identity), kind="stable").reset_index(drop=True)
        if not frame.reset_index(drop=True).equals(ordered):
            raise ValueError("Plotting view must be sorted by its identity/time")
    for column, spec in specs.items():
        validate_signal(spec)
        if column not in frame:
            raise ValueError(f"SignalSpec has no matching column: {column}")
        values = pd.to_numeric(frame[column], errors="raise").dropna()
        if not np.isfinite(values.to_numpy(dtype=float)).all():
            raise ValueError(f"Infinite signal values: {column}")
        if spec.quantity_kind == "boolean" and not values.isin([0, 1]).all():
            raise ValueError(f"Boolean signal is not binary: {column}")
    validate_clock(frame)


def validate_clock(frame) -> None:
    for column in ("issue_s", "start_s", "end_s", "duration_s", "lead_s", "time_s", "endpoint_s"):
        if column in frame and not np.isfinite(frame[column].to_numpy(dtype=float)).all():
            raise ValueError(f"Missing or nonfinite clock: {column}")
    if "lead_s" in frame and (frame.lead_s < 0).any():
        raise ValueError("Product lead must be nonnegative")
    if "duration_s" in frame and (frame.duration_s <= 0).any():
        raise ValueError("Product duration must be positive")
    if {"start_s", "end_s"} <= set(frame) and (frame.end_s <= frame.start_s).any():
        raise ValueError("Empty or reversed delivery intervals")
    if {"issue_s", "duration_s", "lead_s", "start_s", "end_s"} <= set(frame) and (
        not np.allclose(frame.start_s, frame.issue_s + frame.lead_s, atol=1e-9, rtol=0)
        or not np.allclose(frame.end_s - frame.start_s, frame.duration_s, atol=1e-9, rtol=0)
    ):
        raise ValueError("Forecast issue, lead and delivery window disagree")


def require_spec(view, column: str, unit: str, stage: str | None = None, *, kind: str | None = None) -> None:
    spec = view.specs.get(column)
    if (
        spec is None
        or spec.unit != unit
        or (stage is not None and spec.stage != stage)
        or (kind is not None and spec.quantity_kind != kind)
    ):
        raise ValueError(f"Expected {column}: unit {unit}, stage {stage}")


def select(frame: pd.DataFrame, **filters) -> pd.DataFrame:
    result = frame.copy(deep=True)
    for key, value in filters.items():
        if value is not None:
            result = result[result[key].isin(value) if isinstance(value, (tuple, list)) else result[key] == value]
    return result


def episode_intervals(episode: pd.DataFrame, sampling_time_s: float, duration_s: float) -> pd.DataFrame:
    """Reset is an anchor, never an operating interval or a legacy hour join."""
    if sampling_time_s <= 0:
        raise ValueError("Sampling time must be positive")
    count = round(duration_s / sampling_time_s)
    if count * sampling_time_s != duration_s or len(episode) != count + 1:
        raise ValueError("Episode must contain reset plus exactly the completed control endpoints")
    result = episode.iloc[1:].copy().reset_index(drop=True)
    result["time_s"] = np.arange(count) * sampling_time_s
    result["endpoint_s"] = result.time_s + sampling_time_s
    return result
