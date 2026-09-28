import logging
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.utils.fmu_parameter_identification.fmu_parameter_identification import (
    FMUParameterIdentification,
)
from eta_factory_thermal_system_operation.utils.fmu_parameter_identification.helpers import (
    find_mean_init_values,
    get_scenario_id_to_ext_id_mappings,
)

logging.basicConfig(format="%(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24

# setting variance limits for all variance parameters
ALL_VARIANCES = {
    "CHP1System_P_el_nominal": [6000 * 0.7, 6000 * 1.3],
    "CHP1System_P_gas_nominal": [22200 * 0.7, 22200 * 1.3],
    "CHP1System_P_gas_calibration_factor": [1 * 0.7, 1 * 1.3],
    "CHP1System_dp_nominal": [5000 * 0.5, 5000 * 2],
    "CHP2System_P_el_nominal": [8500 * 0.7, 8500 * 1.3],
    "CHP2System_P_gas_nominal": [30100 * 0.7, 30100 * 1.3],
    "CHP2System_P_gas_calibration_factor": [1 * 0.7, 1 * 1.3],
    "CHP2System_dp_nominal": [5000 * 0.5, 5000 * 2],
    "CondensingBoilerSystem_P_gas_nominal": [26000 * 0.7, 26000 * 1.3],
    "CondensingBoilerSystem_P_gas_calibration_factor": [1 * 0.7, 1 * 1.3],
    "CondensingBoilerSystem_dp_nominal": [3e4, 7e4],
    "VSIStorageSystem_dp_nominal": [1e4, 3e4],
}

# mapping csv columns to init values: "name_in_fmu":{"name_in_csv"}
MODEL_PARAMETERS = {
    "BufferStorage_T_start_upper": {"name": "buffer_storage_upper_temperature", "add": 273.15, "multiply": 1},
    "BufferStorage_T_start_mid": {"name": "buffer_storage_mid_temperature", "add": 273.15, "multiply": 1},
    "BufferStorage_T_start_lower": {"name": "buffer_storage_lower_temperature", "add": 273.15, "multiply": 1},
    "VSIStorageSystem_T_start_upper": {"name": "vsi_storage_upper_temperature", "add": 273.15, "multiply": 1},
    "VSIStorageSystem_T_start_mid": {"name": "vsi_storage_mid_temperature", "add": 273.15, "multiply": 1},
    "VSIStorageSystem_T_start_lower": {"name": "vsi_storage_lower_temperature", "add": 273.15, "multiply": 1},
}

HNHT_SIM2REAL_CVRMSE_GROUPS = {
    "buffer_cvrmse": {
        "kind": "columns",
        "columns": [
            ("HNHT.localState.fUpperTemperature", "HNHT_localState_fUpperTemperature", 1.0),
            ("HNHT.localState.fMidTemperature", "HNHT_localState_fMidTemperature", 1.0),
            ("HNHT.localState.fLowerTemperature", "HNHT_localState_fLowerTemperature", 1.0),
        ],
    },
    "vsi_cvrmse": {
        "kind": "columns",
        "columns": [
            (
                "HNHT.VSIStorageSystem.VSIStorage.localState.fUpperTemperature",
                "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature",
                1.0,
            ),
            (
                "HNHT.VSIStorageSystem.VSIStorage.localState.fMidTemperature",
                "HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature",
                1.0,
            ),
            (
                "HNHT.VSIStorageSystem.VSIStorage.localState.fLowerTemperature",
                "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature",
                1.0,
            ),
        ],
    },
    "el_cvrmse": {
        "kind": "sum",
        "real_column": "hnht_electricity_consumption",
        "energy_relative_error": "el_energy_relative_error",
        "columns": [
            ("HNHT.CHP1System.P_el", "HNHT_CHP1System_P_el", 1.0),
            (
                "HNHT.CHP1System.PU32x.pump_Physical.InterpolationTable_Power.y",
                "HNHT_CHP1System_PU32x_P_el",
                1e-3,
            ),
            ("HNHT.CHP2System.P_el", "HNHT_CHP2System_P_el", 1.0),
            (
                "HNHT.CHP2System.PU32x.pump_Physical.InterpolationTable_Power.y",
                "HNHT_CHP2System_PU32x_P_el",
                1e-3,
            ),
            (
                "HNHT.VSIStorageSystem.PU305.pump_Physical.InterpolationTable_Power.y",
                "HNHT_VSIStorageSystem_PU305_P_el",
                1e-3,
            ),
            (
                "HNHT.VSIStorageSystem.PU306.pump_Physical.InterpolationTable_Power.y",
                "HNHT_VSIStorageSystem_PU306_P_el",
                1e-3,
            ),
        ],
    },
    "gas_cvrmse": {
        "kind": "sum",
        "real_column": "hnht_gas_consumption",
        "energy_relative_error": "gas_energy_relative_error",
        "columns": [
            ("HNHT.CHP1System.P_gas", "HNHT_CHP1System_P_gas", 1.0),
            ("HNHT.CHP2System.P_gas", "HNHT_CHP2System_P_gas", 1.0),
            ("HNHT.CondensingBoilerSystem.P_gas", "HNHT_CondensingBoilerSystem_P_gas", 1.0),
        ],
    },
}

EXPERIMENT_LIST = [
    {
        "fmu_output_to_scenario_target": {
            "HNHT.CHP1System.P_gas": "HNHT_CHP1System_P_gas",
            "HNHT.CHP1System.P_el": "HNHT_CHP1System_P_el",
            "HNHT.CHP2System.P_gas": "HNHT_CHP2System_P_gas",
            "HNHT.CHP2System.P_el": "HNHT_CHP2System_P_el",
            "HNHT.CondensingBoilerSystem.P_gas": "HNHT_CondensingBoilerSystem_P_gas",
            "HNHT.localState.fLowerTemperature": "HNHT_localState_fLowerTemperature",
            "HNHT.localState.fMidTemperature": "HNHT_localState_fMidTemperature",
            "HNHT.localState.fUpperTemperature": "HNHT_localState_fUpperTemperature",
            "HNHT.VSIStorageSystem.VSIStorage.localState.fLowerTemperature": "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature",  # noqa: E501
            "HNHT.VSIStorageSystem.VSIStorage.localState.fMidTemperature": "HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature",  # noqa: E501
            "HNHT.VSIStorageSystem.VSIStorage.localState.fUpperTemperature": "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature",  # noqa: E501
        },
        "PI_days": {
            1: [
                "CHP1System_P_el_nominal",
                "CHP1System_P_gas_nominal",
                "CHP1System_P_gas_calibration_factor",
                "CHP1System_dp_nominal",
                "CHP2System_P_el_nominal",
                "CHP2System_P_gas_nominal",
                "CHP2System_P_gas_calibration_factor",
                "CHP2System_dp_nominal",
                "CondensingBoilerSystem_P_gas_nominal",
                "CondensingBoilerSystem_P_gas_calibration_factor",
                "CondensingBoilerSystem_dp_nominal",
                "VSIStorageSystem_dp_nominal",
            ]
        },
    },
]


# common paths
PATH_RESULTS = Path("eta_factory_thermal_system_operation") / "eta_hnht_only" / "results"
PATH_TO_FMU = Path("eta_factory_thermal_system_operation") / "eta_hnht_only" / "environment" / "eta_hnht_only.fmu"


# mapping csv columns to fmu inputs: {csv-file name: fmu input name}
CSV_TO_FMU_INPUTS = get_scenario_id_to_ext_id_mappings(
    [
        Path("eta_factory_thermal_system_operation")
        / "eta_hnht_only"
        / "experiments"
        / "fmu_parameter_identification"
        / "state_variables.csv"
    ]
)


def get_scenario_csv(path_to_results_csv, path_to_scenario_csv) -> pd.DataFrame:

    # specific paths for scenario
    # construct scenario csv for parameter identification with operating states from live experiment
    results_csv = pd.read_csv(path_to_results_csv, decimal=",", sep=";")
    scenario_csv = pd.read_csv(path_to_scenario_csv, decimal=",", sep=";")

    scenario_csv["HNHT_CHP1System_control_bSetStatusOnAlgorithm"] = results_csv["HNHT_CHP1System_CHP_bStatusOn"].astype(
        int
    )
    scenario_csv["HNHT_CHP2System_control_bSetStatusOnAlgorithm"] = results_csv["HNHT_CHP2System_CHP_bStatusOn"].astype(
        int
    )
    scenario_csv["HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"] = results_csv[
        "HNHT_CondensingBoilerSystem_controlState_bStatusOn"
    ].astype(int)
    scenario_csv["HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm"] = results_csv[
        "HNHT_VSIStorageSystem_controlState_bStatusOn"
    ].astype(int)
    scenario_csv["HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"] = results_csv[
        "HNHT_VSIStorageSystem_localState_bLoading"
    ].astype(int)
    target_setpoint_algorithm = np.where(results_csv["bProductionModeActivated"] >= 0.5, 74, 59)
    scenario_csv["HNHT_CHP1System_setSetPoint_fSetPointAlgorithm"] = target_setpoint_algorithm
    scenario_csv["HNHT_CHP2System_setSetPoint_fSetPointAlgorithm"] = target_setpoint_algorithm
    scenario_csv["HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm"] = target_setpoint_algorithm
    scenario_csv["bsetstatusonalgorithm"] = 1

    return scenario_csv


def run_parameter_identification() -> None:

    path_to_scenario_csv = (
        PATH_RESULTS / "automatic_mode_live_20260324_PI" / "experiment_1_000-01_episode_real2sim_identification.csv"
    )
    path_to_results_csv = (
        PATH_RESULTS / "automatic_mode_live_20260324_PI" / "experiment_1_000-01_episode_identification.csv"
    )
    series_name = "parameter_identification_20260324"
    episode_duration = SECONDS_PER_HOUR * 24 * 2  # 2 days identification
    run_name = "experiment_1"

    scenario_csv = get_scenario_csv(path_to_results_csv=path_to_results_csv, path_to_scenario_csv=path_to_scenario_csv)

    # init identificator
    parameter_identificator = FMUParameterIdentification(
        path_results=PATH_RESULTS,
        path_to_fmu=PATH_TO_FMU,
        scenario_csv=scenario_csv,
        path_to_results_csv=path_to_results_csv,
        series_name=series_name,
    )
    initial_guess_dict = find_mean_init_values(ALL_VARIANCES)

    for idx, experiment in enumerate(EXPERIMENT_LIST):
        fmu_output_to_scenario_target = experiment["fmu_output_to_scenario_target"]
        pi_days = experiment["PI_days"]
        if pi_days:
            logger.info("Experiment %d: %s", idx + 1, fmu_output_to_scenario_target)
            logger.info("Days: %s", list(pi_days.keys()))

        for _, day in enumerate(pi_days.keys()):
            # choose most sensitive parameters and extract subset dict
            selected_keys = pi_days[day]
            selected_variances = {key: ALL_VARIANCES[key] for key in selected_keys}
            logger.info("Selected keys: %s", selected_keys)

            initial_guess = [initial_guess_dict[key] for key in selected_variances]
            logger.info("Initial guess: %s", initial_guess)

            # perform PI
            parameter_identificator.fmu_parameter_identification(
                model_parameters=MODEL_PARAMETERS,
                initial_guess=initial_guess,
                variances=selected_variances,
                diff_step=0.1,
                step_size=60,
                episode_duration=episode_duration,
                scenario_to_fmu_inputs=CSV_TO_FMU_INPUTS,
                fmu_output_to_scenario_target=fmu_output_to_scenario_target,
                run_name=run_name,
                sim2real_cvrmse_groups=HNHT_SIM2REAL_CVRMSE_GROUPS,
            )


def validate_results() -> None:
    """Simulates only one episode with the baseline and identifided parameters"""

    path_to_scenario_csv = (
        PATH_RESULTS / "automatic_mode_live_20260324_PI" / "experiment_1_000-01_episode_real2sim_validation.csv"
    )
    path_to_results_csv = (
        PATH_RESULTS / "automatic_mode_live_20260324_PI" / "experiment_1_000-01_episode_validation.csv"
    )
    series_name = "parameter_identification_20260324"
    episode_duration = SECONDS_PER_HOUR * 24 * 1  # 1 day validation

    scenario_csv = get_scenario_csv(path_to_results_csv=path_to_results_csv, path_to_scenario_csv=path_to_scenario_csv)

    # init identificator
    parameter_identificator = FMUParameterIdentification(
        path_results=PATH_RESULTS,
        path_to_fmu=PATH_TO_FMU,
        scenario_csv=scenario_csv,
        path_to_results_csv=path_to_results_csv,
        series_name=series_name,
    )

    for _, experiment in enumerate(EXPERIMENT_LIST):
        fmu_output_to_scenario_target = experiment["fmu_output_to_scenario_target"]
        parameter_identificator.simulate_single_episode(
            model_parameters=MODEL_PARAMETERS,
            simulation_parameters={},
            step_size=60,
            episode_duration=episode_duration,
            scenario_to_fmu_inputs=CSV_TO_FMU_INPUTS,
            fmu_output_to_scenario_target=fmu_output_to_scenario_target,
            run_name="baseline_parameters_cvrmse",
            sim2real_cvrmse_groups=HNHT_SIM2REAL_CVRMSE_GROUPS,
        )
        parameter_identificator.simulate_single_episode(
            model_parameters=MODEL_PARAMETERS,
            simulation_parameters={
                "CHP1System_P_el_nominal": 7799.998366445433,
                "CHP1System_P_gas_nominal": 28859.819924421772,
                "CHP1System_P_gas_calibration_factor": 1.1857896110019797,
                "CHP1System_dp_nominal": 9999.999999999394,
                "CHP2System_P_el_nominal": 7425.144983125811,
                "CHP2System_P_gas_nominal": 23468.04186077391,
                "CHP2System_P_gas_calibration_factor": 1.2725063404027332,
                "CHP2System_dp_nominal": 4945.183998383051,
                "CondensingBoilerSystem_P_gas_nominal": 20739.632640638174,
                "CondensingBoilerSystem_P_gas_calibration_factor": 1.2999999959560598,
                "CondensingBoilerSystem_dp_nominal": 55916.933897851406,
                "VSIStorageSystem_dp_nominal": 26665.47384663971,
            },
            step_size=60,
            episode_duration=episode_duration,
            scenario_to_fmu_inputs=CSV_TO_FMU_INPUTS,
            fmu_output_to_scenario_target=fmu_output_to_scenario_target,
            run_name="identified_parameters_cvrmse",
            sim2real_cvrmse_groups=HNHT_SIM2REAL_CVRMSE_GROUPS,
        )


if __name__ == "__main__":
    run_parameter_identification()
    # validate_results()  # noqa: ERA001
