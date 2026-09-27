"""Storage and FMU initialization settings and episode sampling."""

from __future__ import annotations

import json
import math
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def validate_ranges(ranges: dict[str, list[float]]) -> None:
    """Require finite, ordered [minimum, maximum] pairs; equal bounds are fixed."""
    for name, bounds in ranges.items():
        if (
            not isinstance(bounds, list)
            or len(bounds) != 2
            or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in bounds)
            or bounds[0] > bounds[1]
        ):
            raise ValueError(f"Invalid range for {name!r}: expected finite [minimum, maximum].")


@dataclass(frozen=True)
class StorageInitialization:
    """Initialization in ``degC`` or ``Kelvin`` using one active method.

    ``fixed`` uses scalar ``values``; ``uniform`` independently draws each
    entry in ``ranges``; ``sample_csv_row`` draws one measured profile from
    ``path`` with ``columns_to_storage`` mapping CSV columns to storage names.
    Inactive fields are ignored to support ETA Ctrl's deep overrides.
    Relative paths are resolved against the use-case root.
    """

    method: str
    temperature_unit: str = "degC"
    fixed_values: dict[str, float] = field(default_factory=dict)
    ranges: dict[str, list[float]] = field(default_factory=dict)
    path: str | None = None
    columns_to_storage: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, config: dict[str, Any]) -> StorageInitialization:
        """Parse JSON's ``values`` field as explicitly named fixed temperatures."""
        fields = deepcopy(config)
        if "values" in fields:
            fields["fixed_values"] = fields.pop("values")
        return cls(**fields)

    def resolved(self, root: Path) -> dict[str, Any]:
        """Validate and return only fields used by the selected method."""
        if self.temperature_unit not in {"degC", "Kelvin"}:
            raise ValueError("temperature_unit must be 'degC' or 'Kelvin'.")
        result = {"method": self.method, "temperature_unit": self.temperature_unit}
        if self.method == "fixed":
            if not self.fixed_values or not all(
                isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                for value in self.fixed_values.values()
            ):
                raise ValueError("Fixed initialization requires finite scalar values.")
            result["values"] = deepcopy(self.fixed_values)
        elif self.method == "uniform":
            if not self.ranges:
                raise ValueError("Uniform initialization requires ranges.")
            validate_ranges(self.ranges)
            result["ranges"] = deepcopy(self.ranges)
        elif self.method == "sample_csv_row":
            if self.path is None:
                raise ValueError("sample_csv_row requires a path.")
            path = root / self.path
            if not path.is_file():
                raise FileNotFoundError(path)
            if not self.columns_to_storage or len(set(self.columns_to_storage.values())) != len(
                self.columns_to_storage
            ):
                raise ValueError("CSV columns_to_storage must map columns to distinct storage names.")
            result["path"] = str(path)
            result["columns_to_storage"] = deepcopy(self.columns_to_storage)
        else:
            raise ValueError(f"Unsupported storage initialization method: {self.method!r}.")
        return result


@dataclass(frozen=True)
class FmuParameters:
    """FMU baseline with ``fixed`` or independent ``uniform`` percentage changes.

    ``percent_change_range`` maps each parameter to [minimum, maximum] percent;
    [-5, 5] multiplies the baseline by a uniform value between 0.95 and 1.05.
    Unlisted parameters stay fixed. Draws use the environment RNG on every reset.
    """

    baseline_path: str
    distribution: str = "fixed"
    percent_change_range: dict[str, list[float]] = field(default_factory=dict)

    def resolved(self, root: Path) -> dict[str, Any]:
        if self.distribution not in {"fixed", "uniform"}:
            raise ValueError(f"Unsupported FMU distribution: {self.distribution!r}.")
        path = root / self.baseline_path
        baseline = json.loads(path.read_text(encoding="utf-8"))["fmu_parameters"]
        ranges = self.percent_change_range if self.distribution == "uniform" else {}
        validate_ranges(ranges)
        for name, bounds in ranges.items():
            if name not in baseline or bounds[0] <= -100:
                raise ValueError(f"Unknown FMU parameter or invalid percentage range: {name!r}.")
        return {
            "baseline_path": str(path),
            "distribution": self.distribution,
            "percent_change_range": deepcopy(ranges),
        }


class CsvStorageTemperatureSampler:
    """Uniformly sample complete storage profiles from valid CSV rows.

    ``sample_csv_row`` is the only supported CSV initialization method. The
    source uses semicolons and decimal commas, like HNHT episode CSVs. Each
    draw selects one row with replacement so all mapped observed temperatures
    remain together. Values are converted to Celsius before the simulation
    environment adds 273.15 for FMU initialization. The source row's index
    and optional ``time`` value are returned as provenance.
    """

    def __init__(self, path: Path, temperature_unit: str, columns_to_config: dict[str, str]) -> None:
        if temperature_unit not in {"degC", "Kelvin"}:
            raise ValueError("temperature_unit must be 'degC' or 'Kelvin'.")
        self.columns_to_config = columns_to_config
        data = pd.read_csv(path, sep=";", decimal=",")
        columns = list(self.columns_to_config)
        missing = sorted(set(columns) - set(data.columns))
        if missing:
            raise ValueError(f"Missing storage temperature columns in {path}: {missing}.")
        temperatures = data[columns].apply(pd.to_numeric, errors="coerce")
        valid = np.isfinite(temperatures.to_numpy()).all(axis=1)
        self.rows = data.loc[valid].reset_index(drop=True)
        self.temperatures = temperatures.loc[valid].reset_index(drop=True)
        self.source_indices = data.index[valid].to_numpy()
        self.temperature_unit = temperature_unit
        if self.rows.empty:
            raise ValueError(f"No complete storage temperature rows in {path}.")

    def sample(self, rng: np.random.Generator) -> tuple[dict[str, float], dict[str, str | int]]:
        """Return sampled degC temperatures and the selected source row."""
        row_index = int(rng.integers(len(self.rows)))
        values = self.temperatures.iloc[row_index]
        offset = 273.15 if self.temperature_unit == "Kelvin" else 0.0
        temperatures = {
            config_key: float(values[column]) - offset for column, config_key in self.columns_to_config.items()
        }
        source: dict[str, str | int] = {"row_index": int(self.source_indices[row_index])}
        if "time" in self.rows.columns:
            source["time"] = str(self.rows.iloc[row_index]["time"])
        return temperatures, source


@dataclass(frozen=True)
class StorageSample:
    """A complete profile in degC and optional CSV row provenance."""

    temperatures: dict[str, float]
    source: dict[str, str | int] | None = None

    def to_kelvin(self) -> dict[str, float]:
        """Convert sampled degC values to Kelvin for an FMU interface."""
        return {name: value + 273.15 for name, value in self.temperatures.items()}


class StorageTemperatureSampler:
    """Sample fixed, uniform, or complete CSV profiles with a supplied RNG.

    ``fixed`` consumes no random draws. ``uniform`` samples each storage
    independently. ``sample_csv_row`` samples a complete valid row uniformly
    with replacement, preserving measured relationships between temperatures.
    ``storage_names`` defines the physical storage names; CSV column mappings
    are supplied in the initialization config.
    """

    def __init__(self, config: StorageInitialization, root: Path, storage_names: set[str]) -> None:
        self.config = StorageInitialization.from_dict(config.resolved(root))
        self.csv_sampler = None
        if self.config.method == "sample_csv_row":
            if set(self.config.columns_to_storage.values()) != storage_names:
                raise ValueError("CSV mapping must include every storage exactly once.")
            self.csv_sampler = CsvStorageTemperatureSampler(
                Path(self.config.path), self.config.temperature_unit, self.config.columns_to_storage
            )
        else:
            fields = self.config.fixed_values if self.config.method == "fixed" else self.config.ranges
            if set(fields) != storage_names:
                raise ValueError("Storage names must match the use-case storage mapping exactly.")

    def sample(self, rng: np.random.Generator) -> StorageSample:
        """Return one profile; use EtaCtrl's existing seeded environment RNG."""
        if self.csv_sampler is not None:
            temperatures, source = self.csv_sampler.sample(rng)
            return StorageSample(temperatures, source)
        values = (
            self.config.fixed_values
            if self.config.method == "fixed"
            else {name: float(rng.uniform(*bounds)) for name, bounds in self.config.ranges.items()}
        )
        offset = 273.15 if self.config.temperature_unit == "Kelvin" else 0.0
        return StorageSample({name: float(value) - offset for name, value in values.items()})


class FmuParameterSampler:
    """Sample baseline FMU parameters with ``fixed`` or ``uniform`` distribution.

    Uniform changes are independent percentages per named parameter, drawn at
    each reset: [-5, 5] means 95% to 105% of baseline. Unlisted parameters stay
    fixed. Fixed distribution consumes no random draws. Both methods load the
    baseline once and use the caller's RNG, without additional seeds.
    """

    def __init__(self, config: FmuParameters, root: Path) -> None:
        self.config = FmuParameters(**config.resolved(root))
        self.baseline = json.loads(Path(self.config.baseline_path).read_text(encoding="utf-8"))["fmu_parameters"]

    def sample(self, rng: np.random.Generator) -> dict[str, float]:
        """Return a fresh parameter mapping; never modify the baseline file."""
        sampled = dict(self.baseline)
        for name, bounds in self.config.percent_change_range.items():
            sampled[name] = float(self.baseline[name]) * (1 + float(rng.uniform(*bounds)) / 100)
        return sampled
