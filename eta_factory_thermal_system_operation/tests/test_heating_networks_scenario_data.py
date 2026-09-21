import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.data.update_scenario_data import (
    add_eta_without_hnht_hnlt_electric_power,
    add_extra_columns,
    add_hour_column,
    enforce_physical_constraints,
    make_loads_negative,
    make_loads_positive,
    remove_thermal_loads_for_summer,
)


def test_eta_without_hnht_hnlt_uses_zero_before_heat_pump_installation() -> None:
    df = pd.DataFrame(
        {
            "eta_total_electric_power": [100.0, 110.0, 120.0, 130.0],
            "chp1_electric_power": [-10.0, -10.0, -10.0, -10.0],
            "chp2_electric_power": [-20.0, -20.0, -20.0, -20.0],
            "heat_pump_1_electric_power": [float("nan"), float("nan"), 5.0, float("nan")],
        }
    )

    result = add_eta_without_hnht_hnlt_electric_power(df)

    assert result["heat_pump_1_electric_power"].tolist() == [0.0, 0.0, 5.0, 5.0]
    assert result["eta_without_hnht_hnlt_electric_power"].tolist() == [70.0, 80.0, 85.0, 95.0]


def test_heating_network_scenario_signs_modes_and_flow_consistency() -> None:
    index = pd.to_datetime(
        ["2025-03-31 23:30", "2025-04-01 00:15", "2025-08-31 12:30", "2025-09-01 07:45"]
    ).tz_localize("Europe/Berlin")
    systems = (
        "static_heating",
        "hnht_central_machine_heating",
        "underfloor_heating",
        "inner_capillary_tube_mats",
        "compressor",
        "hnlt_central_machine_supply",
    )
    data = {
        f"{system}_{suffix}": [value] * len(index)
        for system in systems
        for suffix, value in (("thermal_load", 5.0), ("volume_flow", 1.0), ("on_off", 1))
    }
    df = pd.DataFrame(data, index=index)
    df.loc[index[0], "hnht_central_machine_heating_on_off"] = 0
    df.loc[index[0], "compressor_on_off"] = 0
    df.loc[index[0], "hnlt_central_machine_supply_volume_flow"] = -1.0
    df.loc[index[3], "underfloor_heating_thermal_load"] = -3.0
    df.loc[index[3], "inner_capillary_tube_mats_on_off"] = 0
    df.loc[index[3], "compressor_thermal_load"] = -2.0

    df = enforce_physical_constraints(df)
    df = add_hour_column(add_extra_columns(df))
    df = make_loads_negative(
        df,
        [
            "static_heating_thermal_load",
            "hnht_central_machine_heating_thermal_load",
            "underfloor_heating_thermal_load",
            "inner_capillary_tube_mats_thermal_load",
        ],
    )
    df = make_loads_positive(df, ["compressor_thermal_load", "hnlt_central_machine_supply_thermal_load"])
    df = remove_thermal_loads_for_summer(df)

    assert df["bheatingmodeactivated"].tolist() == [1, 0, 0, 1]
    assert df["hour"].tolist() == [23.5, 0.25, 12.5, 7.75]
    assert df.loc[
        index[0],
        [
            "hnht_central_machine_heating_volume_flow",
            "hnht_central_machine_heating_thermal_load",
        ],
    ].tolist() == [0, 0]
    assert df.loc[index[0], ["compressor_volume_flow", "compressor_thermal_load"]].tolist() == [0, 0]
    assert df.loc[
        index[0],
        [
            "hnlt_central_machine_supply_volume_flow",
            "hnlt_central_machine_supply_thermal_load",
        ],
    ].tolist() == [0, 0]
    assert (
        (
            df.loc[
                index[1:3],
                [
                    "underfloor_heating_thermal_load",
                    "underfloor_heating_volume_flow",
                    "inner_capillary_tube_mats_thermal_load",
                    "inner_capillary_tube_mats_volume_flow",
                ],
            ]
            == 0
        )
        .all()
        .all()
    )
    assert df.loc[index[3], "underfloor_heating_thermal_load"] == -3
    assert df.loc[
        index[3],
        [
            "inner_capillary_tube_mats_volume_flow",
            "inner_capillary_tube_mats_thermal_load",
        ],
    ].tolist() == [0, 0]
    assert df.loc[index[3], "compressor_thermal_load"] == 0
    assert df.loc[index[3], "hnlt_central_machine_supply_thermal_load"] == 5
