import json
import logging
import sys
from pathlib import Path

from parameter_identification.common.parameter_identification import fmu_parameter_identification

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


# setting variance limits for all variance parameters
all_variances = {
    "P_el_nom_P1": [22000 * 0.8, 22000 * 1.2],  # [W]
    "P_el_nom_P2": [22000 * 0.8, 22000 * 1.2],  # [W]
    "P_el_nom_P3": [22000 * 0.8, 22000 * 1.2],  # [W]
    "P_el_nom_P4": [55000 * 0.8, 55000 * 1.2],  # [W]
    "P_el_nom_P6": [55000 * 0.8, 55000 * 1.2],  # [W]
    "P_el_ven_nom_1": [11000 * 0.8, 11000 * 1.2],  # [W]
    "P_el_ven_nom_2": [11000 * 0.8, 11000 * 1.2],  # [W]
    "P_el_ven_nom_3": [11000 * 0.8, 11000 * 1.2],  # [W]
    "P_el_ven_nom_4": [11000 * 0.8, 11000 * 1.2],  # [W]
    "P_el_ven_nom_5": [11000 * 0.8, 11000 * 1.2],  # [W]
    "P_el_ven_nom_6": [11000 * 0.8, 11000 * 1.2],  # [W]
}

initial_guess_dict = {
    "P_el_nom_P1": [22000],  # [W]
    "P_el_nom_P2": [22000],  # [W]
    "P_el_nom_P3": [22000],  # [W]
    "P_el_nom_P4": [55000],  # [W]
    "P_el_nom_P6": [55000],  # [W]
    "P_el_ven_nom_1": [11000],  # [W]
    "P_el_ven_nom_2": [11000],  # [W]
    "P_el_ven_nom_3": [11000],  # [W]
    "P_el_ven_nom_4": [11000],  # [W]
    "P_el_ven_nom_5": [11000],  # [W]
    "P_el_ven_nom_6": [11000],  # [W]
}
# choose init parameters that should be set from csv values

"""
There is only one .csv file, where everything relevant is stored
One column should be used to init the starting temperature,
so the simulation and real system start from the same starting point.

"""
# mapping csv columns to init values
csv_inits = {
    "T_VL.T": {"name": "Vorlauftemperatur", "add": 273.15, "multiply": 1.0},
}
"""
aus csv Datei wird erster Startwert ausgelesen und in fmu initialisiert (auf höchster Ebene in FMU)
{"FMU-Benennung"}:{"name":csv-Bezeichnung}

#TODO: fix initialization.
Right now, init values need to be defined in the fmu to work properly.
init doesn't overwrite the init values defined in the fmu.
"""

# mapping csv columns to fmu inputs
"""
The real world data is stored in the .csv file, which should be input to the fmu
links:csv-Spaltenname, rechts: FMU-Name Input
diese Werte werden jeden Zeitschritt von csv an FMU geschrieben
Alles was in AFA_system als from_scenario=true deklariert ist.
"""
csv_to_fmu_inputs = {
    "air_temperature": "u_weather_DryBulbTemperature",
    "relative_humidity": "u_weather_RelativeHumidity",
    "air_pressure": "u_weather_AirPressure",
    "Q_Cold_2018": "CoolingDemandColdWater",
    "Q_Cool_2018": "CoolingDemandCoolingWater",
    "Q_demand_cooling": "u_Heat_demand",
}

csv_scaling_factors = {"Electrical_energy": 1e-3, "Energy_cumulated": 1e-3}

experiment_list = [
    {
        "fmu_output_to_csv_target": {"T_RL_output": "Ruecklauftemperatur"},
        "PI_days": {},
    },
    {
        "fmu_output_to_csv_target": {"T_VL_output": "Vorlauftemperatur"},
        "PI_days": {},
    },
    {
        "fmu_output_to_csv_target": {"electric_energy_KTs": "Energy_cumulated"},
        "PI_days": {
            6: [
                "P_el_ven_nom_1",
                "P_el_ven_nom_2",
                "P_el_ven_nom_3",
                "P_el_ven_nom_4",
                "P_el_ven_nom_5",
                "P_el_ven_nom_6",
                "P_el_nom_P1",
                "P_el_nom_P2",
                "P_el_nom_P3",
                "P_el_nom_P4",
                "P_el_nom_P6",
            ],
            7: [
                "P_el_ven_nom_1",
                "P_el_ven_nom_2",
                "P_el_ven_nom_3",
                "P_el_ven_nom_4",
                "P_el_ven_nom_5",
                "P_el_ven_nom_6",
                "P_el_nom_P1",
                "P_el_nom_P2",
                "P_el_nom_P3",
                "P_el_nom_P4",
                "P_el_nom_P6",
            ],
            8: [
                "P_el_ven_nom_1",
                "P_el_ven_nom_2",
                "P_el_ven_nom_3",
                "P_el_ven_nom_4",
                "P_el_ven_nom_5",
                "P_el_ven_nom_6",
                "P_el_nom_P1",
                "P_el_nom_P2",
                "P_el_nom_P3",
                "P_el_nom_P4",
                "P_el_nom_P6",
            ],
        },
    },
]

start_indices = [0, 780, 3400]

for idx, experiment in enumerate(experiment_list):
    fmu_output_to_csv_target = experiment["fmu_output_to_csv_target"]
    PI_days = experiment["PI_days"]
    if PI_days:
        logging.info("Experiment %d: %s", idx + 1, fmu_output_to_csv_target)
        logging.info("Days: %s", list(PI_days.keys()))

    step_size = 600

    for day_idx, day in enumerate(PI_days.keys()):
        start_csv_index = start_indices[day_idx]

        # choose most sensitive parameters and extract subset dict
        selected_keys = PI_days[day]
        selected_variances = {key: all_variances[key] for key in selected_keys}
        logging.info("Most sensitive parameters: %s", selected_keys)
        logging.info("day: %s", day)

        initial_guess = [initial_guess_dict[key][0] for key in selected_variances]
        logging.info("Initial guess: %s", initial_guess)
        logging.info("start_csv_index: %s", start_csv_index)

        # define run name
        run_name = "day_" + str(day) + "_" + str(next(iter(fmu_output_to_csv_target.values())))

        # perform PI
        pi_result = fmu_parameter_identification(
            initial_guess=initial_guess,
            diff_step=0.1,  # how much the PI varies the parameters in each episode
            plot=True,
            path_to_fmu=r"C:\GitHub\eiskig\EISKIG Applications\BOSCH\ReducedBoschSystem\
                environment\Bosch_KTs_PI_fixed_pumps.fmu",
            path_to_scenario_csv=r"C:\GitHub\eiskig\EISKIG Applications\BOSCH\ReducedBoschSystem\
                data\PI_data_input_OctNov2024.csv",
            start_csv_index=start_csv_index,  # csv headlines are not regarded as a line
            csv_inits=csv_inits,
            variances=selected_variances,
            step_size=step_size,
            episode_duration=86400 * 5,  # Dymola sim time for one episode
            csv_to_fmu_inputs=csv_to_fmu_inputs,
            fmu_output_to_csv_target=fmu_output_to_csv_target,
            day=day,
            overwrite_column=True,
            column_to_overwrite="Energy_cumulated",
            column_to_cumulate="Electrical_energy",
            csv_scaling_factors=csv_scaling_factors,
        )

        # print and save results
        logging.info("PI result: %s", pi_result)
        save_json(run_name=run_name, sa_result=pi_result)
