import json
import logging
import sys
from pathlib import Path

from common.state_var_processing import get_scenario_id_to_ext_id_mappings

from eta_factory_thermal_system_operation.parameter_identification.common.parameter_identification import (
    fmu_parameter_identification,
)

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24

# load local package
current_file_path = Path(__file__)
root_path = current_file_path.parent.parent
sys.path.append(str(root_path))
logging.basicConfig(format="%(message)s", level=logging.INFO)


# set correct directory and saving path name
directory = current_file_path.parent / "results" / "parameter_identification"


# function to store results
def save_json(run_name, sa_result):
    file_path_json = directory / str(run_name + ".json")
    if not directory.exists():
        logging.info("Creating directory: %s", directory)
        directory.mkdir(parents=True)
    logging.info("Saving results to: %s", file_path_json)
    with Path.open(file_path_json, "w") as json_file:
        json.dump(sa_result, json_file)


# load default parameters
json_path = (
    Path("eta_factory_thermal_system_operation")
    / "eta_hnht_only"
    / "environment"
    / "fmu_parameters"
    / "fmu_params_baseline.json"
)
with Path.open(json_path, "r") as f:
    initial_guess_dict = json.load(f)

# setting variance limits for all variance parameters
all_variances = {
    "CHP1System_P_el_nominal": [6000 * 0.8, 6000 * 1.2],
    "CHP1System_P_gas_nominal": [22200 * 0.8, 22200 * 1.2],
    "CHP1System_dp_nominal": [5000 * 0.5, 5000 * 2],
    "CHP2System_P_el_nominal": [8500 * 0.8, 8500 * 1.2],
    "CHP2System_P_gas_nominal": [30100 * 0.8, 30100 * 1.2],
    "CHP2System_dp_nominal": [5000 * 0.5, 5000 * 2],
    "CondensingBoilerSystem_P_gas_nominal": [26000 * 0.8, 26000 * 1.2],
    "CondensingBoilerSystem_dp_nominal": [1, 1e5],
    "VSIStorageSystem_dp_nominal": [1, 1e5],
}


# mapping csv columns to init values: "name_in_fmu":{"name_in_csv"}
csv_inits = {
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
        "fmu_output_to_csv_target": {"HNHT.CHP1System.P_gas": "HNHT.CHP1System.P_gas"},
        "PI_days": {
            1: [
                "CHP1System_P_el_nominal",
                "CHP1System_P_gas_nominal",
                "CHP1System_dp_nominal",
                "CHP2System_P_el_nominal",
                "CHP2System_P_gas_nominal",
                "CHP2System_dp_nominal",
                "CondensingBoilerSystem_P_gas_nominal",
                "CondensingBoilerSystem_dp_nominal",
                "VSIStorageSystem_dp_nominal",
            ]
        },
    },
]

for idx, experiment in enumerate(experiment_list):
    fmu_output_to_csv_target = experiment["fmu_output_to_csv_target"]
    PI_days = experiment["PI_days"]
    if PI_days:
        logging.info("Experiment %d: %s", idx + 1, fmu_output_to_csv_target)
        logging.info("Days: %s", list(PI_days.keys()))

    step_size = 30

    for _, day in enumerate(PI_days.keys()):
        # choose most sensitive parameters and extract subset dict
        selected_keys = PI_days[day]
        selected_variances = {key: all_variances[key] for key in selected_keys}
        logging.info("Most sensitive parameters: %s", selected_keys)
        logging.info("day: %s", day)

        initial_guess = [initial_guess_dict[key] for key in selected_variances]
        logging.info("Initial guess: %s", initial_guess)

        # define run name
        run_name = "day_" + str(day) + "_" + str(next(iter(fmu_output_to_csv_target.values())))

        # perform PI
        pi_result = fmu_parameter_identification(
            initial_guess=initial_guess,
            diff_step=0.1,  # how much the PI varies the parameters in each episode
            plot=True,
            path_to_fmu="eta_factory_thermal_system_operation/eta_hnht_only/environment/eta_hnht_only.fmu",
            path_to_scenario_csv="eta_factory_thermal_system_operation/eta_hnht_only/results/eta_hnht_only_live_20250731/experiment_1_000-01_episode_real2sim.csv",
            csv_inits=csv_inits,
            variances=selected_variances,
            step_size=step_size,
            episode_duration=SECONDS_PER_HOUR * 6,
            csv_to_fmu_inputs=csv_to_fmu_inputs,
            fmu_output_to_csv_target=fmu_output_to_csv_target,
            days_per_experiment=day,
            path_to_results_csv="eta_factory_thermal_system_operation/eta_hnht_only/results/eta_hnht_only_live_20250731/experiment_1_000-01_episode.csv",
        )

        # print and save results
        logging.info("PI result: %s", pi_result)
        save_json(run_name=run_name, sa_result=pi_result)
