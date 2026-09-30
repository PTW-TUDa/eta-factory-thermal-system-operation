from pathlib import Path

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.eneffco_connector import get_eneffco_data

# Construct the full path by combining the working directory with the relative path to the CSV
save_path = (
    Path.cwd()
    / "eta_factory_thermal_system_operation"
    / "eta_hnht_only"
    / "data"
    / "ETAFactory_HNHT_ScenarioData_raw.csv"
).resolve()

datapoints_hex1 = [
    "WT_WW-P-50.215.ThHy_P.WMZ215",  # HEX1 QFlow
    "ThSp_VC-100E.395.ThHy_T_ob",  # HNHT Buffer upper temperature for mass flow calculation
    "WT_WW-P-50.215.ThHy_ext.PU315",  # PU315 external temperature for mass flow calculation
    "WT_WW-P-50.215.ThHy_Q.PU315",  # PU315 mass flow for mass flow calculation
    "WT_WW-P-50.215.Zust_B",  # HEX1 On/Off
]

datapoints_central_machine_heating = [
    "HKK_HWV.300.ThHy_P.WMZ300",  # Central Machine Heating QFlow
    "HKK_HWV.300.ThHy_Q.WMZ300",  # Central Machine Heating mass flow
    "HKK_HWV.300.Zust_B",  # Central Machine Heating On/Off
]

datapoints_static_heating = [
    "HKK_StH.350.ThHy_P.WMZ350",  # static heating QFlow
    "HKK_StH.350.ThHy_Q.WMZ350",  # static heating mass flow
    "HKK_StH.350.Zust_B.PU350",  # static heating On/Off
]

datapoints_other = [
    "Sonst_WSta.Atmo_T_Luft",  # ambient temperature
    "EV_NVP.Elek_P.TGA",  # el consumption of TGA
    "EV_NVP.Elek_P.Gesamt",  # total el consumption ETA
    "BHKW_VB-EM6-15.321.Elek_P.BHKW321",  # el consumption chp1
    "BHKW_VB-EM9-20.322.Elek_P.BHKW322",  # el consumption chp2
    "Sonst_GA.Zust_B.bProdMode",  # bProductionModeActivated
]

raw_df = get_eneffco_data(
    datapoints=datapoints_hex1 + datapoints_central_machine_heating + datapoints_static_heating + datapoints_other,
    from_time="2024-08-10 00:00:00",
    to_time="2025-12-09 00:00:00",  # afterwards the electric load meter of the ETA Factory is faulty
)

raw_df.to_csv(path_or_buf=save_path, sep=";", decimal=",")
