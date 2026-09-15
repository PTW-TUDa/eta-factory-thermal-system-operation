"""Run the pre-registered DI-0/DI-1/DI-3 HNHT holdout evaluation."""

from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.evaluate import (
    CLEARING_ORDERS,
    FORECAST_PROVIDERS,
    PRICE_REGIMES,
    PRODUCT_PORTFOLIOS,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

SECONDS_PER_DAY = 86400
CONFIG_PATH = Path(__file__).with_name("holdout_config.json")
EVALUATE_MODULE = "eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.evaluate"


class HoldoutConfigError(ValueError):
    """Raised when the pre-registered experiment is inconsistent."""


def _parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise HoldoutConfigError(f"timestamp must include a timezone: {value}")
    return parsed.astimezone(UTC)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class EvaluationWindow:
    id: str
    start: datetime
    end: datetime

    @property
    def duration_days(self) -> int:
        seconds = (self.end - self.start).total_seconds()
        if seconds <= 0 or seconds % SECONDS_PER_DAY:
            raise HoldoutConfigError(f"{self.id} must have a positive whole-day duration")
        return int(seconds // SECONDS_PER_DAY)

    def overlaps(self, other: EvaluationWindow) -> bool:
        return self.start < other.end and other.start < self.end

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "start": _format_timestamp(self.start), "end": _format_timestamp(self.end)}


@dataclass(frozen=True)
class ForecastMode:
    id: str
    provider: str
    role: str


@dataclass(frozen=True)
class EvaluationRun:
    window: EvaluationWindow
    mode: ForecastMode

    @property
    def run_id(self) -> str:
        return f"{self.window.id.lower()}_{self.mode.id.lower().replace('-', '')}"


@dataclass(frozen=True)
class ExperimentConfig:
    raw: dict[str, Any]
    path: Path
    windows: tuple[EvaluationWindow, ...]
    references: tuple[EvaluationWindow, ...]
    modes: tuple[ForecastMode, ...]

    @property
    def experiment_id(self) -> str:
        return str(self.raw["experiment_id"])

    @property
    def maximum_forecast_horizon_s(self) -> int:
        return max(
            product["duration_s"] + lead for product in self.raw["market_products"] for lead in product["lead_times_s"]
        )

    def expand_runs(self) -> tuple[EvaluationRun, ...]:
        return tuple(EvaluationRun(window, mode) for window in self.windows for mode in self.modes)


def _windows(values: list[dict[str, str]]) -> tuple[EvaluationWindow, ...]:
    return tuple(
        EvaluationWindow(item["id"], _parse_timestamp(item["start"]), _parse_timestamp(item["end"])) for item in values
    )


def load_config(path: Path = CONFIG_PATH) -> ExperimentConfig:
    raw = json.loads(path.read_text(encoding="utf-8"))
    windows = _windows(raw["evaluation_windows"])
    references = _windows(raw["reference_windows"])
    modes = tuple(ForecastMode(**item) for item in raw["forecast_modes"])
    config = ExperimentConfig(raw, path, windows, references, modes)
    _validate_config(config)
    return config


def _validate_config(config: ExperimentConfig) -> None:
    for name, values in (("window", config.windows), ("mode", config.modes)):
        ids = [value.id for value in values]
        if len(ids) != len(set(ids)):
            raise HoldoutConfigError(f"duplicate {name} ids")
    for index, window in enumerate(config.windows):
        _ = window.duration_days
        if any(window.overlaps(other) for other in config.windows[index + 1 :]):
            raise HoldoutConfigError(f"evaluation window {window.id} overlaps another evaluation window")
        if any(window.overlaps(reference) for reference in config.references):
            raise HoldoutConfigError(f"evaluation window {window.id} overlaps a reference window")
    if any(mode.provider not in FORECAST_PROVIDERS for mode in config.modes):
        raise HoldoutConfigError("unsupported forecast provider")
    raw = config.raw
    if raw["product_portfolio"] not in PRODUCT_PORTFOLIOS:
        raise HoldoutConfigError("unsupported product portfolio")
    if raw["clearing_order"] not in CLEARING_ORDERS or raw["price_regime"] not in PRICE_REGIMES:
        raise HoldoutConfigError("unsupported market configuration")
    actual_products = tuple((item["duration_s"], tuple(item["lead_times_s"])) for item in raw["market_products"])
    if actual_products != PRODUCT_PORTFOLIOS[raw["product_portfolio"]]:
        raise HoldoutConfigError("market_products do not match product_portfolio")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _verified_file(root: Path, relative: str, expected_hash: str) -> Path:
    path = root / relative
    if not path.is_file():
        raise FileNotFoundError(path)
    actual_hash = _sha256(path)
    if actual_hash.lower() != expected_hash.lower():
        raise HoldoutConfigError(f"SHA-256 mismatch for {path}: {actual_hash}")
    return path


def _git_head(repo_root: Path) -> str:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo_root, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def validate_inputs(config: ExperimentConfig, repo_root: Path) -> dict[str, str]:
    root = HNHT_ROOT
    scenario = _verified_file(root, config.raw["scenario"], config.raw["scenario_sha256"])
    model = _verified_file(root, config.raw["model_artifact"], config.raw["model_artifact_sha256"])
    fmu = _verified_file(root, config.raw["fmu_artifact"], config.raw["fmu_artifact_sha256"])
    start, end = _scenario_bounds(scenario)
    for window in config.windows:
        required_start = window.start - timedelta(seconds=config.raw["minimum_history_s"])
        required_end = window.end + timedelta(seconds=config.maximum_forecast_horizon_s)
        if start > required_start or end < required_end:
            raise HoldoutConfigError(f"scenario coverage is insufficient for {window.id}")
    return {
        "eftso_commit": _git_head(repo_root),
        "scenario_sha256": _sha256(scenario),
        "model_artifact_sha256": _sha256(model),
        "fmu_artifact_sha256": _sha256(fmu),
    }


def _scenario_bounds(path: Path) -> tuple[datetime, datetime]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        if not reader.fieldnames:
            raise HoldoutConfigError("scenario CSV has no header")
        time_column = next((name for name in reader.fieldnames if name.lower() in {"time", "timestamp"}), None)
        if time_column is None:
            time_column = next((name for name in reader.fieldnames if name.lower().startswith("time ")), None)
        if time_column is None:
            raise HoldoutConfigError("scenario CSV has no time or timestamp column")
        first: datetime | None = None
        last: datetime | None = None
        for row in reader:
            value = datetime.fromisoformat(row[time_column]).replace(tzinfo=UTC)
            first = first or value
            last = value
    if first is None or last is None:
        raise HoldoutConfigError("scenario CSV is empty")
    return first, last
