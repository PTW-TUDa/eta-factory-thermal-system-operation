import logging
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.common.data_processing import (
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
VOL_FLOW_CORR_FACTOR = 1.453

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
    "WT_WW-P-50.215.Zust_B": "hex1_on_off",
    "WT_WW-P-50.215.ThHy_P.WMZ215": "hex1_thermal_load",
    "HKK_HWV.300.ThHy_P.WMZ300": "central_machine_heating_thermal_load",
    "HKK_HWV.300.ThHy_Q.WMZ300": "central_machine_heating_volume_flow",
    "HKK_HWV.300.Zust_B": "central_machine_heating_on_off",
    "HKK_StH.350.ThHy_P.WMZ350": "static_heating_thermal_load",
    "HKK_StH.350.ThHy_Q.WMZ350": "static_heating_volume_flow",
    "HKK_StH.350.Zust_B.PU350": "static_heating_on_off",
    "Sonst_WSta.Atmo_T_Luft": "t_amb",
    "EV_NVP.Elek_P.Gesamt": "eta_total_electric_power",
    "BHKW_VB-EM6-15.321.Elek_P.BHKW321": "chp1_electric_power",
    "BHKW_VB-EM9-20.322.Elek_P.BHKW322": "chp2_electric_power",
    "Sonst_GA.Zust_B.bProdMode": "bproductionmodeactivated",
}

ONOFF_COLUMNS = ["hex1_on_off", "central_machine_heating_on_off", "static_heating_on_off"]

THRESHOLD_RULES = [
    ThresholdRule("hex1_thermal_load", lower=-100, upper=100),
    ThresholdRule("static_heating_thermal_load", lower=-100, upper=100),
    ThresholdRule("static_heating_volume_flow", lower=0, upper=1),
    ThresholdRule("central_machine_heating_thermal_load", lower=-100, upper=100),
    ThresholdRule("central_machine_heating_volume_flow"),
    ThresholdRule("hex1_volume_flow_hnht"),
]

DROP_COLUMNS = ["WT_WW-P-50.215.ThHy_Q.PU315"]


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


def compute_hex1_volume_flow_hnht(df: pd.DataFrame) -> pd.DataFrame:
    delta_t = df["ThSp_VC-100E.395.ThHy_T_ob"] - df["WT_WW-P-50.215.ThHy_ext.PU315"]
    mass_flow_kg_s = df["hex1_thermal_load"] * 1000 / (4183 * delta_t)
    df["hex1_volume_flow_hnht"] = mass_flow_kg_s * KG_PER_S_TO_CUBIC_METERS_PER_HOUR * VOL_FLOW_CORR_FACTOR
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
    # HEX1
    df["hex1_volume_flow_hnht"] = clip_below_zero(df["hex1_volume_flow_hnht"])
    df = apply_onoff_mask(df, on_col="hex1_on_off", cols_to_zero_when_off=["hex1_volume_flow_hnht"])
    df = apply_flow_load_consistency(df, flow_col="hex1_volume_flow_hnht", load_col="hex1_thermal_load")

    # static heating
    df["static_heating_volume_flow"] = clip_below_zero(df["static_heating_volume_flow"])
    df = apply_onoff_mask(df, on_col="static_heating_on_off", cols_to_zero_when_off=["static_heating_volume_flow"])
    df = apply_flow_load_consistency(df, flow_col="static_heating_volume_flow", load_col="static_heating_thermal_load")

    # central machine heating
    df["central_machine_heating_volume_flow"] = clip_below_zero(df["central_machine_heating_volume_flow"])
    df = apply_onoff_mask(
        df,
        on_col="central_machine_heating_on_off",
        cols_to_zero_when_off=["central_machine_heating_volume_flow"],
    )

    return apply_flow_load_consistency(
        df,
        flow_col="central_machine_heating_volume_flow",
        load_col="central_machine_heating_thermal_load",
    )


def apply_thresholds_and_nan_rules(df: pd.DataFrame) -> pd.DataFrame:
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
    df["bheatingmodeactivated"] = 1
    return df


def make_loads_negative(df: pd.DataFrame, load_cols: list[str]) -> pd.DataFrame:
    df[load_cols] = -1 * df[load_cols]
    df[load_cols] = df[load_cols].clip(upper=0)  # ensure never positive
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


def add_mpc_columns(df: pd.DataFrame) -> pd.DataFrame:
    df["price_el"] = df["electricity_price_euro_per_kWh"] / 3600
    df["price_gas"] = df["gas_price_euro_per_kWh"] / 3600
    df["consumption"] = -(
        df["central_machine_heating_thermal_load"] + df["static_heating_thermal_load"] + df["hex1_thermal_load"]
    )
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
    file_path = (
        base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData_raw.csv"
    )
    save_path = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData.csv"

    df = load_raw_timeseries(file_path)
    log_nan_info(df)

    df = clean_nans(df)
    df = rename_columns(df)

    df = compute_hex1_volume_flow_hnht(df)

    df["eta_without_hnht_electric_power"] = (
        df["eta_total_electric_power"] + df["chp1_electric_power"] + df["chp2_electric_power"]
    )

    df = enforce_physical_constraints(df)
    df = apply_thresholds_and_nan_rules(df)
    df = convert_onoff_to_int(df)
    df = add_extra_columns(df)

    df = make_loads_negative(
        df,
        [
            "hex1_thermal_load",
            "static_heating_thermal_load",
            "central_machine_heating_thermal_load",
        ],
    )

    df = df.drop(columns=DROP_COLUMNS)

    # set CMH to 0 because of heat meter error
    df = zero_columns_in_timerange(
        df,
        columns=[
            "central_machine_heating_on_off",
            "central_machine_heating_thermal_load",
            "central_machine_heating_volume_flow",
        ],
        start="2024-11-01 00:00:00",
    )

    # set HEX1 to 0 during a period with data base downtime
    df = zero_columns_in_timerange(
        df, columns=["hex1_thermal_load", "hex1_on_off"], start="2024-12-20 17:00:00", end="2024-12-22 13:00:00"
    )

    df = add_chp_index_and_feed_in_tariff(df)
    price_df = load_power_prices(base_dir)
    df = add_electricity_price_and_co2(df, price_df)
    df = add_gas_price(df)
    df = add_mpc_columns(df)

    constant_periods = find_constant_periods(
        df,
        columns=[
            "hex1_thermal_load",
            "central_machine_heating_thermal_load",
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
