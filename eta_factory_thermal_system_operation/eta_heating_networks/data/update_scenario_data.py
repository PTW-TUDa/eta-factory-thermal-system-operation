import logging
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.utils.data_utils.data_processing import (
    apply_threshold_to_column,
    replace_nan,
)

logger = logging.getLogger(__name__)


@dataclass
class ThresholdRule:
    column: str
    lower: float | None = None
    upper: float | None = None
    replace_nan: bool = True


# unit conversions
KG_PER_S_TO_CUBIC_METERS_PER_HOUR = 3.6
MWH_TO_KWH = 1000

# data info and correction
TZ = "Europe/Berlin"

# price info
EL_BASE_PRICE_EURO_PER_KWH = 0.1466
GAS_PRICE_EURO_PER_KWH = 0.08

# CO2 intensity gas
GAS_CO2_INTENSITY_GCO2_PER_KWH = 202.4388  # gCO2 per kWh

# CHP remuneration
CHP_REMUNERATION_SELF_CONSUMPTION_EURO_PER_KWH = 0.04
CHP_REMUNERATION_FEED_IN_EURO_PER_KWH = 0.0885

CHP_INDEX_DATA = [
    {"value": 0.07176, "valid_from": "2024-07-01 00:00:00"},  # Q2 2024
    {"value": 0.07599, "valid_from": "2024-10-01 00:00:00"},  # Q3 2024
    {"value": 0.10265, "valid_from": "2025-01-01 00:00:00"},  # Q4 2024
    {"value": 0.11189, "valid_from": "2025-04-01 00:00:00"},  # Q1 2025
    {"value": 0.06973, "valid_from": "2025-07-01 00:00:00"},  # Q2 2025
    {"value": 0.08276, "valid_from": "2025-10-01 00:00:00"},  # Q3 2025
    {"value": 0.09319, "valid_from": "2026-01-01 00:00:00"},  # Q4 2025
]

COLUMN_RENAME_MAP = {
    "HKK_HWV.300.ThHy_P.WMZ300": "hnht_central_machine_heating_thermal_load",
    "HKK_HWV.300.ThHy_Q.WMZ300": "hnht_central_machine_heating_volume_flow",
    "HKK_HWV.300.Zust_B": "hnht_central_machine_heating_on_off",
    "HKK_StH.350.ThHy_P.WMZ350": "static_heating_thermal_load",
    "HKK_StH.350.ThHy_Q.WMZ350": "static_heating_volume_flow",
    "HKK_StH.350.Zust_B.PU350": "static_heating_on_off",
    "HKK_FBH.425.ThHy_P.WMZ425": "underfloor_heating_thermal_load",
    "HKK_FBH.425.ThHy_Q.WMZ425": "underfloor_heating_volume_flow",
    "HKK_FBH.425.Zust_B": "underfloor_heating_on_off",
    "HKK_KaRo-I.500.ThHy_P.WMZ405": "inner_capillary_tube_mats_thermal_load",
    "HKK_KaRo-I.500.ThHy_Q.WMZ405": "inner_capillary_tube_mats_volume_flow",
    "HKK_KaRo-I.500.Zust_B": "inner_capillary_tube_mats_on_off",
    "DLK_GA22VSD.251.ThHy_P.WMZ251": "compressor_thermal_load",
    "DLK_GA22VSD.251.ThHy_Q.WMZ251": "compressor_volume_flow",
    "DLK_GA22VSD.251.Zust_B.PU251": "compressor_on_off",
    "EV_DCV.245.ThHy_P.WMZ245": "hnlt_central_machine_supply_thermal_load",
    "EV_DCV.245.ThHy_Q.WMZ245": "hnlt_central_machine_supply_volume_flow",
    "EV_DCV.245.Zust_B.PU245": "hnlt_central_machine_supply_on_off",
    "Sonst_WSta.Atmo_T_Luft": "t_amb",
    "EV_NVP.Elek_P.Gesamt": "eta_total_electric_power",
    "BHKW_VB-EM6-15.321.Elek_P.BHKW321": "chp1_electric_power",
    "BHKW_VB-EM9-20.322.Elek_P.BHKW322": "chp2_electric_power",
    "WKM_VC-200-G.242.Elek_P.EM342": "heat_pump_1_electric_power",
    "Sonst_GA.Zust_B.bProdMode": "bproductionmodeactivated",
}

ONOFF_COLUMNS = [
    "hnht_central_machine_heating_on_off",
    "static_heating_on_off",
    "underfloor_heating_on_off",
    "inner_capillary_tube_mats_on_off",
    "compressor_on_off",
    "hnlt_central_machine_supply_on_off",
]

THRESHOLD_RULES = [
    ThresholdRule("static_heating_thermal_load", lower=-100, upper=100),
    ThresholdRule("static_heating_volume_flow", lower=0, upper=1),
    ThresholdRule("hnht_central_machine_heating_thermal_load", lower=-100, upper=100),
    ThresholdRule("hnht_central_machine_heating_volume_flow"),
    ThresholdRule("underfloor_heating_thermal_load", lower=-100, upper=100),
    ThresholdRule("underfloor_heating_volume_flow", lower=0, upper=10),
    ThresholdRule("inner_capillary_tube_mats_thermal_load", lower=-100, upper=100),
    ThresholdRule("inner_capillary_tube_mats_volume_flow", lower=0, upper=10),
    ThresholdRule("compressor_thermal_load", lower=-30, upper=30),
    ThresholdRule("compressor_volume_flow"),
    ThresholdRule("hnlt_central_machine_supply_thermal_load", lower=-100, upper=100),
    ThresholdRule("hnlt_central_machine_supply_volume_flow"),
]


def load_raw_timeseries(file_path: Path) -> pd.DataFrame:
    df = pd.read_csv(
        file_path,
        sep=";",
        decimal=",",
        parse_dates=["Time (with timezone)"],
        index_col="Time (with timezone)",
    )
    # normalize index tz
    df.index = pd.to_datetime(df.index, utc=True).tz_convert(TZ)
    return df


def log_nan_info(df: pd.DataFrame) -> None:
    for col in df.columns:
        logger.info("Column: %s", col)
        logger.info("  Total NaNs: %s", df[col].isna().sum())
        logger.info("  First datetime where value is not NaN: %s", df[col].first_valid_index())


def clean_nans(df: pd.DataFrame) -> pd.DataFrame:
    return replace_nan(df, df.columns.tolist())


def rename_columns(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns=COLUMN_RENAME_MAP)


def add_eta_without_hnht_hnlt_electric_power(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate the non-network load, treating heat-pump power as zero before installation."""
    heat_pump_power = df["heat_pump_1_electric_power"].ffill().fillna(0)
    df["heat_pump_1_electric_power"] = heat_pump_power
    df["eta_without_hnht_hnlt_electric_power"] = (
        df["eta_total_electric_power"] + df["chp1_electric_power"] + df["chp2_electric_power"] - heat_pump_power
    )
    return df


def clip_below_zero(series: pd.Series) -> pd.Series:
    return series.clip(lower=0)


def apply_onoff_mask(df: pd.DataFrame, *, on_col: str, cols_to_zero_when_off: list[str]) -> pd.DataFrame:
    # when off => set specified columns to 0
    off = df[on_col] == 0
    df.loc[off, cols_to_zero_when_off] = 0
    return df


def apply_flow_load_consistency(df: pd.DataFrame, *, flow_col: str, load_col: str) -> pd.DataFrame:
    # if flow is 0 => load must be 0 (vectorized)
    df.loc[df[flow_col] == 0, load_col] = 0
    return df


def enforce_physical_constraints(df: pd.DataFrame) -> pd.DataFrame:
    """Clip negative flows and zero flows and loads for inactive systems."""
    for system in (
        "static_heating",
        "hnht_central_machine_heating",
        "underfloor_heating",
        "inner_capillary_tube_mats",
        "compressor",
        "hnlt_central_machine_supply",
    ):
        flow_col = f"{system}_volume_flow"
        df[flow_col] = clip_below_zero(df[flow_col])
        df = apply_onoff_mask(df, on_col=f"{system}_on_off", cols_to_zero_when_off=[flow_col])
        df = apply_flow_load_consistency(df, flow_col=flow_col, load_col=f"{system}_thermal_load")

    return df


def apply_thresholds_and_nan_rules(df: pd.DataFrame) -> pd.DataFrame:
    """Remove configured outliers and forward-fill missing values.

    Threshold filtering is applied only when both bounds are defined. If either
    bound is missing, the values are left unfiltered, while NaNs are still
    forward-filled when ``replace_nan`` is enabled for the rule.
    """
    for rule in THRESHOLD_RULES:
        if rule.lower is not None and rule.upper is not None:
            df = apply_threshold_to_column(
                df,
                rule.column,
                lower_threshold=rule.lower,
                upper_threshold=rule.upper,
            )
        if rule.replace_nan:
            df = replace_nan(df, rule.column)
    return df


def convert_onoff_to_int(df: pd.DataFrame) -> pd.DataFrame:
    df[ONOFF_COLUMNS] = df[ONOFF_COLUMNS].astype(int)
    return df


def add_extra_columns(df: pd.DataFrame) -> pd.DataFrame:
    df["zero_thermal_load"] = 0
    df["bsetstatusonalgorithm"] = 1
    # Heating mode is active from September through March.
    df["bheatingmodeactivated"] = (~df.index.month.isin(range(4, 9))).astype(int)
    return df


def add_hour_column(df: pd.DataFrame) -> pd.DataFrame:
    df["hour"] = df.index.hour + df.index.minute / 60 + df.index.second / 3600 + df.index.microsecond / 3_600_000_000
    return df


def make_loads_negative(df: pd.DataFrame, load_cols: list[str]) -> pd.DataFrame:
    df[load_cols] = -df[load_cols].abs()
    return df


def make_loads_positive(df: pd.DataFrame, load_cols: list[str]) -> pd.DataFrame:
    df[load_cols] = df[load_cols].clip(lower=0)
    return df


def remove_thermal_loads_for_summer(df: pd.DataFrame) -> pd.DataFrame:
    # These consumers are routed away from the heating networks in April-August.
    summer = df["bheatingmodeactivated"] == 0
    df.loc[
        summer,
        [
            "underfloor_heating_thermal_load",
            "underfloor_heating_volume_flow",
            "inner_capillary_tube_mats_thermal_load",
            "inner_capillary_tube_mats_volume_flow",
        ],
    ] = 0
    return df


def zero_columns_in_timerange(
    df: pd.DataFrame,
    columns: list[str],
    start: str | pd.Timestamp,
    end: str | pd.Timestamp | None = None,
) -> pd.DataFrame:
    """
    Set specified columns to zero within a time range.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame with a datetime index.
    columns : list[str]
        Columns to set to zero.
    start : str | pd.Timestamp
        Start timestamp (inclusive).
    end : str | pd.Timestamp | None
        End timestamp (inclusive). If None, applies from start onward.
    """

    start = pd.Timestamp(start, tz=TZ)

    if end is not None:
        end = pd.Timestamp(end, tz=TZ)
        mask = (df.index >= start) & (df.index <= end)
    else:
        mask = df.index >= start

    df.loc[mask, columns] = 0
    return df


def add_chp_index_and_feed_in_tariff(df: pd.DataFrame) -> pd.DataFrame:
    s = pd.Series(
        data=[x["value"] for x in CHP_INDEX_DATA],
        index=pd.to_datetime([x["valid_from"] for x in CHP_INDEX_DATA]).tz_localize(TZ),
    ).sort_index()

    df["chp_index"] = s.reindex(df.index, method="ffill")
    df["feed_in_tariff_euro_per_kWh"] = df["chp_index"] + CHP_REMUNERATION_FEED_IN_EURO_PER_KWH
    df["chp_remuneration_self_consumption_euro_per_kWh"] = CHP_REMUNERATION_SELF_CONSUMPTION_EURO_PER_KWH
    return df


def add_gas_price(df: pd.DataFrame) -> pd.DataFrame:
    df["gas_price_euro_per_kWh"] = GAS_PRICE_EURO_PER_KWH
    return df


def load_power_prices(base_dir: Path) -> pd.DataFrame:
    paths = [
        base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/el_price_and_emissions_2024.csv",
        base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/el_price_and_emissions_2025.csv",
        base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/el_price_and_emissions_2026.csv",
    ]
    frames = [
        pd.read_csv(p, usecols=["Datetime", "Strompreis", "CO₂-Emissionsfaktor des Strommix"], parse_dates=["Datetime"])
        for p in paths
    ]
    price_df = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["Datetime"]).sort_values("Datetime")

    price_df["Datetime"] = price_df["Datetime"].dt.tz_localize(TZ, ambiguous="NaT", nonexistent="shift_forward")

    return price_df.dropna(subset=["Datetime"]).set_index("Datetime")


def add_electricity_price_and_co2(df: pd.DataFrame, price_df: pd.DataFrame) -> pd.DataFrame:
    price_df = price_df.reindex(df.index, method="ffill")

    df["electricity_price_euro_per_kWh"] = (price_df["Strompreis"] / MWH_TO_KWH) + EL_BASE_PRICE_EURO_PER_KWH
    df["electricity_CO2_intensity_gCO2_per_kWh"] = price_df["CO₂-Emissionsfaktor des Strommix"]
    df["gas_CO2_intensity_gCO2_per_kWh"] = GAS_CO2_INTENSITY_GCO2_PER_KWH
    return df


def find_constant_periods(
    df: pd.DataFrame,
    columns: list[str],
    min_duration: timedelta = timedelta(minutes=10),
) -> pd.DataFrame:
    """
    Detect periods where given columns stay constant longer than min_duration,
    excluding periods where the constant value is 0.

    Returns a DataFrame with:
        column, start_time, end_time, duration, value
    """

    results = []

    for col in columns:
        series = df[col]

        # Identify change points
        change = series != series.shift()

        # Create group IDs for constant blocks
        group_id = change.cumsum()

        grouped = series.groupby(group_id)

        for _, group in grouped:
            value = group.iloc[0]

            # Skip zero and NaN blocks
            if value == 0 or pd.isna(value):
                continue

            start_time = group.index[0]
            end_time = group.index[-1]
            duration = end_time - start_time

            if duration >= min_duration:
                results.append(
                    {
                        "column": col,
                        "start_time": start_time,
                        "end_time": end_time,
                        "duration": duration,
                        "value": value,
                    }
                )

    return pd.DataFrame(results)


def save_as_utc_csv(df: pd.DataFrame, save_path: Path) -> None:
    out_df = df.copy()
    out_df.index = pd.to_datetime(out_df.index, utc=True).tz_convert("UTC")
    out_df.index.name = "Time (UTC)"
    out_df.index = out_df.index.tz_localize(None).strftime("%Y-%m-%d %H:%M:%S")
    out_df.to_csv(path_or_buf=save_path, sep=";", decimal=",")


def main() -> None:
    """
    This script loads the raw scenario data, applies cleaning and transformations, adds additional columns
    (like electricity price and CO2 intensity), and saves the cleaned dataset for historical data experiments.

    Required files:
    - raw scenario data from EnEffCo export
    - data on electricity prices and CO2 intensity for the relevant period e.g. from https://www.agora-energiewende.de/daten-tools/agorameter/live/chart/power_price_emission
    """

    base_dir = Path.cwd()
    data_dir = base_dir / "eta_factory_thermal_system_operation/eta_heating_networks/data"
    file_path = data_dir / "ETAFactory_HNHT_HNLT_ScenarioData_raw.csv"
    save_path = data_dir / "ETAFactory_HNHT_HNLT_ScenarioData.csv"

    df = load_raw_timeseries(file_path)
    log_nan_info(df)

    df = clean_nans(df)
    df = rename_columns(df)

    df = add_eta_without_hnht_hnlt_electric_power(df)

    df = enforce_physical_constraints(df)
    df = apply_thresholds_and_nan_rules(df)
    df = convert_onoff_to_int(df)
    df = add_extra_columns(df)
    df = add_hour_column(df)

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

    # set CMH to 0 because of heat meter error
    df = zero_columns_in_timerange(
        df,
        columns=[
            "hnht_central_machine_heating_on_off",
            "hnht_central_machine_heating_thermal_load",
            "hnht_central_machine_heating_volume_flow",
        ],
        start="2024-11-01 00:00:00",
    )

    df = add_chp_index_and_feed_in_tariff(df)
    price_df = load_power_prices(base_dir)
    df = add_electricity_price_and_co2(df, price_df)
    df = add_gas_price(df)

    constant_periods = find_constant_periods(
        df,
        columns=[
            "hnht_central_machine_heating_thermal_load",
            "static_heating_thermal_load",
            "eta_total_electric_power",
            "t_amb",
        ],
        min_duration=timedelta(minutes=120),
    )
    if not constant_periods.empty:
        logger.info("Constant periods found in the specified columns.")
        logger.info(constant_periods)

    save_as_utc_csv(df, save_path)


if __name__ == "__main__":
    main()
