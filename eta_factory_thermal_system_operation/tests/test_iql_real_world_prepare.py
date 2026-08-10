from __future__ import annotations

from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world import (
    aggregate_eneffco_data,
    prepare_eneffco_data,
)


def test_prepare_real_world_data_adds_permission_prices_and_consistent_reward_units() -> None:
    index = pd.date_range("2024-08-10 00:00:00", periods=7, freq="min")
    raw_data = pd.DataFrame(
        {
            "HNHT_localState_fUpperTemperature": [50.0] * 7,
            "HNHT_localState_fMidTemperature": [42.0, 39.0, 44.0, 45.0, 44.0, 49.0, 50.0],
            "HNHT_CHP1System_CHP_bStatusOn": [False, True, True, False, True, True, True],
            "HNHT_CHP2System_CHP_bStatusOn": [False] * 7,
            "HNHT_VSIStorageSystem_PU305_bStatusOn": [False, False, True, True, False, False, False],
            "bproductionmodeactivated": [False, False, False, False, True, True, True],
            "hex1_thermal_load": [1.0] * 7,
            "central_machine_heating_thermal_load": [2.0] * 7,
            "static_heating_thermal_load": [3.0] * 7,
            "eta_total_electric_power": [10.0] * 7,
            "HNHT_CHP1System_P_el": [6.0] * 7,
            "HNHT_CHP2System_P_el": [8.0] * 7,
            "HNHT_CHP1System_PU32x_P_el": [-0.2] * 7,
            "HNHT_CHP2System_PU32x_P_el": [0.3] * 7,
            "HNHT_VSIStorageSystem_PU305_P_el": [-0.4] * 7,
            "HNHT_VSIStorageSystem_PU306_P_el": [0.5] * 7,
            "HNHT_CHP1System_P_gas": [2.0] * 7,
            "HNHT_CHP2System_P_gas": [-3.0] * 7,
            "HNHT_CondensingBoilerSystem_P_gas": [-4.0] * 7,
        },
        index=index,
    )
    scenario_data = pd.DataFrame(
        {
            "bheatingmodeactivated": [1.0],
            "electricity_price_euro_per_kWh": [0.2],
            "feed_in_tariff_euro_per_kWh": [0.1],
            "chp_remuneration_self_consumption_euro_per_kWh": [0.05],
            "gas_price_euro_per_kWh": [0.08],
        },
        index=index[:1],
    )

    prepared = prepare_eneffco_data.prepare_real_world_data(raw_data, scenario_data)

    assert prepared["Strategy_localState_bAlgorithmPermission_HNHT"].tolist() == [
        True,
        False,
        False,
        True,
        False,
        False,
        True,
    ]
    assert prepared["HNHT_CHP1System_P_el"].tolist() == [-6.0] * 7
    assert prepared["HNHT_CHP2System_P_el"].tolist() == [-8.0] * 7
    assert prepared["HNHT_CHP1System_PU32x_P_el"].tolist() == [0.2] * 7
    assert prepared["HNHT_VSIStorageSystem_PU305_P_el"].tolist() == [0.4] * 7
    assert prepared["HNHT_CHP1System_P_gas"].tolist() == [22.98] * 7
    assert prepared["HNHT_CHP2System_P_gas"].tolist() == [34.47] * 7
    assert prepared["HNHT_CondensingBoilerSystem_P_gas"].tolist() == [4.0] * 7
    assert prepared["hnht_electricity_consumption"].tolist() == [-12.6] * 7
    assert prepared["eta_without_hnht_electric_power"].tolist() == [22.6] * 7
    assert prepared["hnht_gas_consumption"].tolist() == [61.45] * 7
    assert prepared["price_electricity_00h"].tolist() == [0.2] * 7
    assert prepared["feed_in_tariff"].tolist() == [0.1] * 7
    assert prepared["chp_remuneration_self_consumption"].tolist() == [0.05] * 7
    assert prepared["price_gas_00h"].tolist() == [0.08] * 7
    assert prepared["bProductionModeActivated"].tolist() == [0, 0, 0, 0, 1, 1, 1]
    assert prepared["bHeatingModeActivated"].tolist() == [1.0] * 7
    assert prepared["HNHT_VSIStorageSystem_localState_bLoading"].tolist() == [0, 0, 1, 1, 0, 0, 0]
    assert prepared["total_thermal_load"].tolist() == [6.0] * 7
    assert prepared["absolute_temperature_error"].tolist() == [5.0, 5.0, 5.0, 5.0, 20.0, 20.0, 20.0]


def test_save_aggregated_data_converts_timezone_aware_index_to_utc(monkeypatch) -> None:
    data = pd.DataFrame({"signal": [1.0]}, index=pd.DatetimeIndex(["2024-01-01 01:00:00"], tz="Europe/Berlin"))

    def check_csv_index(data_to_save: pd.DataFrame, output_path: Path, **kwargs: object) -> None:
        assert output_path == Path("eneffco_raw.csv")
        assert data_to_save.index.equals(pd.DatetimeIndex(["2024-01-01 00:00:00"]))

    monkeypatch.setattr(pd.DataFrame, "to_csv", check_csv_index)

    output_path = aggregate_eneffco_data.save_aggregated_data(data, Path("eneffco_raw.csv"))
    assert output_path == Path("eneffco_raw.csv")


def test_prepare_keeps_derived_consumption_missing_when_an_input_is_missing() -> None:
    index = pd.date_range("2024-08-10", periods=1, freq="min")
    raw_data = pd.DataFrame(
        {
            "HNHT_localState_fUpperTemperature": [50.0],
            "HNHT_localState_fMidTemperature": [50.0],
            "HNHT_CHP1System_CHP_bStatusOn": [False],
            "HNHT_CHP2System_CHP_bStatusOn": [False],
            "HNHT_VSIStorageSystem_PU305_bStatusOn": [False],
            "bproductionmodeactivated": [False],
            "hex1_thermal_load": [1.0],
            "central_machine_heating_thermal_load": [2.0],
            "static_heating_thermal_load": [3.0],
            "eta_total_electric_power": [10.0],
            "HNHT_CHP1System_P_el": [6.0],
            "HNHT_CHP2System_P_el": [8.0],
            "HNHT_CHP1System_PU32x_P_el": [None],
            "HNHT_CHP2System_PU32x_P_el": [0.3],
            "HNHT_VSIStorageSystem_PU305_P_el": [0.4],
            "HNHT_VSIStorageSystem_PU306_P_el": [0.5],
            "HNHT_CHP1System_P_gas": [2.0],
            "HNHT_CHP2System_P_gas": [3.0],
            "HNHT_CondensingBoilerSystem_P_gas": [None],
        },
        index=index,
    )
    scenario_data = pd.DataFrame(
        {
            "bheatingmodeactivated": [1.0],
            "electricity_price_euro_per_kWh": [0.2],
            "feed_in_tariff_euro_per_kWh": [0.1],
            "chp_remuneration_self_consumption_euro_per_kWh": [0.05],
            "gas_price_euro_per_kWh": [0.08],
        },
        index=index,
    )

    prepared = prepare_eneffco_data.prepare_real_world_data(raw_data, scenario_data)

    assert pd.isna(prepared["hnht_electricity_consumption"].iloc[0])
    assert pd.isna(prepared["eta_without_hnht_electric_power"].iloc[0])
    assert pd.isna(prepared["hnht_gas_consumption"].iloc[0])


def test_prepare_omits_measurements_outside_scenario_coverage() -> None:
    index = pd.date_range("2024-08-10", periods=2, freq="min")
    raw_data = pd.DataFrame(
        {
            "HNHT_localState_fUpperTemperature": [50.0, 50.0],
            "HNHT_localState_fMidTemperature": [50.0, 50.0],
            "HNHT_CHP1System_CHP_bStatusOn": [False, False],
            "HNHT_CHP2System_CHP_bStatusOn": [False, False],
            "HNHT_VSIStorageSystem_PU305_bStatusOn": [False, False],
            "bproductionmodeactivated": [False, False],
            "hex1_thermal_load": [1.0, 1.0],
            "central_machine_heating_thermal_load": [2.0, 2.0],
            "static_heating_thermal_load": [3.0, 3.0],
            "eta_total_electric_power": [10.0, 10.0],
            "HNHT_CHP1System_P_el": [6.0, 6.0],
            "HNHT_CHP2System_P_el": [8.0, 8.0],
            "HNHT_CHP1System_PU32x_P_el": [0.2, 0.2],
            "HNHT_CHP2System_PU32x_P_el": [0.3, 0.3],
            "HNHT_VSIStorageSystem_PU305_P_el": [0.4, 0.4],
            "HNHT_VSIStorageSystem_PU306_P_el": [0.5, 0.5],
            "HNHT_CHP1System_P_gas": [2.0, 2.0],
            "HNHT_CHP2System_P_gas": [3.0, 3.0],
            "HNHT_CondensingBoilerSystem_P_gas": [4.0, 4.0],
        },
        index=index,
    )
    scenario_data = pd.DataFrame(
        {
            "bheatingmodeactivated": [1.0],
            "electricity_price_euro_per_kWh": [0.2],
            "feed_in_tariff_euro_per_kWh": [0.1],
            "chp_remuneration_self_consumption_euro_per_kWh": [0.05],
            "gas_price_euro_per_kWh": [0.08],
        },
        index=index[1:],
    )

    prepared = prepare_eneffco_data.prepare_real_world_data(raw_data, scenario_data)

    assert prepared.index.equals(index[1:])
