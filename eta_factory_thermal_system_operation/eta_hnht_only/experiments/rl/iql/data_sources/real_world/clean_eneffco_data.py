"""Filter EnEffCo measurements and forward-fill invalid values."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world import (
    aggregate_eneffco_data,
    plot_eneffco_data,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CleaningResult:
    """Hold cleaned values and ephemeral diagnostics used by the PDF report."""

    data: pd.DataFrame
    invalid_masks: dict[str, pd.Series]
    error_masks: dict[str, dict[str, pd.Series]]
    report_details: dict[str, tuple[str, ...]]


def _format_range(values: pd.Series) -> str:
    """Format the observed finite range for the cleaning report."""
    finite_values = values.dropna()
    if finite_values.empty:
        return "not available"
    return f"{finite_values.min():g} to {finite_values.max():g}"


def _filter_excessive_changes(
    values: pd.Series,
    point_invalid: pd.Series,
    elapsed_minutes: pd.Series,
    max_change_per_minute: float,
) -> tuple[pd.Series, pd.Series]:
    """Compare each candidate with the previous cleaned value."""
    filtered = values.to_numpy(dtype=float, copy=True)
    invalid = point_invalid.to_numpy(dtype=bool)
    elapsed = elapsed_minutes.to_numpy(dtype=float)
    excessive_change = np.zeros(len(values), dtype=bool)
    previous_cleaned: float | None = None
    for position in range(len(filtered)):
        if invalid[position]:
            if previous_cleaned is not None:
                filtered[position] = previous_cleaned
            continue

        candidate = filtered[position]
        if previous_cleaned is not None:
            allowed_change = max_change_per_minute * elapsed[position]
            if abs(candidate - previous_cleaned) > allowed_change:
                excessive_change[position] = True
                filtered[position] = previous_cleaned
                continue
        previous_cleaned = candidate
    return (
        pd.Series(filtered, index=values.index, name=values.name),
        pd.Series(excessive_change, index=values.index),
    )


def clean_eneffco_data(data: pd.DataFrame, signals: list[aggregate_eneffco_data.EneffcoSignal]) -> CleaningResult:
    """Apply catalog filters and forward-fill every invalid measurement.

    Missing, non-numeric, out-of-range, and excessive-change values are
    invalid. Forward filling cannot replace invalid values at the beginning of
    a series, so those remain missing and are reported as such.
    """
    if not isinstance(data.index, pd.DatetimeIndex):
        raise ValueError("EnEffCo data must have a DatetimeIndex")
    if data.index.has_duplicates:
        raise ValueError("EnEffCo timestamps must be unique before cleaning")
    if not data.index.is_monotonic_increasing:
        data = data.sort_index()

    signal_by_name = {signal.output_name: signal for signal in signals}
    cleaned = data.copy()
    invalid_masks: dict[str, pd.Series] = {}
    error_masks: dict[str, dict[str, pd.Series]] = {}
    report_details: dict[str, tuple[str, ...]] = {}
    elapsed_minutes = data.index.to_series().diff().dt.total_seconds().div(60)

    for column_name in data.columns:
        signal = signal_by_name.get(column_name)
        if signal is None:
            logger.warning("No cleaning configuration for %s; values are only forward-filled.", column_name)
            numeric = pd.to_numeric(data[column_name], errors="coerce")
            invalid = numeric.isna()
            cleaned[column_name] = numeric.ffill()
            invalid_masks[column_name] = invalid
            error_masks[column_name] = {
                "missing_or_non_numeric": invalid,
                "outside_valid_range": pd.Series(False, index=data.index),
                "excessive_change": pd.Series(False, index=data.index),
            }
            report_details[column_name] = (f"Filtered values: {int(invalid.sum()):,}",)
            continue
        if signal.dtype not in {"float", "bool"}:
            raise ValueError(f"Unsupported dtype {signal.dtype!r} for {column_name}")

        numeric = pd.to_numeric(data[column_name], errors="coerce")
        missing = numeric.isna()
        below_min = pd.Series(False, index=data.index)
        above_max = pd.Series(False, index=data.index)
        if signal.valid_min is not None:
            below_min = numeric < signal.valid_min
        if signal.valid_max is not None:
            above_max = numeric > signal.valid_max

        point_invalid = missing | below_min | above_max
        filtered = numeric.mask(point_invalid)
        if signal.max_change_per_minute is None:
            cleaned[column_name] = filtered.ffill()
            excessive_change = pd.Series(False, index=data.index)
        else:
            filtered, excessive_change = _filter_excessive_changes(
                filtered,
                point_invalid,
                elapsed_minutes,
                signal.max_change_per_minute,
            )
            cleaned[column_name] = filtered

        invalid = point_invalid | excessive_change
        invalid_masks[column_name] = invalid
        error_masks[column_name] = {
            "missing_or_non_numeric": missing,
            "outside_valid_range": below_min | above_max,
            "excessive_change": excessive_change,
        }
        report_details[column_name] = (
            "Filter results",
            f"Observed raw range: {_format_range(numeric)}",
            f"Cleaned range: {_format_range(cleaned[column_name])}",
            f"Original missing/non-numeric: {int(missing.sum()):,}",
            f"Below minimum: {int(below_min.sum()):,}",
            f"Above maximum: {int(above_max.sum()):,}",
            f"Excessive change: {int(excessive_change.sum()):,}",
            f"Filtered total: {int(invalid.sum()):,}",
            f"Forward-filled: {int((invalid & cleaned[column_name].notna()).sum()):,}",
            f"Remaining missing: {int(cleaned[column_name].isna().sum()):,}",
        )

    return CleaningResult(cleaned, invalid_masks, error_masks, report_details)


def main() -> None:
    """Clean the aggregated EnEffCo CSV and create its PDF report."""
    directory = Path(__file__).parent
    data_directory = directory / "data"
    reports_directory = directory / "reports"
    signal_catalog_path = directory / "eneffco_signals.csv"
    input_path = data_directory / "01_eneffco_raw.csv"
    output_path = data_directory / "02_eneffco_cleaned.csv"
    report_path = reports_directory / "02_eneffco_cleaned.pdf"

    signals = aggregate_eneffco_data.load_signal_catalog(signal_catalog_path)
    raw_data = plot_eneffco_data.load_eneffco_data(input_path)
    result = clean_eneffco_data(raw_data, signals)
    aggregate_eneffco_data.save_aggregated_data(result.data, output_path)
    plot_eneffco_data.create_catalog_report(
        result.data,
        report_path,
        signal_catalog_path,
        error_masks=result.error_masks,
        extra_details=result.report_details,
        include_filter_details=True,
    )
    logger.info("Cleaned %s rows and wrote %s.", len(result.data), output_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
