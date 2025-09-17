import logging
from pathlib import Path

from eta_factory_thermal_system_operation.parameter_identification.common.utils import (
    find_mean_init_values,
    get_scenario_id_to_ext_id_mappings,
)
from eta_factory_thermal_system_operation.parameter_identification.fmu_parameter_identification import (
    FMUParameterIdentification,
)

logging.basicConfig(format="%(message)s", level=logging.INFO)

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


# common paths
path_results = Path("eta_factory_thermal_system_operation") / "eta_hnht_only" / "results"
path_to_fmu = Path("eta_factory_thermal_system_operation") / "eta_hnht_only" / "environment" / "eta_hnht_only.fmu"

# specific paths for scenario
path_to_scenario_csv = path_results / "eta_hnht_only_live_20250916" / "experiment_1_000-01_episode_real2sim.csv"
path_to_results_csv = path_results / "eta_hnht_only_live_20250916" / "experiment_1_000-01_episode.csv"
series_name = "parameter_identification_20250916"
episode_duration = SECONDS_PER_HOUR * 6
run_name = "experiment_1"

# setting variance limits for all variance parameters
all_variances = {
    "CHP1System_P_el_nominal": [6000 * 0.8, 6000 * 1.2],
    "CHP1System_P_gas_nominal": [22200 * 0.8, 22200 * 1.2],
    "CHP1System_P_gas_calibration_factor": [1 * 0.8, 1 * 1.2],
    "CHP1System_dp_nominal": [5000 * 0.5, 5000 * 2],
    "CHP2System_P_el_nominal": [8500 * 0.8, 8500 * 1.2],
    "CHP2System_P_gas_nominal": [30100 * 0.8, 30100 * 1.2],
    "CHP2System_P_gas_calibration_factor": [1 * 0.8, 1 * 1.2],
    "CHP2System_dp_nominal": [5000 * 0.5, 5000 * 2],
    "CondensingBoilerSystem_P_gas_nominal": [26000 * 0.8, 26000 * 1.2],
    "CondensingBoilerSystem_P_gas_calibration_factor": [1 * 0.8, 1 * 1.2],
    "CondensingBoilerSystem_dp_nominal": [1, 2e5],
    "VSIStorageSystem_dp_nominal": [1, 2e5],
}

initial_guess_dict = find_mean_init_values(all_variances)

initial_guess_dict["CondensingBoilerSystem_dp_nominal"] = 1
initial_guess_dict["VSIStorageSystem_dp_nominal"] = 1

# mapping csv columns to init values: "name_in_fmu":{"name_in_csv"}
model_parameters = {
    "BufferStorage_T_start_upper": {"name": "buffer_storage_upper_temperature", "add": 273.15, "multiply": 1},
    "BufferStorage_T_start_mid": {"name": "buffer_storage_mid_temperature", "add": 273.15, "multiply": 1},
    "BufferStorage_T_start_lower": {"name": "buffer_storage_lower_temperature", "add": 273.15, "multiply": 1},
    "VSIStorageSystem_T_start_upper": {"name": "vsi_storage_upper_temperature", "add": 273.15, "multiply": 1},
    "VSIStorageSystem_T_start_mid": {"name": "vsi_storage_mid_temperature", "add": 273.15, "multiply": 1},
    "VSIStorageSystem_T_start_lower": {"name": "vsi_storage_lower_temperature", "add": 273.15, "multiply": 1},
}

# mapping csv columns to fmu inputs: {csv-file name: fmu input name}
csv_to_fmu_inputs = get_scenario_id_to_ext_id_mappings(
    [
        Path("eta_factory_thermal_system_operation")
        / "eta_hnht_only"
        / "environment"
        / "state_variables"
        / "StateVar_AutomaticMode.csv"
    ]
)

experiment_list = [
    {
        "fmu_output_to_scenario_target": {
            "HNHT.CHP1System.P_gas": "HNHT.CHP1System.P_gas",
            "HNHT.CHP1System.P_el": "HNHT.CHP1System.P_el",
            "HNHT.CHP2System.P_gas": "HNHT.CHP2System.P_gas",
            "HNHT.CHP2System.P_el": "HNHT.CHP2System.P_el",
            "HNHT.CondensingBoilerSystem.P_gas": "HNHT.CondensingBoilerSystem.P_gas",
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


# init identificator
parameter_identificator = FMUParameterIdentification(
    path_results=path_results,
    path_to_fmu=path_to_fmu,
    path_to_scenario_csv=path_to_scenario_csv,
    path_to_results_csv=path_to_results_csv,
    series_name=series_name,
)

for idx, experiment in enumerate(experiment_list):
    fmu_output_to_scenario_target = experiment["fmu_output_to_scenario_target"]
    PI_days = experiment["PI_days"]
    if PI_days:
        logging.info("Experiment %d: %s", idx + 1, fmu_output_to_scenario_target)
        logging.info("Days: %s", list(PI_days.keys()))

    for _, day in enumerate(PI_days.keys()):
        # choose most sensitive parameters and extract subset dict
        selected_keys = PI_days[day]
        selected_variances = {key: all_variances[key] for key in selected_keys}
        logging.info("Selected keys: %s", selected_keys)

        initial_guess = [initial_guess_dict[key] for key in selected_variances]
        logging.info("Initial guess: %s", initial_guess)

        # perform PI
        parameter_identificator.fmu_parameter_identification(
            model_parameters=model_parameters,
            initial_guess=initial_guess,
            variances=selected_variances,
            diff_step=0.1,
            step_size=30,
            episode_duration=episode_duration,
            scenario_to_fmu_inputs=csv_to_fmu_inputs,
            fmu_output_to_scenario_target=fmu_output_to_scenario_target,
            run_name=run_name,
        )
