from __future__ import annotations

from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world import (
    aggregate_eneffco_data,
    clean_eneffco_data,
    plot_eneffco_data,
)


def _signal(
    max_change_per_minute: float | None = 5.0,
    valid_min: float | None = 0.0,
    valid_max: float | None = 10.0,
) -> aggregate_eneffco_data.EneffcoSignal:
    return aggregate_eneffco_data.EneffcoSignal(
        eneffco_id="source",
        output_name="signal",
        dtype="float",
        valid_min=valid_min,
        valid_max=valid_max,
        max_change_per_minute=max_change_per_minute,
        required_for="observation",
        note="test signal",
        unit="kW",
    )


def test_cleaning_filters_and_forward_fills_invalid_values() -> None:
    index = pd.date_range("2024-01-01", periods=6, freq="min")
    data = pd.DataFrame({"signal": [1.0, None, 2.0, 20.0, 2.0, 3.0]}, index=index)

    result = clean_eneffco_data.clean_eneffco_data(data, [_signal()])

    assert result.data["signal"].tolist() == [1.0, 1.0, 2.0, 2.0, 2.0, 3.0]
    assert result.invalid_masks["signal"].tolist() == [False, True, False, True, False, False]
    assert result.error_masks["signal"]["missing_or_non_numeric"].tolist() == [False, True, False, False, False, False]
    assert result.error_masks["signal"]["outside_valid_range"].tolist() == [False, False, False, True, False, False]
    assert not result.error_masks["signal"]["excessive_change"].any()
    assert "Filtered total: 2" in result.report_details["signal"]


def test_cleaning_keeps_leading_invalid_values_missing() -> None:
    index = pd.date_range("2024-01-01", periods=2, freq="min")
    data = pd.DataFrame({"signal": [None, 1.0]}, index=index)

    result = clean_eneffco_data.clean_eneffco_data(data, [_signal(max_change_per_minute=None)])

    assert pd.isna(result.data["signal"].iloc[0])
    assert result.data["signal"].iloc[1] == 1.0


def test_signal_catalog_loads_cleaning_configuration() -> None:
    catalog_path = Path(aggregate_eneffco_data.__file__).with_name("eneffco_signals.csv")

    signals = aggregate_eneffco_data.load_signal_catalog(catalog_path)
    production_mode = next(signal for signal in signals if signal.output_name == "bproductionmodeactivated")
    vsi_mid_temperature = next(
        signal
        for signal in signals
        if signal.output_name == "HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature"
    )

    assert production_mode.dtype == "bool"
    assert production_mode.valid_min == 0.0
    assert production_mode.valid_max == 1.0
    assert production_mode.required_for == "observation"
    assert vsi_mid_temperature.valid_min == 20.0


def test_blank_optional_filters_are_not_applied() -> None:
    index = pd.date_range("2024-01-01", periods=2, freq="min")
    data = pd.DataFrame({"signal": [-1000.0, 1000.0]}, index=index)

    result = clean_eneffco_data.clean_eneffco_data(
        data,
        [_signal(valid_min=None, valid_max=None, max_change_per_minute=None)],
    )

    assert result.data["signal"].tolist() == [-1000.0, 1000.0]
    assert not result.invalid_masks["signal"].any()


def test_maximum_change_is_compared_with_previous_cleaned_value() -> None:
    index = pd.date_range("2024-01-01", periods=6, freq="min")
    data = pd.DataFrame({"signal": [50.0, 49.0, 30.0, 31.0, 49.0, 50.0]}, index=index)

    result = clean_eneffco_data.clean_eneffco_data(
        data,
        [_signal(valid_min=None, valid_max=None, max_change_per_minute=5.0)],
    )

    assert result.data["signal"].tolist() == [50.0, 49.0, 49.0, 49.0, 49.0, 50.0]
    assert result.invalid_masks["signal"].tolist() == [False, False, True, True, False, False]


def test_transition_summary_assigns_each_invalid_transition_to_one_reason() -> None:
    index = pd.date_range("2024-01-01", periods=5, freq="min")
    false = pd.Series(False, index=index)
    error_masks = {
        "first": {
            "missing_or_non_numeric": pd.Series([False, True, False, False, False], index=index),
            "outside_valid_range": false,
            "excessive_change": false,
        },
        "second": {
            "missing_or_non_numeric": false,
            "outside_valid_range": pd.Series([False, False, True, False, False], index=index),
            "excessive_change": pd.Series([False, False, False, True, False], index=index),
        },
    }

    summary = plot_eneffco_data.create_transition_filtering_summary(error_masks, index)

    assert summary["potential_transitions"] == 4
    assert [stage["excluded_transitions"] for stage in summary["stages"]] == [2, 1, 1]
    assert summary["valid_transitions"] == 0
