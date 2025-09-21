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

logging.basicConfig(format="%(message)s", level=logging.INFO)

SECONDS_PER_HOUR = 60 * 60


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
        if not (self.path_results / self.series_name).exists():
            (self.path_results / self.series_name).mkdir(parents=True, exist_ok=True)

    def fmu_parameter_identification(  # noqa: PLR0913, PLR0915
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
        Performs parameter identification for a given FMU using scenario data.

        Args:
            model_parameters (dict): fixed parameters of the FMU (at t = 0, e.g. buffer start temperature).
            initial_guess (list[float]): Initial guess for the parameters for the identification algorithm.
            variances (dict): Parameters and their allowed variances during identification.
            diff_step (float): Relative step size for parameter perturbation per iteration (e.g., 0.1 = 10% variation).
            step_size (float): Simulation step size in seconds.
            episode_duration (float): Duration of a single simulation episode in seconds.
            scenario_to_fmu_inputs (dict): Mapping of scenario CSV columns to FMU input variables.
            fmu_output_to_scenario_target (dict): Mapping of FMU output variables to scenario
                    target columns for fitting.
            start_csv_index (int, optional): Starting index in the scenario CSV (default: 0).
            plot_results (bool, optional): If True, generate plots of the results (default: True).
            run_name (str, optional): Name of the current experiment/run (default: "experiment_1").
            overwrite_column (bool, optional): If True, overwrite the specified CSV column (default: False).
            column_to_overwrite (str, optional): Name of the CSV column to overwrite, if applicable.
            column_to_cumulate (str, optional): Name of the CSV column to cumulate
                (e.g., for energy consumption fitting)
            csv_scaling_factors (dict, optional): Scaling factors for CSV columns, if applicable.

        Returns:
            dict: Dictionary containing the identified parameters and their covariance.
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

        self.target_scenario_outputs = list(self.fmu_output_to_scenario_target.values())  # name of outputs in csv file
        self.target_fmu_outputs = list(self.fmu_output_to_scenario_target.keys())  # name of outputs in fmu file

        # x create list of time steps
        xdata1d = list(range(0, self.episode_duration, self.step_size))
        self.xdata = np.tile(xdata1d, len(self.target_fmu_outputs))  # dummy xdata, but with length of ydata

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
        self.fmu_temp_dir = extract(self.path_to_fmu)

        # Custom Inputs/Outputs/Varianzparameter werden aus der FMU ausgelesen
        fmu_inputs = [v for v in self.model_description.modelVariables if v.causality == "input"]

        all_fmu_parameters = [v for v in self.model_description.modelVariables if v.causality == "parameter"]
        # Create a dictionary for quick lookups by name
        parameters_dict = {param.name: param for param in all_fmu_parameters}
        # Find parameters that are specified in sensitive_parameters
        fmu_variance_parameters = [parameters_dict[name] for name in sensitive_parameters if name in parameters_dict]

        # Create list of all variance parameters and inputs for the FMU
        self.fmu_params_inputs = fmu_variance_parameters + fmu_inputs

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

        # define model function without xdata
        self.model_function = partial(
            self._get_system_response,
            fmu_outputs=self.target_fmu_outputs,
            fmu_params_inputs=self.fmu_params_inputs,
            fmu_temp_dir=self.fmu_temp_dir,
        )

        # Creating the list of tuples again with the updated dictionary
        bounds = [tuple(values[i] for values in variances.values()) for i in range(len(next(iter(variances.values()))))]

        if self.path_to_results_csv is None:
            self.path_to_results_csv = self.path_to_scenario_csv  # use scenario csv if no results csv is provided

        csv_results = pd.read_csv(self.path_to_results_csv, decimal=",", sep=";")
        csv_results = csv_results.drop(index=csv_results.index[0:start_csv_index])
        self.ydata = (
            csv_results[self.target_scenario_outputs]
            .iloc[0 : int(self.episode_duration / self.step_size)]
            .to_numpy()
            .T.flatten()  # shape ydata: [y1_t0, y1_t1, ..., y2_t0, y2_t1, ...]
        )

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
        output_dict = {
            "name": run_name,
            "fmu_parameters": {sensitive_parameters[i]: self.popt[i] for i in range(len(sensitive_parameters))},
            "identification_source": {
                "fmu": self.path_to_fmu,
                "scenario_csv": self.path_to_scenario_csv,
                "results_csv": self.path_to_results_csv,
                "step_size": self.step_size,
                "episode_duration": self.episode_duration,
                "pcov": {str(self.target_fmu_outputs[0]): str(self.pcov)},
            },
        }
        identified_values_dict = {sensitive_parameters[i]: self.popt[i] for i in range(len(sensitive_parameters))}
        pcov_dict = {str(self.target_fmu_outputs[0]): str(self.pcov)}

        # path to store results
        file_path_output_dict = self.path_results / self.series_name / f"results_{run_name}.json"
        file_path_identified_values = (
            self.path_results / self.series_name / f"fmu_params_identified_{run_name}_backup.json"
        )
        file_path_pcov = self.path_results / self.series_name / f"fpcov_{run_name}_backup.json"

        with Path.open(file_path_output_dict, "w") as json_file:
            json.dump(output_dict, json_file, indent=4)

        # to be deleted
        with Path.open(file_path_identified_values, "w") as json_file:
            json.dump(identified_values_dict, json_file, indent=4)

        with Path.open(file_path_pcov, "w") as json_file:
            json.dump(pcov_dict, json_file, indent=4)

        if plot_results:
            save_name = f"{run_name}.png"
            self._plot_results(save_name)

        return identified_values_dict

    def _get_system_response(  # noqa: PLR0912
        self, xdata, *args, fmu_outputs, fmu_params_inputs, fmu_temp_dir
    ) -> np.array:
        """
        Simulate the FMU over a single episode and collect selected outputs for parameter identification.

        This function runs an FMU simulation for the duration of `self.episode_duration`,
        setting both fixed model_parameters and time-varying inputs, and collects the specified outputs.

        Args:
            xdata (array-like): Independent variable values corresponding to the measurement data.
            *args: Parameter values for the current simulation instance (typically from the optimizer).
            fmu_outputs (list[str]): Names of the FMU output variables to collect.
            fmu_params_inputs (list): List of FMU variables that are either parameters or input signals.
            fmu_temp_dir (str or Path): Temporary directory for FMU instantiation and extraction.

        Returns:
            numpy.ndarray: Flattened FMU outputs with shape (n_timesteps * n_outputs).
            Outputs are stacked as [y1_all_times, y2_all_times, ...] for fitting with curve_fit.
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
        for var in fmu_outputs:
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
            fmu_episode_outputs.append(fmu_step_outputs)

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

        fmu_output_array = np.array(fmu_episode_outputs)

        # return list of chosen fmu output
        return fmu_output_array.T.flatten()

    def _plot_results(self, save_name: str):
        compare_parameters = {
            "base": self.initial_guess,
            "identified": self.popt,
        }
        xdata1d = list(range(0, self.episode_duration, self.step_size))
        number_of_plots = len(self.target_fmu_outputs)
        n_timesteps = len(xdata1d)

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
                fmu_outputs=self.target_fmu_outputs,
                fmu_params_inputs=self.fmu_params_inputs,
                fmu_temp_dir=self.fmu_temp_dir,
            )

        _, axes = plt.subplots(number_of_plots, 1, figsize=(10, 4 * number_of_plots))

        if number_of_plots == 1:
            axes = [axes]

        # Create ticks every 2 hours
        tick_positions, tick_labels = [], []
        max_time = max(xdata1d)
        tick_positions = list(range(0, int(max_time) + 1, 2 * SECONDS_PER_HOUR))
        tick_labels = [str(int(tp / SECONDS_PER_HOUR)) for tp in tick_positions]

        for i, output_name in enumerate(self.target_fmu_outputs):
            # Extract data for this specific output
            y_real = self.ydata[i * n_timesteps : (i + 1) * n_timesteps]
            y_base = plot_dict["base"][i * n_timesteps : (i + 1) * n_timesteps]
            y_identified = plot_dict["identified"][i * n_timesteps : (i + 1) * n_timesteps]

            # Plot on the corresponding subplot
            axes[i].plot(xdata1d, y_real, label="real", color="black")
            axes[i].plot(xdata1d, y_base, label="initial guess", color="blue", linestyle="-")
            axes[i].plot(xdata1d, y_identified, label="identified", color="green", linestyle="-.", linewidth=3.0)

            # Convert x-axis ticks to hours
            axes[i].set_xticks(tick_positions)
            axes[i].set_xticklabels(tick_labels)

            # Set labels and title for this subplot
            axes[i].set_xlabel("Time in hours")
            axes[i].set_ylabel("Values")
            axes[i].set_title(f"Parameter Identification of {output_name}")
            axes[i].legend()
            axes[i].grid(True, alpha=0.3)

            # Adjust layout to prevent overlap
        plt.tight_layout()

        # Save the plot
        plt.savefig(Path(self.path_results) / self.series_name / save_name, dpi=300, bbox_inches="tight")
        plt.close()
