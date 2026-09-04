"""Prepare EnEffCo measurements for real-world IQL reward reconstruction.

The input file is created by :mod:`aggregate_eneffco_data`. This module adds
derived reward signals and does not modify either of the source CSV files.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world import (
    aggregate_eneffco_data,
    clean_eneffco_data,
    plot_eneffco_data,
)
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
    "bHeatingModeActivated": "bheatingmodeactivated",
    "price_electricity_00h": "electricity_price_euro_per_kWh",
    "feed_in_tariff": "feed_in_tariff_euro_per_kWh",
    "chp_remuneration_self_consumption": "chp_remuneration_self_consumption_euro_per_kWh",
    "price_gas_00h": "gas_price_euro_per_kWh",
}
DERIVED_COLUMN_DEPENDENCIES = {
    "Strategy_localState_bAlgorithmPermission_HNHT": (
        "HNHT_localState_fMidTemperature",
        "bproductionmodeactivated",
    ),
    "bProductionModeActivated": ("bproductionmodeactivated",),
    "HNHT_VSIStorageSystem_localState_bLoading": ("HNHT_VSIStorageSystem_PU305_P_el",),
    "HNHT_CHP1System_CHP_runtime": ("HNHT_CHP1System_CHP_bStatusOn",),
    "HNHT_CHP2System_CHP_runtime": ("HNHT_CHP2System_CHP_bStatusOn",),
    "total_thermal_load": (
        "hex1_thermal_load",
        "central_machine_heating_thermal_load",
        "static_heating_thermal_load",
    ),
    "absolute_temperature_error": ("HNHT_localState_fUpperTemperature", "bproductionmodeactivated"),
    "hnht_electricity_consumption": (*CHP_POWER_COLUMNS, *PUMP_POWER_COLUMNS),
    "eta_without_hnht_electric_power": (
        "eta_total_electric_power",
        *CHP_POWER_COLUMNS,
        *PUMP_POWER_COLUMNS,
    ),
    "hnht_gas_consumption": (*CHP_GAS_COLUMNS, "HNHT_CondensingBoilerSystem_P_gas"),
}


def derive_runtime_hours(status: pd.Series) -> pd.Series:
    """Derive consecutive component runtime in hours from a status signal."""
    if not isinstance(status.index, pd.DatetimeIndex):
        raise ValueError("Runtime derivation requires a DatetimeIndex")
    sample_interval = status.index.to_series().diff().median() if len(status.index) > 1 else pd.Timedelta(minutes=1)
    if pd.isna(sample_interval) or sample_interval <= pd.Timedelta(0):
        sample_interval = pd.Timedelta(minutes=1)

    runtime_hours: list[float] = []
    runtime = 0.0
    previous_timestamp: pd.Timestamp | None = None
    for timestamp, is_on in status.items():
        if pd.isna(is_on):
            runtime_hours.append(float("nan"))
            runtime = 0.0
        elif bool(is_on):
            elapsed = sample_interval if previous_timestamp is None else timestamp - previous_timestamp
            runtime += elapsed.total_seconds() / 3600
            runtime_hours.append(runtime)
        else:
            runtime = 0.0
            runtime_hours.append(runtime)
        previous_timestamp = timestamp
    return pd.Series(runtime_hours, index=status.index)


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
        "HNHT_localState_fUpperTemperature",
        "HNHT_localState_fMidTemperature",
        "HNHT_CHP1System_CHP_bStatusOn",
        "HNHT_CHP2System_CHP_bStatusOn",
        "bproductionmodeactivated",
        "hex1_thermal_load",
        "central_machine_heating_thermal_load",
        "static_heating_thermal_load",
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
        prepared[column] = -pd.to_numeric(prepared[column], errors="coerce").abs()
    for column in PUMP_POWER_COLUMNS:
        prepared[column] = pd.to_numeric(prepared[column], errors="coerce").abs()
    for column in CHP_GAS_COLUMNS:
        prepared[column] = pd.to_numeric(prepared[column], errors="coerce").abs() * gas_energy_content_kwh_per_m3
    prepared["HNHT_CondensingBoilerSystem_P_gas"] = pd.to_numeric(
        prepared["HNHT_CondensingBoilerSystem_P_gas"],
        errors="coerce",
    ).abs()

    prepared["Strategy_localState_bAlgorithmPermission_HNHT"] = derive_algorithm_permission(
        prepared["HNHT_localState_fMidTemperature"], prepared["bproductionmodeactivated"]
    )
    prepared["bProductionModeActivated"] = pd.to_numeric(
        prepared["bproductionmodeactivated"],
        errors="coerce",
    )
    pu305_power = pd.to_numeric(prepared["HNHT_VSIStorageSystem_PU305_P_el"], errors="coerce")
    prepared["HNHT_VSIStorageSystem_localState_bLoading"] = pu305_power.gt(0).astype(float).mask(pu305_power.isna())
    prepared["HNHT_CHP1System_CHP_runtime"] = derive_runtime_hours(prepared["HNHT_CHP1System_CHP_bStatusOn"])
    prepared["HNHT_CHP2System_CHP_runtime"] = derive_runtime_hours(prepared["HNHT_CHP2System_CHP_bStatusOn"])
    thermal_load_columns = ["hex1_thermal_load", "central_machine_heating_thermal_load", "static_heating_thermal_load"]
    prepared["total_thermal_load"] = prepared[thermal_load_columns].sum(
        axis=1,
        min_count=len(thermal_load_columns),
    )
    production_mode = prepared["bProductionModeActivated"]
    target_temperature = pd.Series(
        np.where(production_mode == 1, 70.0, 55.0),
        index=prepared.index,
    ).mask(production_mode.isna())
    prepared["absolute_temperature_error"] = (target_temperature - prepared["HNHT_localState_fUpperTemperature"]).clip(
        lower=0
    )
    electricity_columns = [*CHP_POWER_COLUMNS, *PUMP_POWER_COLUMNS]
    prepared["hnht_electricity_consumption"] = prepared[electricity_columns].sum(
        axis=1,
        min_count=len(electricity_columns),
    )
    prepared["eta_without_hnht_electric_power"] = (
        prepared["eta_total_electric_power"] - prepared["hnht_electricity_consumption"]
    )
    gas_columns = [*CHP_GAS_COLUMNS, "HNHT_CondensingBoilerSystem_P_gas"]
    prepared["hnht_gas_consumption"] = prepared[gas_columns].sum(axis=1, min_count=len(gas_columns))

    scenario_start = scenario_data.index.min()
    within_scenario = prepared.index >= scenario_start
    if not within_scenario.any():
        raise ValueError("Scenario data does not overlap the EnEffCo measurement timestamps")
    if not within_scenario.all():
        logger.warning(
            "Omitting %s EnEffCo rows before scenario coverage begins at %s.",
            int((~within_scenario).sum()),
            scenario_start,
        )
        prepared = prepared.loc[within_scenario].copy()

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


def propagate_error_masks(
    prepared_data: pd.DataFrame,
    source_error_masks: dict[str, dict[str, pd.Series]],
) -> dict[str, dict[str, pd.Series]]:
    """Carry source error causes into direct and derived prepared columns."""
    propagated: dict[str, dict[str, pd.Series]] = {}
    for column in prepared_data.columns:
        dependencies = DERIVED_COLUMN_DEPENDENCIES.get(column, (column,))
        column_masks: dict[str, pd.Series] = {}
        for reason in plot_eneffco_data.ERROR_STYLES:
            combined = pd.Series(False, index=prepared_data.index)
            for dependency in dependencies:
                dependency_mask = source_error_masks.get(dependency, {}).get(reason)
                if dependency_mask is not None:
                    combined |= dependency_mask.reindex(prepared_data.index, fill_value=False).astype(bool)
            column_masks[reason] = combined
        propagated[column] = column_masks
    return propagated


def main() -> None:
    """Prepare the downloaded EnEffCo data and write a separate output CSV."""
    directory = Path(__file__).parent
    data_directory = directory / "data"
    raw_measurement_path = data_directory / "01_eneffco_raw.csv"
    raw_path = data_directory / "02_eneffco_cleaned.csv"
    output_path = data_directory / "03_eneffco_prepared.csv"
    report_path = directory / "reports" / "03_eneffco_prepared.pdf"
    filtering_summary_path = directory / "reports" / "03_transition_filtering_summary.json"
    scenario_path = HNHT_ROOT / "data" / "ETAFactory_HNHT_ScenarioData.csv"
    prepared_data = load_and_prepare(raw_path, scenario_path)
    prepared_data.to_csv(output_path, sep=";", decimal=",", index_label="time")

    signal_catalog_path = directory / "eneffco_signals.csv"
    source_data = plot_eneffco_data.load_eneffco_data(raw_measurement_path)
    signals = aggregate_eneffco_data.load_signal_catalog(signal_catalog_path)
    diagnostics = clean_eneffco_data.clean_eneffco_data(source_data, signals)
    error_masks = propagate_error_masks(prepared_data, diagnostics.error_masks)
    iql_config = json.loads((directory.parents[1] / "config.json").read_text(encoding="utf-8"))
    sampling_time_seconds = int(iql_config["settings"]["sampling_time"])
    filtering_summary = plot_eneffco_data.create_transition_filtering_summary(
        error_masks,
        prepared_data.index,
        sampling_time_seconds,
    )
    plot_eneffco_data.save_transition_filtering_summary(filtering_summary, filtering_summary_path)
    plot_eneffco_data.create_catalog_report(
        prepared_data,
        report_path,
        signal_catalog_path,
        error_masks=error_masks,
        filtering_summary=filtering_summary,
    )
    logger.info("Prepared %s rows and wrote %s.", len(prepared_data), output_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
