from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world import (
    plot_eneffco_data,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.eneffco_connector import (
    get_eneffco_data,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EneffcoSignal:
    """Describe one EnEffCo series and its intended local use.

    ``eneffco_id`` is sent to EnEffCo. ``output_name`` becomes the local CSV
    column name. ``note`` is free text for documenting why the signal is useful,
    and ``unit`` records the source unit without transforming values.
    """

    eneffco_id: str
    output_name: str
    dtype: str
    valid_min: float | None
    valid_max: float | None
    max_change_per_minute: float | None
    required_for: str
    note: str
    unit: str


def _optional_float(value: str | None) -> float | None:
    """Parse an optional catalog number using either decimal separator."""
    stripped = (value or "").strip()
    return float(stripped.replace(",", ".")) if stripped else None


def load_signal_catalog(path: Path) -> list[EneffcoSignal]:
    """Load enabled rows with an EnEffCo ID and ignore unfinished rows."""

    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter=";")
        return [
            EneffcoSignal(
                eneffco_id=(row.get("eneffco_id") or "").strip(),
                output_name=(row.get("output_name") or row.get("eneffco_id") or "").strip(),
                dtype=(row.get("dtype") or "float").strip().lower(),
                valid_min=_optional_float(row.get("valid_min")),
                valid_max=_optional_float(row.get("valid_max")),
                max_change_per_minute=_optional_float(row.get("max_change_per_minute")),
                required_for=(row.get("required_for") or "").strip(),
                note=(row.get("note") or "").strip(),
                unit=(row.get("unit") or "").strip(),
            )
            for row in reader
            if (row.get("eneffco_id") or "").strip() and (row.get("enabled") or "").strip().lower() == "true"
        ]


def aggregate_eneffco_data(
    *,
    signals: list[EneffcoSignal],
    from_time: str,
    to_time: str,
    interval_seconds: int,
    signal_batch_size: int | None = None,
    time_chunk_days: int | None = None,
    username: str | None = None,
    password: str | None = None,
) -> pd.DataFrame:
    """Download the configured EnEffCo series and apply readable column names.

    The function performs no cleaning, interpolation, unit conversion, action
    reconstruction, or transition construction. These operations require
    explicit decisions after the raw data quality has been inspected.
    """

    if not signals:
        return pd.DataFrame()
    data = get_eneffco_data(
        datapoints=[signal.eneffco_id for signal in signals],
        from_time=from_time,
        to_time=to_time,
        interval=interval_seconds,
        username=username,
        password=password,
        use_cache=False,
        signal_batch_size=signal_batch_size,
        time_chunk_days=time_chunk_days,
    )
    rename_columns = {signal.eneffco_id: signal.output_name for signal in signals}
    missing_ids = set(rename_columns) - set(data.columns)
    if missing_ids:
        logger.warning("EnEffCo response does not contain: %s", sorted(missing_ids))
    available_signals = [signal for signal in signals if signal.eneffco_id in data.columns]
    return data.rename(columns=rename_columns)[[signal.output_name for signal in available_signals]]


def save_aggregated_data(data: pd.DataFrame, output_path: Path) -> Path:
    """Save raw EnEffCo data as a semicolon-separated CSV with UTC timestamps."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data_to_save = data.copy()
    if isinstance(data_to_save.index, pd.DatetimeIndex) and data_to_save.index.tz is not None:
        data_to_save.index = data_to_save.index.tz_convert("UTC").tz_localize(None)
    data_to_save.to_csv(output_path, sep=";", decimal=",", index_label="time")
    logger.info("Saved %s rows and %s signals to %s.", len(data), len(data.columns), output_path)
    return output_path


def main() -> None:
    """
    Download the enabled signal catalog for the selected historical period.

    max. time range is 2024-08-10 00:00:00  to 2025-12-09 00:00:00
    from 2025-05-21 onward electrical load of PU305 and PU306 is available
    """

    signal_catalog = Path(__file__).with_name("eneffco_signals.csv")
    directory = Path(__file__).parent
    output_path = directory / "data" / "01_eneffco_raw.csv"
    report_path = directory / "reports" / "01_eneffco_raw.pdf"
    # Earlier June data contains a known faulty VSI mid-temperature period.
    from_time = "2025-06-07 00:00:00"
    to_time = "2025-12-09 00:00:00"
    interval_seconds = 60
    signal_batch_size = 8
    time_chunk_days = 7

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    signals = load_signal_catalog(signal_catalog)
    if not signals:
        logger.info("No enabled EnEffCo IDs found in %s.", signal_catalog)
        return
    data = aggregate_eneffco_data(
        signals=signals,
        from_time=from_time,
        to_time=to_time,
        interval_seconds=interval_seconds,
        signal_batch_size=signal_batch_size,
        time_chunk_days=time_chunk_days,
    )
    save_aggregated_data(data, output_path)

    # Import locally to avoid a module-level cycle: cleaning uses the signal
    # catalog types from this module.
    from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world import (  # noqa: PLC0415
        clean_eneffco_data,
    )

    diagnostics = clean_eneffco_data.clean_eneffco_data(data, signals)
    plot_eneffco_data.create_catalog_report(
        data,
        report_path,
        signal_catalog,
        error_masks=diagnostics.error_masks,
        extra_details=diagnostics.report_details,
        include_filter_details=True,
    )


if __name__ == "__main__":
    main()
