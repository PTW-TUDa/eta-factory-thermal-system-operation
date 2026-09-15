from __future__ import annotations

from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world import (
    plot_eneffco_data,
)


def test_add_all_columns_available_requires_every_source_column() -> None:
    data = pd.DataFrame({"first": [1.0, None], "second": [2.0, 3.0]})

    result = plot_eneffco_data.add_all_columns_available(data)

    assert result["all_columns_available"].tolist() == [True, False]


def test_missing_intervals_groups_adjacent_missing_timestamps() -> None:
    index = pd.date_range("2024-01-01", periods=4, freq="min")
    missing = pd.Series([False, True, True, False], index=index)

    intervals = list(plot_eneffco_data.missing_intervals(index, missing))

    assert intervals == [(index[1], index[3])]


def test_load_notes_maps_output_names_to_notes() -> None:
    catalog_path = Path(plot_eneffco_data.__file__).with_name("eneffco_signals.csv")

    notes = plot_eneffco_data.load_notes(catalog_path)

    assert notes["HNHT_CHP1System_CHP_bStatusOn"] == "CHP component level"


def test_analysis_text_includes_note() -> None:
    text = plot_eneffco_data._analysis_text(total=10, missing_count=2, note="observation")

    assert "Note: observation" in text


def test_catalog_filter_details_marks_blank_filters_as_not_applied() -> None:
    details = plot_eneffco_data._catalog_filter_details(
        {
            "dtype": "float",
            "valid_min": "",
            "valid_max": "",
            "max_change_per_minute": "",
            "required_for": "observation",
        }
    )

    assert "Valid minimum: not applied" in details
    assert "Valid maximum: not applied" in details
    assert "Max. change/min: not applied" in details


def test_datetime_axis_uses_the_complete_long_range() -> None:
    index = pd.date_range("2024-08-10", "2025-12-09", freq="D")
    figure, axis = plt.subplots()
    axis.axvspan(pd.Timestamp("2025-12-01"), pd.Timestamp("2025-12-02"))

    plot_eneffco_data._configure_datetime_axis(axis, index)

    lower, upper = axis.get_xlim()
    assert lower == pytest.approx(mdates.date2num(index.min()))
    assert upper == pytest.approx(mdates.date2num(index.max()))
    labels = [label for label in axis.get_xticklabels() if label.get_text()]
    assert any("2025" in label.get_text() for label in labels)
    plt.close(figure)
