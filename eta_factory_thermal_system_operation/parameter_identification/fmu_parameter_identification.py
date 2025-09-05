from __future__ import annotations

import json
import logging
from functools import partial
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from fmpy import extract, read_model_description
from fmpy.fmi1 import FMICallException
from fmpy.fmi2 import FMU2Slave
from scipy.optimize import curve_fit

current_file_path = Path(__file__)
logging.basicConfig(format="%(message)s", level=logging.INFO)


class FMUParameterIdentification:
    def __init__(
        self,
        path_results: Path,
        path_to_fmu: Path,
        path_to_scenario_csv: Path,
        path_to_results_csv: Path | None = None,
        series_name: str = "parameter_identification",
    ) -> None:
        self.path_results = path_results
        self.path_to_fmu = path_to_fmu
        self.path_to_scenario_csv = path_to_scenario_csv
        self.path_to_results_csv = path_to_results_csv
        self.series_name = series_name

        # Ensure the output directory exists
        if not self.path_results.exists():
            self.path_results.mkdir(parents=True)

    def fmu_parameter_identification(  # noqa: PLR0913
        self,
        model_parameters: dict,
        initial_guess: list[float],
        variances: dict,
        diff_step: float,
        step_size: float,
        episode_duration: float,
        scenario_to_fmu_inputs: dict,
        fmu_output_to_scenario_target: dict,
        start_csv_index: int = 0,
        plot_results: bool = True,
        run_name: str = "experiment_1",
        overwrite_column: bool = False,
        column_to_overwrite=None,
        column_to_cumulate=None,
        csv_scaling_factors=None,
    ):
        """
        Parameter Identification an einer FMU welche Custom Inputs pro Zeitschritt übergeben bekommt

        #TODO: Beschreibung aktualisieren
        Args:
            initial_guess: initial guess for the parameters
            diff_step: how much the parameters should vary per time step (0.1 = 10% variation per step)
            plot: True, if a plot should be generated
            path_to_fmu: path to fmu file
            path_to_scenario_csv: path to csv which contains the scenario data for fmu input
            model_parameters: initial parameters for the fmu
            variances: Parameter, die in der PI variiert werden sollen
            step_size: Größe der Zeitschritte in Sekunden
            episode_duration: Dauer der Episode in Sekunden (=Simulationszeit)
            scenario_to_fmu_inputs: Inputs, die zu jedem Zeitschritt in die FMU gegeben werden sollen
            fmu_output_to_csv_target: FMU-Outputs (entspricht der variierten Parameter)
            days_per_experiment: Tage innerhalb eines Experiments
            path_to_results_csv: optional, seperate csv for results to fit data
            start_csv_index: Startindex, ab welchem die CSV ausgelesen soll

            # Make the following more precise!

            overwrite_column: wenn True, wird die Spalte column_to_overwrite ueberschrieben (Standard:False)
            column_to_overwrite: Spalte in der input-csv, die überschrieben werden soll
                                (Usecase: Kumulierung eines Wertes soll erst ab start_csv_index starten)
            column_to_cumulate: Spalte, welche kumuliert werden soll (z.B. Energieverbrauch)
        Returns:
            keine Richtige Rückgabe, Ergebnisse werden geprintet
        """
        self.initial_guess = initial_guess
        self.diff_step = diff_step
        self.step_size = step_size
        self.episode_duration = episode_duration
        self.scenario_to_fmu_inputs = scenario_to_fmu_inputs
        self.fmu_output_to_scenario_target = fmu_output_to_scenario_target
        self.start_csv_index = start_csv_index

        self.overwrite_column = overwrite_column
        self.column_to_overwrite = column_to_overwrite
        self.column_to_cumulate = column_to_cumulate
        self.csv_scaling_factors = csv_scaling_factors

        # read sensitive parameters from variance info
        sensitive_parameters = list(variances.keys())

        self.target_csv_output = next(iter(self.fmu_output_to_scenario_target.values()))
        fmu_output = list(self.fmu_output_to_scenario_target.keys())
        self.fmu_output = fmu_output

        # x create list of time steps
        self.xdata = list(range(0, self.episode_duration, self.step_size))

        # read fmu and csv
        self.model_description = read_model_description(self.path_to_fmu)
        self.csv_inputs = pd.read_csv(self.path_to_scenario_csv, decimal=",", sep=";")

        if csv_scaling_factors is not None:
            for column_name, factor in csv_scaling_factors.items():
                if column_name in self.csv_inputs.columns:
                    logging.info("[INFO] Scaling column '%s' by factor %s", column_name, factor)
                    self.csv_inputs[column_name] *= factor

        self.csv_inputs = self.csv_inputs.drop(index=self.csv_inputs.index[0:start_csv_index])
        if overwrite_column:
            if column_to_overwrite is not None:
                self.csv_inputs.loc[start_csv_index, column_to_cumulate] = 0
                self.csv_inputs[column_to_overwrite] = self.csv_inputs[column_to_cumulate].cumsum()
            else:
                raise ValueError("overwrite_column is True, but column_to_overwrite is not specified!")

        # get temporary directory of unzipped fmu
        fmu_temp_dir = extract(self.path_to_fmu)
        self.fmu_temp_dir = fmu_temp_dir

        # Custom Inputs/Outputs/Varianzparameter werden aus der FMU ausgelesen
        fmu_inputs = [v for v in self.model_description.modelVariables if v.causality == "input"]

        all_fmu_parameters = [v for v in self.model_description.modelVariables if v.causality == "parameter"]
        # Create a dictionary for quick lookups by name
        parameters_dict = {param.name: param for param in all_fmu_parameters}
        # Find parameters that are specified in sensitive_parameters
        fmu_variance_parameters = [parameters_dict[name] for name in sensitive_parameters if name in parameters_dict]

        # Create list of all variance parameters and inputs for the FMU
        fmu_params_inputs = fmu_variance_parameters + fmu_inputs
        self.fmu_params_inputs = fmu_params_inputs

        # Extract the column names for usecols in pd.read_csv()
        column_names = [details["name"] for details in model_parameters.values()]

        # Reading the initialization values from the CSV
        init_values = pd.read_csv(self.path_to_scenario_csv, decimal=",", sep=";", usecols=column_names).iloc[
            start_csv_index
        ]

        # Creating a reversed dictionary for mapping CSV column names back to the original keys in csv_inits
        reversed_csv_inits = {details["name"]: key for key, details in model_parameters.items()}

        # Applying the specified 'add' and 'multiply' operations to the initialization values
        self.model_parameters_init_values = {
            reversed_csv_inits[col]: (init_values[col] + model_parameters[reversed_csv_inits[col]]["add"])
            * model_parameters[reversed_csv_inits[col]]["multiply"]
            for col in init_values.index
        }

        self.model_function = partial(
            self._get_system_response,
            fmu_output=fmu_output,
            fmu_params_inputs=fmu_params_inputs,
            fmu_temp_dir=fmu_temp_dir,
        )

        # Creating the list of tuples again with the updated dictionary
        bounds = [tuple(values[i] for values in variances.values()) for i in range(len(next(iter(variances.values()))))]

        if self.path_to_results_csv is not None:
            csv_results = pd.read_csv(self.path_to_results_csv, decimal=",", sep=";")
            csv_results = csv_results.drop(index=csv_results.index[0:start_csv_index])
            self.ydata = csv_results[self.target_csv_output].iloc[0 : int(self.episode_duration / self.step_size)]
        else:
            self.ydata = self.csv_inputs[self.target_csv_output].iloc[0 : int(self.episode_duration / self.step_size)]

        logging.info("Performing parameter identification, please wait...")
        # perform curve_fit as many times as needed
        self.popt, self.pcov = curve_fit(
            f=self.model_function,
            xdata=self.xdata,
            ydata=self.ydata,
            p0=self.initial_guess,
            bounds=bounds,
            diff_step=diff_step,
        )

        # create output dict
        self.output_dict = {
            # "target_values" : {fmu_output},  # noqa: ERA001
            "identified_values": {sensitive_parameters[i]: self.popt[i] for i in range(len(sensitive_parameters))},
            "approximate_covariance": {str(fmu_output[0]): str(self.pcov)},
        }

        # function to store results
        file_path_json = self.path_results / self.series_name / f"{run_name}.json"
        if not file_path_json.parent.exists():
            file_path_json.parent.mkdir(parents=True, exist_ok=True)
        with Path.open(file_path_json, "w") as json_file:
            json.dump(self.output_dict, json_file, indent=4)

        if plot_results:
            save_name = f"{run_name}.png"
            self._plot_results(save_name)

        return self.output_dict

    def _get_system_response(  # noqa: PLR0912
        self, xdata, *args, fmu_output, fmu_params_inputs, fmu_temp_dir
    ):
        """
        FMU Simulation mit Custom Inputs und Multiprocessing

        #TODO: Beschreibung anpassen
        Args:
            args: Übergebene Zufallswerte für die Varianzparameter für die aktuelle Instanz
            outputs:Outputs der FMU
            fmu_params_inputs: Liste für die Values die übergeben werden
            inputOrder: Reihenfolge in der die csv_inputs in die FMU gegeben sollen
            (gleicher Name wie die Cols in der CSV)

        Returns:
            iterationvalue: Liste mit den Varianzen der Outputs
        """

        # transform parameter touple from curve_fit into list
        args = list(args)
        logging.info("Trying parameters: %s", args)

        # setup fmu
        fmu = FMU2Slave(
            guid=self.model_description.guid,
            unzipDirectory=fmu_temp_dir,
            modelIdentifier=self.model_description.coSimulation.modelIdentifier,
            instanceName="fmu_instance",
        )

        fmu.instantiate()
        current_time = 0.0
        fmu.setupExperiment(startTime=current_time)

        # Initialize
        # Set the initialization values here
        for value_name, value_ in self.model_parameters_init_values.items():
            tempvalue = [v for v in self.model_description.modelVariables if v.name == value_name]
            if tempvalue:  # Check if the variable was found
                logging.debug("Setting %s to %s.", value_name, value_)
                fmu.setReal([tempvalue[0].valueReference], [value_])
            else:
                logging.warning("Initialization variable %s not found in FMU.", value_name)

        fmu.enterInitializationMode()
        fmu.exitInitializationMode()

        logging.debug("Initial values for simulation: %s", self.model_parameters_init_values)

        fmu_episode_outputs = []  # prepare list to collect step outputs from the episode
        current_csv_index = self.start_csv_index  # set current index to start index

        # get the indices of the selected outputs for the sensitivity analysis
        _model_vars: dict[str, dict[str, str]] = {}
        _type_map = {"Real": "real", "Boolean": "bool", "Integer": "int", "Enumeration": "enum"}

        for var in self.model_description.modelVariables:
            _model_vars[var.name] = {"ref": var.valueReference, "type": _type_map[var.type]}

        refs = []
        vars_ = []
        for var in fmu_output:
            try:
                refs.append(_model_vars[var]["ref"])
                vars_.append(var)
            except KeyError as e:
                raise KeyError(
                    f"Specified an output value for a variable which is not available in the FMU: {var}"
                ) from e

        # create flipped dictiary for csv -> fmu linkage
        csv_colums_for_fmu_input = {value: key for key, value in self.scenario_to_fmu_inputs.items()}

        # simulate one episode
        while current_time < self.episode_duration:
            # setting fmu variance parameters (stay constant) and inputs (change)
            for counter_of_params, fmu_param_info in enumerate(fmu_params_inputs):
                if fmu_param_info.causality == "parameter":
                    # set values in fmu
                    fmu.setReal([fmu_param_info.valueReference], [args[counter_of_params]])
                elif fmu_param_info.causality == "input":
                    current_value = self.csv_inputs.loc[
                        current_csv_index,
                        csv_colums_for_fmu_input[fmu_param_info.name],
                    ]
                    # set values in fmu
                    if fmu_param_info.type == "Real":
                        fmu.setReal([fmu_param_info.valueReference], [current_value])
                    elif fmu_param_info.type == "Boolean":
                        fmu.setBoolean([fmu_param_info.valueReference], [int(current_value)])

            # Collecting and storing output values
            fmu_step_outputs = fmu.getReal(refs)
            fmu_episode_outputs.append(fmu_step_outputs[0])

            # perform step and collect step outputs of the chosen
            try:
                fmu.doStep(currentCommunicationPoint=current_time, communicationStepSize=self.step_size)
            except FMICallException:
                return [1e10] * len(xdata)  # penalize invalid parameter guess
            current_time += self.step_size
            current_csv_index += 1

        # terminate fmu after episode simulation
        fmu.terminate()
        fmu.freeInstance()

        # return list of chosen fmu output
        return np.array(fmu_episode_outputs)

    def _plot_results(self, save_name: str):
        # TODO: Plotter anpassen  # noqa: TD002, TD003
        compare_parameters = {
            "base": self.initial_guess,
            "identified": self.popt,
        }
        # fill plot dict
        plot_dict = {}
        for i in range(len(compare_parameters)):
            # add args depending on popt length
            args = ()
            for pos in range(len(self.popt)):
                args = (*args, list(compare_parameters.values())[i][pos])
            # fill plot dict
            plot_dict[list(compare_parameters.keys())[i]] = self.model_function(
                self.xdata,
                *args,
                # csv_inputs=self.csv_inputs,
                fmu_output=self.fmu_output,
                fmu_params_inputs=self.fmu_params_inputs,
                # model_description=self.model_description,
                fmu_temp_dir=self.fmu_temp_dir,
                # csv_init_values=self.model_parameters_init_values,
                # csv_to_fmu_inputs=self.scenario_to_fmu_inputs,
            )

        plt.figure(figsize=(10, 5))  # Optional: Sets the figure size

        # Plotting both lists
        plt.plot(self.xdata, self.ydata, label="real", color="black")
        plt.plot(self.xdata, plot_dict["base"], label="initial guess", color="blue", linestyle="-")
        plt.plot(self.xdata, plot_dict["identified"], label="identified", color="green", linestyle="-.", linewidth=3.0)

        # Adding labels and title
        plt.xlabel("Index")
        plt.ylabel("Values")
        plt.title("Parameteridentification of " + str(self.fmu_output[0]))
        plt.legend()  # This adds a legend using the labels provided in the plot calls

        # Save the plot
        plt.savefig(Path(self.path_results) / save_name)
