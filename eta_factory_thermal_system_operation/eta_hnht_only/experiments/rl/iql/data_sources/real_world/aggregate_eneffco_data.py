from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.eneffco_connector import (
    get_eneffco_data,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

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
    note: str
    unit: str


def load_signal_catalog(path: Path) -> list[EneffcoSignal]:
    """Load enabled rows with an EnEffCo ID and ignore unfinished rows."""

    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter=";")
        return [
            EneffcoSignal(
                eneffco_id=(row.get("eneffco_id") or "").strip(),
                output_name=(row.get("output_name") or row.get("eneffco_id") or "").strip(),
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
) -> pd.DataFrame:
    """Download the configured EnEffCo series and apply readable column names.

    The function performs no cleaning, interpolation, unit conversion, action
    reconstruction, or transition construction. These operations require
    explicit decisions after the raw data quality has been inspected.
    """

    data = get_eneffco_data(
        datapoints=[signal.eneffco_id for signal in signals],
        from_time=from_time,
        to_time=to_time,
        interval=interval_seconds,
    )
    rename_columns = {signal.eneffco_id: signal.output_name for signal in signals}
    missing_ids = set(rename_columns) - set(data.columns)
    if missing_ids:
        logger.warning("EnEffCo response does not contain: %s", sorted(missing_ids))
    available_signals = [signal for signal in signals if signal.eneffco_id in data.columns]
    return data.rename(columns=rename_columns)[[signal.output_name for signal in available_signals]]


def save_aggregated_data(data: pd.DataFrame, output_path: Path) -> Path:
    """Save raw EnEffCo data as a semicolon-separated CSV with named columns."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(output_path, sep=";", decimal=",", index_label="time")
    logger.info("Saved %s rows and %s signals to %s.", len(data), len(data.columns), output_path)
    return output_path


def main() -> None:
    """Download the enabled signal catalog for the selected historical period."""

    signal_catalog = Path(__file__).with_name("eneffco_signals.csv")
    output_path = HNHT_ROOT / "experiments" / "rl" / "iql" / "data_sources" / "real_world" / "data" / "eneffco_raw.csv"
    from_time = "2024-08-10 00:00:00"  # 2024-08-10 00:00:00 min time
    to_time = "2025-02-09 00:00:00"  # 2025-12-09 00:00:00 max time
    interval_seconds = 60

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
    )
    save_aggregated_data(data, output_path)


if __name__ == "__main__":
    main()
