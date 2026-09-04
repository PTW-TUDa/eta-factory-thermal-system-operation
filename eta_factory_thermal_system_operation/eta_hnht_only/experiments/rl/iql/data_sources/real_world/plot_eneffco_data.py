"""Create PDF reports for EnEffCo preprocessing stages."""

from __future__ import annotations

import argparse
import csv
import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Patch

logger = logging.getLogger(__name__)

ERROR_STYLES = {
    "missing_or_non_numeric": ("Missing/non-numeric", "tab:red"),
    "outside_valid_range": ("Outside min/max", "tab:orange"),
    "excessive_change": ("Excessive change", "tab:purple"),
}


DERIVED_UNITS = {
    "all_columns_available": "bool",
    "Strategy_localState_bAlgorithmPermission_HNHT": "bool",
    "bProductionModeActivated": "bool",
    "bHeatingModeActivated": "bool",
    "HNHT_VSIStorageSystem_localState_bLoading": "bool",
    "HNHT_CHP1System_CHP_runtime": "h",
    "HNHT_CHP2System_CHP_runtime": "h",
    "total_thermal_load": "kW",
    "absolute_temperature_error": "degC",
    "hnht_electricity_consumption": "kW",
    "eta_without_hnht_electric_power": "kW",
    "hnht_gas_consumption": "kW",
    "price_electricity_00h": "EUR/kWh",
    "feed_in_tariff": "EUR/kWh",
    "chp_remuneration_self_consumption": "EUR/kWh",
    "price_gas_00h": "EUR/kWh",
}
DERIVED_NOTES = {
    "all_columns_available": "true only when every column is present and passes its configured filters",
    "Strategy_localState_bAlgorithmPermission_HNHT": "derived algorithm permission",
    "bProductionModeActivated": "renamed production-mode observation",
    "bHeatingModeActivated": "scenario value aligned to measurement time",
    "HNHT_VSIStorageSystem_localState_bLoading": "derived from PU305 status",
    "HNHT_CHP1System_CHP_runtime": "derived consecutive CHP runtime",
    "HNHT_CHP2System_CHP_runtime": "derived consecutive CHP runtime",
    "total_thermal_load": "derived sum of the three HNHT thermal loads",
    "absolute_temperature_error": "derived lower deviation from the active target temperature",
    "hnht_electricity_consumption": "derived HNHT net electrical power",
    "eta_without_hnht_electric_power": "derived factory power without HNHT",
    "hnht_gas_consumption": "derived total HNHT gas power",
    "price_electricity_00h": "scenario value aligned to measurement time",
    "feed_in_tariff": "scenario value aligned to measurement time",
    "chp_remuneration_self_consumption": "scenario value aligned to measurement time",
    "price_gas_00h": "scenario value aligned to measurement time",
}


def load_catalog_metadata(signal_catalog_path: Path) -> dict[str, dict[str, str]]:
    """Return catalog rows keyed by output column name."""
    with signal_catalog_path.open(encoding="utf-8-sig", newline="") as file:
        return {
            row["output_name"].strip(): {key: (value or "").strip() for key, value in row.items()}
            for row in csv.DictReader(file, delimiter=";")
            if row.get("output_name")
        }


def load_units(signal_catalog_path: Path) -> dict[str, str]:
    """Return the unit recorded for each output column in the signal catalog."""
    return {name: row["unit"] for name, row in load_catalog_metadata(signal_catalog_path).items() if row["unit"]}


def load_notes(signal_catalog_path: Path) -> dict[str, str]:
    """Return the note recorded for each output column in the signal catalog."""
    return {name: row["note"] for name, row in load_catalog_metadata(signal_catalog_path).items() if row["note"]}


def _catalog_filter_details(metadata: dict[str, str]) -> tuple[str, ...]:
    valid_min = metadata.get("valid_min") or "not applied"
    valid_max = metadata.get("valid_max") or "not applied"
    max_change = metadata.get("max_change_per_minute") or "not applied"
    return (
        "Applied filters",
        "Missing/non-numeric: forward fill",
        f"Data type: {metadata.get('dtype') or 'float'}",
        f"Valid minimum: {valid_min}",
        f"Valid maximum: {valid_max}",
        f"Max. change/min: {max_change}",
        f"Required for: {metadata.get('required_for') or '-'}",
    )


def add_all_columns_available(data: pd.DataFrame) -> pd.DataFrame:
    """Add a boolean column that is true only when every source column is available."""
    result = data.copy()
    result["all_columns_available"] = result.notna().all(axis=1)
    return result


def missing_intervals(index: pd.DatetimeIndex, missing: pd.Series) -> Iterator[tuple[pd.Timestamp, pd.Timestamp]]:
    """Yield contiguous missing-data intervals, extending the final interval by one sample."""
    if index.empty:
        return

    sample_interval = index.to_series().diff().median()
    if pd.isna(sample_interval) or sample_interval <= pd.Timedelta(0):
        sample_interval = pd.Timedelta(minutes=1)

    is_missing = missing.to_numpy(dtype=bool)
    start: pd.Timestamp | None = None
    for position, missing_value in enumerate(is_missing):
        if missing_value and start is None:
            start = index[position]
        if start is not None and (not missing_value or position == len(is_missing) - 1):
            end = index[position] if not missing_value else index[position] + sample_interval
            yield start, end
            start = None


def _plot_missing_intervals(axis: plt.Axes, index: pd.DatetimeIndex, missing: pd.Series) -> None:
    for interval_number, (start, end) in enumerate(missing_intervals(index, missing)):
        label = "Missing data (NaN)" if interval_number == 0 else None
        axis.axvspan(start, end, color="tab:red", alpha=0.18, linewidth=0, label=label)


def _plot_error_intervals(
    axis: plt.Axes,
    index: pd.DatetimeIndex,
    error_masks: dict[str, pd.Series],
) -> list[Patch]:
    """Draw rasterized background bands and return compact legend handles."""
    legend_handles: list[Patch] = []
    for reason, (label, color) in ERROR_STYLES.items():
        mask = error_masks.get(reason)
        if mask is None:
            continue
        aligned = mask.reindex(index, fill_value=False).astype(bool)
        if not aligned.any():
            continue
        intervals = list(missing_intervals(index, aligned))
        ranges = [(mdates.date2num(start), mdates.date2num(end) - mdates.date2num(start)) for start, end in intervals]
        axis.broken_barh(
            ranges,
            (0, 1),
            transform=axis.get_xaxis_transform(),
            facecolors=color,
            alpha=0.18,
            linewidth=0,
            rasterized=True,
        )
        legend_handles.append(Patch(facecolor=color, alpha=0.18, label=label))
    return legend_handles


def _configure_datetime_axis(axis: plt.Axes, index: pd.DatetimeIndex) -> None:
    """Use stable date limits and ticks independent of missing-data spans."""
    if index.empty:
        return
    locator = mdates.AutoDateLocator(minticks=5, maxticks=9, interval_multiples=True)
    axis.xaxis.set_major_locator(locator)
    axis.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    axis.set_xlim(index.min(), index.max())


def _analysis_text(total: int, missing_count: int, note: str, details: tuple[str, ...] = ()) -> str:
    missing_percentage = 100.0 * missing_count / total if total else 0.0
    return "\n".join(
        (
            "Data completeness",
            f"Total timestamps: {total:,}",
            f"Available: {total - missing_count:,}",
            f"Missing: {missing_count:,} ({missing_percentage:.2f}%)",
            "",
            *details,
            "",
            f"Note: {note}",
        )
    )


def _plot_column(
    pdf: PdfPages,
    index: pd.DatetimeIndex,
    column_name: str,
    values: pd.Series,
    unit: str,
    note: str,
    missing: pd.Series | None = None,
    details: tuple[str, ...] = (),
    reference_values: pd.Series | None = None,
    error_masks: dict[str, pd.Series] | None = None,
) -> None:
    missing = values.isna() if missing is None else missing
    figure, (axis, analysis_axis) = plt.subplots(
        1,
        2,
        figsize=(16, 6),
        gridspec_kw={"width_ratios": [4, 1]},
    )
    numeric_values = pd.to_numeric(values, errors="coerce")
    if reference_values is not None:
        numeric_reference = pd.to_numeric(reference_values, errors="coerce")
        axis.plot(index, numeric_reference, color="0.7", linewidth=0.7, label="Raw", rasterized=True)
    if pd.api.types.is_bool_dtype(values):
        axis.step(index, values.astype(int), where="post", color="tab:blue", label="Value", rasterized=True)
        axis.set_ylim(-0.1, 1.1)
    else:
        label = "Cleaned" if reference_values is not None else "Value"
        axis.plot(index, numeric_values, color="tab:blue", linewidth=0.8, label=label, rasterized=True)
    if error_masks is None:
        _plot_missing_intervals(axis, index, missing)
        error_legend_handles: list[Patch] = []
    else:
        error_legend_handles = _plot_error_intervals(axis, index, error_masks)
    axis.set(title=column_name, xlabel="Datetime", ylabel=f"Value in {unit}")
    _configure_datetime_axis(axis, index)
    axis.grid(alpha=0.25)
    if reference_values is not None:
        finite_values = numeric_values.dropna()
        if not finite_values.empty:
            lower, upper = finite_values.quantile([0.001, 0.999])
            span = float(upper - lower)
            margin = 0.05 * span if span > 0 else max(0.05 * abs(float(lower)), 0.1)
            axis.set_ylim(float(lower) - margin, float(upper) + margin)
    handles, labels = axis.get_legend_handles_labels()
    handles.extend(error_legend_handles)
    labels.extend(handle.get_label() for handle in error_legend_handles)
    if handles:
        axis.legend(handles, labels, loc="best")

    analysis_axis.axis("off")
    analysis_axis.text(
        0,
        0.95,
        _analysis_text(len(index), int(missing.sum()), note, details),
        va="top",
        fontsize=10,
        wrap=True,
    )
    figure.tight_layout()
    pdf.savefig(figure)
    plt.close(figure)


def create_transition_filtering_summary(
    error_masks: dict[str, dict[str, pd.Series]],
    index: pd.DatetimeIndex,
    sampling_time_seconds: int | None = None,
) -> dict[str, Any]:
    """Summarize row errors as sequential, mutually exclusive transition losses."""
    if sampling_time_seconds is not None:
        if sampling_time_seconds <= 0:
            raise ValueError("sampling_time_seconds must be positive")
        frequency = pd.Timedelta(seconds=sampling_time_seconds)
        sampled_index = pd.date_range(index[0].ceil(frequency), index[-1], freq=frequency)
    else:
        sampled_index = index
    total = max(len(sampled_index) - 1, 0)
    remaining = pd.Series(True, index=sampled_index[:-1])
    stages: list[dict[str, int | float | str]] = []
    for reason, (label, _) in ERROR_STYLES.items():
        row_error = pd.Series(False, index=sampled_index)
        if reason == "missing_or_non_numeric":
            row_error |= ~sampled_index.isin(index)
        for column_masks in error_masks.values():
            mask = column_masks.get(reason)
            if mask is not None:
                row_error |= mask.reindex(sampled_index, fill_value=False).astype(bool)
        transition_error = row_error.iloc[:-1].to_numpy() | row_error.iloc[1:].to_numpy()
        excluded = remaining & transition_error
        excluded_count = int(excluded.sum())
        remaining &= ~transition_error
        stages.append(
            {
                "reason": reason,
                "label": label,
                "excluded_transitions": excluded_count,
                "percent_of_potential": 100.0 * excluded_count / total if total else 0.0,
                "remaining_transitions": int(remaining.sum()),
            }
        )

    valid = int(remaining.sum())
    return {
        "transition_definition": (
            "Two consecutive sampled timestamps; an error in any column at either endpoint invalidates the transition."
        ),
        "sampling_time_seconds": sampling_time_seconds,
        "exclusion_order": list(ERROR_STYLES),
        "potential_transitions": total,
        "stages": stages,
        "valid_transitions": valid,
        "valid_percent": 100.0 * valid / total if total else 0.0,
        "per_column_error_counts": {
            column: {reason: int(mask.reindex(index, fill_value=False).sum()) for reason, mask in masks.items()}
            for column, masks in error_masks.items()
        },
    }


def save_transition_filtering_summary(summary: dict[str, Any], output_path: Path) -> Path:
    """Write the filtering audit in a machine-readable form."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return output_path


def _plot_transition_filtering_summary(pdf: PdfPages, summary: dict[str, Any]) -> None:
    """Add a compact 100% stacked bar showing transition exclusions."""
    total = int(summary["potential_transitions"])
    stages = summary["stages"]
    labels = [stage["label"] for stage in stages] + ["Valid transitions"]
    counts = [int(stage["excluded_transitions"]) for stage in stages] + [int(summary["valid_transitions"])]
    colors = [ERROR_STYLES[str(stage["reason"])][1] for stage in stages] + ["tab:green"]

    figure, axis = plt.subplots(figsize=(12, 4.5))
    left = 0.0
    for label, count, color in zip(labels, counts, colors, strict=True):
        percentage = 100.0 * count / total if total else 0.0
        axis.barh([0], [percentage], left=left, color=color, label=f"{label}: {count:,} ({percentage:.2f}%)")
        if percentage >= 5:
            axis.text(left + percentage / 2, 0, f"{percentage:.1f}%", ha="center", va="center", color="white")
        left += percentage
    axis.set(xlim=(0, 100), xlabel="Share of potentially available transitions (%)", yticks=[])
    axis.set_title(f"Transition filtering across all columns ({total:,} potential transitions)")
    axis.grid(axis="x", alpha=0.25)
    axis.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=2)
    figure.tight_layout()
    pdf.savefig(figure)
    plt.close(figure)


def create_eneffco_report(
    data: pd.DataFrame,
    output_path: Path,
    units: dict[str, str],
    notes: dict[str, str] | None = None,
    details: dict[str, tuple[str, ...]] | None = None,
    reference_data: pd.DataFrame | None = None,
    error_masks: dict[str, dict[str, pd.Series]] | None = None,
    filtering_summary: dict[str, Any] | None = None,
) -> Path:
    """Write one PDF page per data column plus combined availability."""
    if not isinstance(data.index, pd.DatetimeIndex):
        raise ValueError("EnEffCo data must have a DatetimeIndex")
    if reference_data is not None and not reference_data.index.equals(data.index):
        raise ValueError("Reference and report data must use the same timestamps")

    notes = {} if notes is None else notes
    details = {} if details is None else details
    error_masks = {} if error_masks is None else error_masks
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(output_path) as pdf:
        if filtering_summary is not None:
            _plot_transition_filtering_summary(pdf, filtering_summary)
        for column_name in data.columns:
            _plot_column(
                pdf,
                data.index,
                column_name,
                data[column_name],
                units.get(column_name, "-"),
                notes.get(column_name, "-"),
                details=details.get(column_name, ()),
                reference_values=None if reference_data is None else reference_data[column_name],
                error_masks=error_masks.get(column_name),
            )

        if error_masks:
            combined_error_masks = {
                reason: pd.concat(
                    [
                        masks.get(reason, pd.Series(False, index=data.index)).reindex(data.index, fill_value=False)
                        for masks in error_masks.values()
                    ],
                    axis=1,
                ).any(axis=1)
                for reason in ERROR_STYLES
            }
            all_available = ~pd.concat(combined_error_masks.values(), axis=1).any(axis=1)
        else:
            combined_error_masks = None
            all_available = add_all_columns_available(data)["all_columns_available"]
        _plot_column(
            pdf,
            data.index,
            "all_columns_available",
            all_available,
            DERIVED_UNITS["all_columns_available"],
            DERIVED_NOTES["all_columns_available"],
            missing=~all_available,
            error_masks=combined_error_masks,
        )
    return output_path


def create_catalog_report(
    data: pd.DataFrame,
    output_path: Path,
    signal_catalog_path: Path,
    *,
    reference_data: pd.DataFrame | None = None,
    error_masks: dict[str, dict[str, pd.Series]] | None = None,
    extra_details: dict[str, tuple[str, ...]] | None = None,
    include_filter_details: bool = False,
    filtering_summary: dict[str, Any] | None = None,
) -> Path:
    """Create a report using units, notes, and filter rules from the catalog."""
    metadata = load_catalog_metadata(signal_catalog_path)
    details = {name: _catalog_filter_details(row) for name, row in metadata.items()} if include_filter_details else {}
    for name, extra in (extra_details or {}).items():
        details[name] = (*details.get(name, ()), "", *extra)
    return create_eneffco_report(
        data,
        output_path,
        {**{name: row["unit"] for name, row in metadata.items()}, **DERIVED_UNITS},
        {**{name: row["note"] for name, row in metadata.items()}, **DERIVED_NOTES},
        details,
        reference_data,
        error_masks,
        filtering_summary,
    )


def load_eneffco_data(input_path: Path) -> pd.DataFrame:
    """Load a semicolon-separated EnEffCo preprocessing CSV file."""
    return pd.read_csv(input_path, sep=";", decimal=",", index_col="time", parse_dates=True)


def main() -> None:
    """Create the default report for the locally downloaded EnEffCo data."""
    directory = Path(__file__).parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=directory / "data" / "01_eneffco_raw.csv")
    parser.add_argument("--output", type=Path, default=directory / "reports" / "01_eneffco_raw.pdf")
    args = parser.parse_args()

    signal_catalog_path = directory / "eneffco_signals.csv"
    data = load_eneffco_data(args.input)
    from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world import (  # noqa: PLC0415
        aggregate_eneffco_data,
        clean_eneffco_data,
    )

    diagnostics = clean_eneffco_data.clean_eneffco_data(
        data,
        aggregate_eneffco_data.load_signal_catalog(signal_catalog_path),
    )
    output_path = create_catalog_report(
        data,
        args.output,
        signal_catalog_path,
        error_masks=diagnostics.error_masks,
        extra_details=diagnostics.report_details,
        include_filter_details=True,
    )
    logger.info("Wrote EnEffCo data report to %s", output_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
