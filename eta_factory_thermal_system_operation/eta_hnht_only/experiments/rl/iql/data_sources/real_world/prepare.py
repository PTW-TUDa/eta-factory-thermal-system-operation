"""Prepare EnEffCo measurements for real-world IQL reward reconstruction.

The input file is created by :mod:`aggregate_eneffco_data`. This module adds
derived reward signals and does not modify either of the source CSV files.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

logger = logging.getLogger(__name__)

# CHP gas meters report a volume flow. The reward uses gas power in kW and gas
# price in EUR/kWh, so convert with this lower-heating-value approximation.
NATURAL_GAS_ENERGY_CONTENT_KWH_PER_M3 = 11.49

CHP_GAS_COLUMNS = ("HNHT_CHP1System_P_gas", "HNHT_CHP2System_P_gas")
PUMP_POWER_COLUMNS = (
    "HNHT_CHP1System_PU32x_P_el",
    "HNHT_CHP2System_PU32x_P_el",
    "HNHT_VSIStorageSystem_PU305_P_el",
    "HNHT_VSIStorageSystem_PU306_P_el",
)
CHP_POWER_COLUMNS = ("HNHT_CHP1System_P_el", "HNHT_CHP2System_P_el")
SCENARIO_COLUMNS = {
    "price_electricity_00h": "electricity_price_euro_per_kWh",
    "feed_in_tariff": "feed_in_tariff_euro_per_kWh",
    "chp_remuneration_self_consumption": "chp_remuneration_self_consumption_euro_per_kWh",
    "price_gas_00h": "gas_price_euro_per_kWh",
}


def derive_algorithm_permission(mid_temperature: pd.Series, production_mode: pd.Series) -> pd.Series:
    """Derive permission with temperature-limit hysteresis.

    Permission is withdrawn outside [40, 85] degC in heating mode or [45, 85]
    degC in production mode. Once withdrawn, it is restored only in the
    respective interval with a 5 K buffer: [45, 80] or [50, 80] degC.
    Missing temperature values fail safe by withdrawing permission.
    """
    permission: list[bool] = []
    is_permitted = True
    for temperature, is_production_mode in zip(mid_temperature, production_mode, strict=True):
        lower_limit = 45.0 if bool(is_production_mode) else 40.0
        upper_limit = 85.0
        if pd.isna(temperature):
            is_permitted = False
        elif is_permitted:
            is_permitted = lower_limit <= temperature <= upper_limit
        else:
            is_permitted = lower_limit + 5.0 <= temperature <= upper_limit - 5.0
        permission.append(is_permitted)

    return pd.Series(permission, index=mid_temperature.index, name="Strategy_localState_bAlgorithmPermission_HNHT")


def _require_columns(data: pd.DataFrame, columns: tuple[str, ...] | set[str] | dict[str, str]) -> None:
    missing_columns = set(columns) - set(data.columns)
    if missing_columns:
        raise ValueError(f"Missing required columns: {sorted(missing_columns)}")


def prepare_real_world_data(
    raw_data: pd.DataFrame,
    scenario_data: pd.DataFrame,
    gas_energy_content_kwh_per_m3: float = NATURAL_GAS_ENERGY_CONTENT_KWH_PER_M3,
) -> pd.DataFrame:
    """Add consistent reward inputs to EnEffCo data.

    CHP electrical generation is stored as negative kW, while pump electricity
    consumption and gas power are stored as positive kW. Scenario prices are
    aligned to the measurement timestamps using forward fill.
    """
    required_raw_columns = {
        "HNHT_localState_fMidTemperature",
        "bproductionmodeactivated",
        "eta_total_electric_power",
        "HNHT_CondensingBoilerSystem_P_gas",
        *CHP_GAS_COLUMNS,
        *CHP_POWER_COLUMNS,
        *PUMP_POWER_COLUMNS,
    }
    _require_columns(raw_data, required_raw_columns)
    _require_columns(scenario_data, SCENARIO_COLUMNS.values())
    if gas_energy_content_kwh_per_m3 <= 0:
        raise ValueError("gas_energy_content_kwh_per_m3 must be positive")

    prepared = raw_data.copy()
    for column in CHP_POWER_COLUMNS:
        prepared[column] = -prepared[column].abs()
    for column in PUMP_POWER_COLUMNS:
        prepared[column] = prepared[column].abs()
    for column in CHP_GAS_COLUMNS:
        prepared[column] = prepared[column].abs() * gas_energy_content_kwh_per_m3
    prepared["HNHT_CondensingBoilerSystem_P_gas"] = prepared["HNHT_CondensingBoilerSystem_P_gas"].abs()

    prepared["Strategy_localState_bAlgorithmPermission_HNHT"] = derive_algorithm_permission(
        prepared["HNHT_localState_fMidTemperature"], prepared["bproductionmodeactivated"]
    )
    prepared["hnht_electricity_consumption"] = prepared[[*CHP_POWER_COLUMNS, *PUMP_POWER_COLUMNS]].sum(axis=1)
    prepared["eta_without_hnht_electric_power"] = (
        prepared["eta_total_electric_power"] - prepared["hnht_electricity_consumption"]
    )
    prepared["hnht_gas_consumption"] = prepared[[*CHP_GAS_COLUMNS, "HNHT_CondensingBoilerSystem_P_gas"]].sum(axis=1)

    scenario_at_measurement_times = scenario_data.reindex(prepared.index, method="ffill")
    if scenario_at_measurement_times[list(SCENARIO_COLUMNS.values())].isna().any().any():
        raise ValueError("Scenario data does not cover all EnEffCo measurement timestamps needed for reward prices")
    for target_column, scenario_column in SCENARIO_COLUMNS.items():
        prepared[target_column] = scenario_at_measurement_times[scenario_column]

    return prepared


def load_and_prepare(raw_path: Path, scenario_path: Path) -> pd.DataFrame:
    """Load source CSV files and return the prepared real-world dataset."""
    raw_data = pd.read_csv(raw_path, sep=";", decimal=",", index_col="time", parse_dates=True)
    scenario_data = pd.read_csv(scenario_path, sep=";", decimal=",", index_col="Time (UTC)", parse_dates=True)
    return prepare_real_world_data(raw_data, scenario_data)


def main() -> None:
    """Prepare the downloaded EnEffCo data and write a separate output CSV."""
    data_directory = Path(__file__).with_name("data")
    raw_path = data_directory / "eneffco_raw.csv"
    output_path = data_directory / "data_prepared.csv"
    scenario_path = HNHT_ROOT / "data" / "ETAFactory_HNHT_ScenarioData.csv"
    prepared_data = load_and_prepare(raw_path, scenario_path)
    prepared_data.to_csv(output_path, sep=";", decimal=",", index_label="time")
    logger.info("Prepared %s rows and wrote %s.", len(prepared_data), output_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
