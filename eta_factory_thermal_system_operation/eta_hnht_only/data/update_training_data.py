import logging
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.common.data_processing import (
    apply_threshold_to_column,
    replace_nan,
)

logger = logging.getLogger(__name__)

KG_PER_S_TO_CUBIC_METERS_PER_HOUR = 3.6


def get_working_hours_flag(timestamp):
    # Prüfen, ob der Tag Montag bis Freitag ist und ob die Uhrzeit zwischen 06:00 und 16:00 liegt
    if timestamp.weekday() < 5 and 8 <= timestamp.hour < 18:
        return 1
    return 0


# Construct the full path by combining the working directory with the relative path to the CSV
base_dir = Path.cwd()

file_path = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_TrainingData_2024_raw.csv"
save_path = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_TrainingData_2024.csv"

# Load the CSV file using the constructed file path
dataframe = pd.read_csv(
    file_path,
    sep=";",
    decimal=",",
    parse_dates=["Time (with timezone)"],
    index_col="Time (with timezone)",  # Optional: set the time column as the DataFrame index
    infer_datetime_format=True,  # Helps to speed up datetime parsing
)

# ---- log information ----

# Iterate through each column
for col in dataframe.columns:
    total_nans = dataframe[col].isna().sum()  # Count NaNs in the column
    first_valid_index = dataframe[col].first_valid_index()  # Get first non-NaN datetime

    logger.info("Column: %s", col)
    logger.info("  Total NaNs: %s", total_nans)
    logger.info("  First datetime where value is not NaN: %s", first_valid_index)


# ---- clean data ----

column_names = dataframe.columns.tolist()
dataframe = replace_nan(dataframe, column_names)  # replace all nans

# cut df, because some data points are only available from 2024-08-06

cutoff_datetime = pd.Timestamp("2024-08-01 00:00:00+01:00")  # Define the cutoff datetime
dataframe = dataframe.loc[dataframe.index >= cutoff_datetime]  # Filter the DataFrame starting from the cutoff date

# ---- rename columns ----

dataframe = dataframe.rename(columns={"WT_WW-P-50.215.Zust_B": "hex1_on_off"})
dataframe = dataframe.rename(columns={"WT_WW-P-50.215.ThHy_P.WMZ215": "hex1_thermal_load"})

### calculate mass flow hex 1 HNHT side
# calculate mass flow in kg/s
dataframe["hex1_mass_flow_hnht"] = (
    dataframe["hex1_thermal_load"]
    * 1000
    / (4183 * (dataframe["ThSp_VC-100E.395.ThHy_T_ob"] - dataframe["WT_WW-P-50.215.ThHy_ext.PU315"]))
)
# convert from kg/s to m^3/h
dataframe["hex1_mass_flow_hnht"] = dataframe["hex1_mass_flow_hnht"] * KG_PER_S_TO_CUBIC_METERS_PER_HOUR
# clip mass flow to measures mass flow of pump
dataframe["hex1_mass_flow_hnht"] = dataframe["hex1_mass_flow_hnht"].clip(upper=dataframe["WT_WW-P-50.215.ThHy_Q.PU315"])

dataframe = dataframe.rename(columns={"HKK_HWV.300.ThHy_P.WMZ300": "central_machine_heating_thermal_load"})
dataframe = dataframe.rename(columns={"HKK_HWV.300.ThHy_Q.WMZ300": "central_machine_heating_mass_flow"})
dataframe = dataframe.rename(columns={"HKK_HWV.300.Zust_B": "central_machine_heating_on_off"})

dataframe = dataframe.rename(columns={"HKK_StH.350.ThHy_P.WMZ350": "static_heating_thermal_load"})
dataframe = dataframe.rename(columns={"HKK_StH.350.ThHy_Q.WMZ350": "static_heating_mass_flow"})
dataframe = dataframe.rename(columns={"HKK_StH.350.Zust_B.PU350": "static_heating_on_off"})

dataframe = dataframe.rename(columns={"Sonst_WSta.Atmo_T_Luft": "t_amb"})
dataframe = dataframe.rename(columns={"EV_NVP.Elek_P.Gesamt": "eta_total_electric_power"})
dataframe = dataframe.rename(columns={"EV_NVP.Elek_P.TGA": "eta_tbe_electric_power"})

dataframe = dataframe.rename(columns={"BHKW_VB-EM6-15.321.Elek_P.BHKW321": "chp1_electric_power"})  # unit kW
dataframe = dataframe.rename(columns={"BHKW_VB-EM9-20.322.Elek_P.BHKW322": "chp2_electric_power"})  # unit kW

dataframe = dataframe.rename(columns={"Sonst_GA.Zust_B.bProdMode": "bproductionmodeactivated"})

# unit conversion:

dataframe["central_machine_heating_mass_flow"] = dataframe["central_machine_heating_mass_flow"]  # unit is m^3/h
dataframe["static_heating_mass_flow"] = dataframe["static_heating_mass_flow"]  # unit is m^3/h

# filter out bProductionModeActivated if necessary
dataframe["eta_without_hnht_electric_power"] = (
    dataframe["eta_total_electric_power"] + dataframe["chp1_electric_power"] + dataframe["chp2_electric_power"]
)  # unit kW

# ---- set mass flow to 0 system is off ----
# ---- set mass flow >= 0 ----
# ---- set heat flow to 0 of mass flow is 0 ----

dataframe["hex1_mass_flow_hnht"] = dataframe["hex1_mass_flow_hnht"].apply(lambda x: x if x >= 0 else 0)
dataframe["hex1_mass_flow_hnht"] = dataframe.apply(
    lambda row: 0 if row["hex1_on_off"] == 0 else row["hex1_mass_flow_hnht"], axis=1
)
dataframe["hex1_thermal_load"] = dataframe.apply(
    lambda row: 0 if row["hex1_mass_flow_hnht"] == 0 else row["hex1_thermal_load"], axis=1
)

dataframe["static_heating_mass_flow"] = dataframe["static_heating_mass_flow"].apply(lambda x: x if x >= 0 else 0)
dataframe["static_heating_mass_flow"] = dataframe.apply(
    lambda row: 0 if row["static_heating_on_off"] == 0 else row["static_heating_mass_flow"], axis=1
)
dataframe["static_heating_thermal_load"] = dataframe.apply(
    lambda row: 0 if row["static_heating_mass_flow"] == 0 else row["static_heating_thermal_load"], axis=1
)

dataframe["central_machine_heating_mass_flow"] = dataframe["central_machine_heating_mass_flow"].apply(
    lambda x: x if x >= 0 else 0
)
dataframe["central_machine_heating_mass_flow"] = dataframe.apply(
    lambda row: 0 if row["central_machine_heating_on_off"] == 0 else row["central_machine_heating_mass_flow"], axis=1
)
dataframe["central_machine_heating_thermal_load"] = dataframe.apply(
    lambda row: 0 if row["central_machine_heating_mass_flow"] == 0 else row["central_machine_heating_thermal_load"],
    axis=1,
)

###########

dataframe = apply_threshold_to_column(dataframe, "hex1_thermal_load", lower_threshold=-100, upper_threshold=100)
dataframe = replace_nan(dataframe, "hex1_thermal_load")
dataframe = replace_nan(dataframe, "hex1_mass_flow_hnht")

dataframe = apply_threshold_to_column(
    dataframe, "static_heating_thermal_load", lower_threshold=-100, upper_threshold=100
)
dataframe = replace_nan(dataframe, "static_heating_thermal_load")
dataframe = apply_threshold_to_column(dataframe, "static_heating_mass_flow", lower_threshold=0, upper_threshold=1)
dataframe = replace_nan(dataframe, "static_heating_mass_flow")

dataframe = apply_threshold_to_column(
    dataframe, "central_machine_heating_thermal_load", lower_threshold=-100, upper_threshold=100
)
dataframe = replace_nan(dataframe, "central_machine_heating_thermal_load")
dataframe = replace_nan(dataframe, "central_machine_heating_mass_flow")

# ---- change column type from float to int----

dataframe["hex1_on_off"] = dataframe["hex1_on_off"].astype(int)
dataframe["central_machine_heating_on_off"] = dataframe["central_machine_heating_on_off"].astype(int)
dataframe["static_heating_on_off"] = dataframe["static_heating_on_off"].astype(int)

# ---- create extra columns ----

dataframe["zero_thermal_load"] = 0  # generate placeholder column for thermal load of 0
dataframe["bsetstatusonalgorithm"] = 1  # turn on consumer systems
dataframe["bheatingmodeactivated"] = 1  # activate heating mode of building for winter period

# having loads negative
dataframe["hex1_thermal_load"] = -1 * dataframe["hex1_thermal_load"]
dataframe["static_heating_thermal_load"] = -1 * dataframe["static_heating_thermal_load"]
dataframe["central_machine_heating_thermal_load"] = -1 * dataframe["central_machine_heating_thermal_load"]

dataframe["hex1_thermal_load"] = dataframe["hex1_thermal_load"].apply(lambda x: x if x <= 0 else 0)
dataframe["static_heating_thermal_load"] = dataframe["static_heating_thermal_load"].apply(lambda x: x if x <= 0 else 0)
dataframe["central_machine_heating_thermal_load"] = dataframe["central_machine_heating_thermal_load"].apply(
    lambda x: x if x <= 0 else 0
)

dataframe = dataframe.drop(columns=["WT_WW-P-50.215.ThHy_Q.PU315"])

# ---- get price data ----

# Generate sine-based electricity price with 2 peaks per day
# Frequency: 2 cycles per 24 hours -> frequency = 2 * pi * (hour + minute/60)/24
amplitude = 0.1  # Adjust peak height
base_price = 0.2  # Base price level

dataframe.index = pd.to_datetime(dataframe.index, utc=True)
time_in_hours = dataframe.index.hour + dataframe.index.minute / 60
dataframe["electricity_price_sin"] = base_price + amplitude * np.sin(2 * np.pi * time_in_hours / 12)

# ---- save df ----
dataframe.index = dataframe.index.strftime("%Y-%m-%d %H:%M:%S")
dataframe.to_csv(path_or_buf=save_path, sep=";", decimal=",")
