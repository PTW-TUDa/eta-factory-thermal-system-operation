from pathlib import Path

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.eneffco_connector import get_eneffco_data

# Construct the full path by combining the working directory with the relative path to the CSV
save_path = (
    Path.cwd()
    / "eta_factory_thermal_system_operation"
    / "eta_heating_networks"
    / "data"
    / "ETAFactory_HNHT_HNLT_ScenarioData_raw.csv"
).resolve()

datapoints_hnht_central_machine_heating = [
    "HKK_HWV.300.ThHy_P.WMZ300",  # Central Machine Heating QFlow
    "HKK_HWV.300.ThHy_Q.WMZ300",  # Central Machine Heating mass flow
    "HKK_HWV.300.Zust_B",  # Central Machine Heating On/Off
]

datapoints_static_heating = [
    "HKK_StH.350.ThHy_P.WMZ350",  # static heating QFlow
    "HKK_StH.350.ThHy_Q.WMZ350",  # static heating mass flow
    "HKK_StH.350.Zust_B.PU350",  # static heating On/Off
]

datapoints_underfloor_heating = [
    "HKK_FBH.425.ThHy_P.WMZ425",  # underfloor heating QFlow
    "HKK_FBH.425.ThHy_Q.WMZ425",  # underfloor heating mass flow
    "HKK_FBH.425.Zust_B",  # underfloor heating On/Off
]
datapoints_innercapillary_tube_mats = [
    "HKK_KaRo-I.500.ThHy_P.WMZ405",  # inner capillary tube mats QFlow
    "HKK_KaRo-I.500.ThHy_Q.WMZ405",  # inner capillary tube mats mass flow
    "HKK_KaRo-I.500.Zust_B",  # inner capillary tube mats On/Off
]
datapoints_compressor = [
    "DLK_GA22VSD.251.ThHy_P.WMZ251",  # compressor QFlow
    "DLK_GA22VSD.251.ThHy_Q.WMZ251",  # compressor mass flow
    "DLK_GA22VSD.251.Zust_B.PU251",  # compressor On/Off
]
# this datapoints is referred to the DC-System but includes supply of other machines too
datapoints_hnlt_central_machine_supply = [
    "EV_DCV.245.ThHy_P.WMZ245",  # central machine supply QFlow
    "EV_DCV.245.ThHy_Q.WMZ245",  # central machine supply mass flow
    "EV_DCV.245.Zust_B.PU245",  # central machine supply On/Off
]

datapoints_other = [
    "Sonst_WSta.Atmo_T_Luft",  # ambient temperature
    "EV_NVP.Elek_P.TGA",  # el consumption of TGA
    "EV_NVP.Elek_P.Gesamt",  # total el consumption ETA
    "BHKW_VB-EM6-15.321.Elek_P.BHKW321",  # el consumption chp1
    "BHKW_VB-EM9-20.322.Elek_P.BHKW322",  # el consumption chp2
    "WKM_VC-200-G.242.Elek_P.EM342",  # el consumption heat pump hnh/hnlt
    "Sonst_GA.Zust_B.bProdMode",  # bProductionModeActivated
]

raw_df = get_eneffco_data(
    datapoints=(
        datapoints_hnht_central_machine_heating
        + datapoints_underfloor_heating
        + datapoints_innercapillary_tube_mats
        + datapoints_static_heating
        + datapoints_compressor
        + datapoints_hnlt_central_machine_supply
        + datapoints_other
    ),
    from_time="2024-08-10 00:00:00",
    to_time="2025-12-09 00:00:00",  # afterwards the electric load meter of the ETA Factory is faulty
)

raw_df.to_csv(path_or_buf=save_path, sep=";", decimal=",")
