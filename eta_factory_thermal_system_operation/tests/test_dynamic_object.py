from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.base.dynamic_object import DynamicObject


def test_dynamic_object_reads_csv_signal_with_seconds_index(tmp_path):
    csv_path = tmp_path / "scenario.csv"
    csv_path.write_text(
        "Time (UTC);static_heating_thermal_load;other\n"
        "2024-08-10 00:00:00;-1,0;0\n"
        "2024-08-10 00:01:00;-2,5;0\n"
        "2024-08-10 00:02:00;-3,0;0\n",
        encoding="utf-8",
    )

    demand = DynamicObject(
        filename=str(csv_path),
        sheet_name="StaticHeatingSystem",
        signal_name="static_heating_thermal_load",
    )

    window = demand.get_values(start_time=30, end_time=90)
    assert list(window.index.to_list()) == [60.0]
    assert float(window["value"].iloc[0]) == -2.5
