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

from eta_factory_thermal_system_operation.utils.evaluation_utils import metrics

logging.basicConfig(format="%(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 60 * 60


class FMUParameterIdentification:
    def __init__(
        self,
        path_results: Path,
        path_to_fmu: Path,
        scenario_csv: Path | str | pd.DataFrame,
        path_to_results_csv: Path | str | pd.DataFrame | None = None,
        series_name: str = "parameter_identification",
    ) -> None:
        self.path_results = path_results
        self.path_to_fmu = path_to_fmu
        self.path_to_scenario_csv = scenario_csv
        self.path_to_results_csv = path_to_results_csv
        self.series_name = series_name

        # Ensure the output directory exists
        if not (self.path_results / self.series_name).exists():
            (self.path_results / self.series_name).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _load_csv_source(csv_source: Path | str | pd.DataFrame, usecols: list[str] | None = None) -> pd.DataFrame:
        if isinstance(csv_source, pd.DataFrame):
            dataframe = csv_source.reset_index(drop=True).copy()
            if usecols is None:
                return dataframe

            missing_columns = [column for column in usecols if column not in dataframe.columns]
            if missing_columns:
                raise ValueError(f"Missing required columns in provided DataFrame: {missing_columns}")

            return dataframe.loc[:, usecols].copy()

        return pd.read_csv(csv_source, decimal=",", sep=";", usecols=usecols)

    @staticmethod
    def _describe_csv_source(csv_source: Path | str | pd.DataFrame | None) -> str | None:
        if csv_source is None:
            return None
        if isinstance(csv_source, pd.DataFrame):
            return "in-memory DataFrame"
        return str(csv_source)

    @staticmethod
    def _calculate_rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
        return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))

    @staticmethod
    def _unique_fmu_outputs_for_groups(groups: dict) -> list[str]:
        return list(
            dict.fromkeys(
                fmu_output for group_config in groups.values() for fmu_output, _, _ in group_config["columns"]
            )
        )

    @staticmethod
    def _prediction_to_dataframe(
        prediction: np.ndarray,
        output_names: list[str],
        output_scaling: dict[str, float] | None = None,
    ) -> pd.DataFrame:
        output_scaling = output_scaling or {}
        prediction_dataframe = pd.DataFrame()

        n_timesteps = int(len(prediction) / len(output_names))
        for index, output_name in enumerate(output_names):
            output_slice = slice(index * n_timesteps, (index + 1) * n_timesteps)
            prediction_dataframe[output_name] = np.asarray(prediction[output_slice], dtype=float) * output_scaling.get(
                output_name, 1.0
            )

        return prediction_dataframe

    @staticmethod
    def _sum_columns(
        dataframe: pd.DataFrame,
        column_scaling: list[tuple[str, float]],
    ) -> np.ndarray:
        values = np.zeros(len(dataframe))
        for column_name, scaling in column_scaling:
            values += dataframe[column_name].to_numpy(dtype=float) * scaling

        return values

    @staticmethod
    def _flatten_dataframe_outputs(dataframe: pd.DataFrame, output_names: list[str]) -> np.ndarray:
        return dataframe[output_names].to_numpy(dtype=float).T.flatten()

    @staticmethod
    def _normalize_scenario_to_fmu_inputs(scenario_to_fmu_inputs: dict) -> dict[str, list[str]]:
        normalized_mapping: dict[str, list[str]] = {}
        for scenario_name, fmu_targets in scenario_to_fmu_inputs.items():
            if isinstance(fmu_targets, str):
                normalized_mapping[scenario_name] = [fmu_targets]
            else:
                normalized_mapping[scenario_name] = list(dict.fromkeys(fmu_targets))

        return normalized_mapping

    def _get_available_sim2real_cvrmse_groups(self) -> dict:
        sim2real_cvrmse_groups = getattr(self, "sim2real_cvrmse_groups", None)
        if not hasattr(self, "csv_results") or not sim2real_cvrmse_groups:
            return {}

        available_groups = {}
        for metric_name, group_config in sim2real_cvrmse_groups.items():
            missing_fmu_outputs = [
                fmu_output for fmu_output, _, _ in group_config["columns"] if fmu_output not in self._model_vars
            ]
            if missing_fmu_outputs:
                logger.debug("Skipping %s, missing FMU outputs: %s", metric_name, missing_fmu_outputs)
                continue

            real_column = group_config.get("real_column")
            scenario_columns = [scenario_column for _, scenario_column, _ in group_config["columns"]]
            if real_column in self.csv_results.columns:
                available_groups[metric_name] = group_config
                continue

            missing_scenario_columns = [
                scenario_column for scenario_column in scenario_columns if scenario_column not in self.csv_results
            ]
            if missing_scenario_columns:
                logger.debug("Skipping %s, missing scenario columns: %s", metric_name, missing_scenario_columns)
                continue

            available_groups[metric_name] = group_config

        return available_groups

    def _get_output_scaling_for_groups(self, groups: dict) -> dict[str, float]:
        return {
            fmu_output: scaling
            for group_config in groups.values()
            for fmu_output, _, scaling in group_config["columns"]
        }

    def _get_outputs_with_sim2real_metrics(self, groups: dict) -> list[str]:
        return list(dict.fromkeys([*self.target_fmu_outputs, *self._unique_fmu_outputs_for_groups(groups)]))

    def _build_xdata_for_outputs(self, output_names: list[str]) -> np.ndarray:
        xdata1d = list(range(0, self.episode_duration, self.step_size))
        return np.tile(xdata1d, len(output_names))

    def _simulate_outputs(
        self,
        parameter_values: list[float] | np.ndarray,
        output_names: list[str],
    ) -> np.ndarray:
        prediction = self.model_function(
            self._build_xdata_for_outputs(output_names),
            *parameter_values,
            fmu_outputs=output_names,
            fmu_parameter_variables=self.fmu_parameter_variables,
            fmu_input_variables=self.fmu_input_variables,
            fmu_temp_dir=self.fmu_temp_dir,
        )

        return np.asarray(prediction, dtype=float)

    def _calculate_sim2real_cvrmse_for_dataframe(
        self,
        simulation_dataframe: pd.DataFrame,
        groups: dict,
    ) -> dict[str, float]:
        sim2real_metrics = {}

        for metric_name, group_config in groups.items():
            simulation_values, real_values = self._get_simulation_and_real_values(
                simulation_dataframe,
                group_config,
            )

            sim2real_metrics[metric_name] = float(metrics.sim2real_cvrmse(simulation_values, real_values))

        return sim2real_metrics

    def _calculate_energy_relative_errors_for_dataframe(
        self,
        simulation_dataframe: pd.DataFrame,
        groups: dict,
    ) -> dict[str, float]:
        energy_metrics = {}

        for group_config in groups.values():
            metric_name = group_config.get("energy_relative_error")
            if metric_name is None:
                continue

            simulation_values, real_values = self._get_simulation_and_real_values(
                simulation_dataframe,
                group_config,
            )
            simulation_energy = metrics.calculate_total_energy_consumption(simulation_values, self.step_size)
            real_energy = metrics.calculate_total_energy_consumption(real_values, self.step_size)
            energy_metrics[metric_name] = float(
                metrics.sim2real_percentage_relative_error(simulation_energy, real_energy)
            )

        return energy_metrics

    def _get_simulation_and_real_values(
        self,
        simulation_dataframe: pd.DataFrame,
        group_config: dict,
    ) -> tuple[np.ndarray, np.ndarray]:
        real_dataframe = self.csv_results.iloc[0 : self.n_timesteps]

        if group_config["kind"] == "columns":
            simulation_values = simulation_dataframe[
                [fmu_output for fmu_output, _, _ in group_config["columns"]]
            ].to_numpy(dtype=float)
            real_values = real_dataframe[
                [scenario_column for _, scenario_column, _ in group_config["columns"]]
            ].to_numpy(dtype=float)
        elif group_config["kind"] == "sum":
            simulation_values = self._sum_columns(
                simulation_dataframe,
                [(fmu_output, 1.0) for fmu_output, _, _ in group_config["columns"]],
            )

            real_column = group_config.get("real_column")
            if real_column in real_dataframe.columns:
                real_values = real_dataframe[real_column].to_numpy(dtype=float)
            else:
                real_values = self._sum_columns(
                    real_dataframe,
                    [(scenario_column, 1.0) for _, scenario_column, _ in group_config["columns"]],
                )
        else:
            raise ValueError(f"Unsupported sim2real group kind: {group_config['kind']}")

        return simulation_values, real_values

    def _calculate_sim2real_fit_metrics_for_dataframes(
        self,
        simulation_dataframe_before: pd.DataFrame,
        simulation_dataframe_after: pd.DataFrame,
        groups: dict,
    ) -> dict:
        metrics_before = {
            **self._calculate_sim2real_cvrmse_for_dataframe(simulation_dataframe_before, groups),
            **self._calculate_energy_relative_errors_for_dataframe(simulation_dataframe_before, groups),
        }
        metrics_after = {
            **self._calculate_sim2real_cvrmse_for_dataframe(simulation_dataframe_after, groups),
            **self._calculate_energy_relative_errors_for_dataframe(simulation_dataframe_after, groups),
        }

        return {
            metric_name: {
                "before": metrics_before[metric_name],
                "after": metrics_after[metric_name],
                "unit": "%",
            }
            for metric_name in metrics_before
        }

    def _calculate_simulation_sim2real_metrics_for_dataframe(
        self,
        simulation_dataframe: pd.DataFrame,
        groups: dict,
    ) -> dict:
        simulation_metrics = {
            **self._calculate_sim2real_cvrmse_for_dataframe(simulation_dataframe, groups),
            **self._calculate_energy_relative_errors_for_dataframe(simulation_dataframe, groups),
        }

        return {
            metric_name: {
                "value": metric_value,
                "unit": "%",
            }
            for metric_name, metric_value in simulation_metrics.items()
        }

    def _set_fmu_values(self, fmu: FMU2Slave, values: dict[str, float | int | bool]) -> None:
        refs: dict[str, list[int]] = {"real": [], "int": [], "bool": []}
        vals: dict[str, list[float | int | bool]] = {"real": [], "int": [], "bool": []}

        for variable_name, value in values.items():
            model_var = self._model_vars[variable_name]
            variable_type = model_var["type"]
            if variable_type == "real":
                refs["real"].append(model_var["ref"])
                vals["real"].append(float(value))
            elif variable_type in {"int", "enum"}:
                refs["int"].append(model_var["ref"])
                vals["int"].append(int(value))
            elif variable_type == "bool":
                refs["bool"].append(model_var["ref"])
                vals["bool"].append(bool(value))

        if refs["real"]:
            fmu.setReal(refs["real"], vals["real"])
        if refs["int"]:
            fmu.setInteger(refs["int"], vals["int"])
        if refs["bool"]:
            fmu.setBoolean(refs["bool"], vals["bool"])

    def _calculate_fit_metrics(self, prediction_before: np.ndarray, prediction_after: np.ndarray) -> dict:
        metrics_per_output = {}
        for index, output_name in enumerate(self.target_fmu_outputs):
            output_slice = slice(index * self.n_timesteps, (index + 1) * self.n_timesteps)
            y_true = self.ydata[output_slice]
            y_before = prediction_before[output_slice]
            y_after = prediction_after[output_slice]

            metrics_per_output[output_name] = {
                "scenario_target": self.target_scenario_outputs[index],
                "rmse_before": self._calculate_rmse(y_true, y_before),
                "rmse_after": self._calculate_rmse(y_true, y_after),
            }

        return {
            "metric": "RMSE",
            "overall": {
                "rmse_before": self._calculate_rmse(self.ydata, prediction_before),
                "rmse_after": self._calculate_rmse(self.ydata, prediction_after),
            },
            "per_output": metrics_per_output,
        }

    def _calculate_simulation_metrics(self, prediction: np.ndarray) -> dict:
        metrics_per_output = {}
        for index, output_name in enumerate(self.target_fmu_outputs):
            output_slice = slice(index * self.n_timesteps, (index + 1) * self.n_timesteps)
            y_true = self.ydata[output_slice]
            y_pred = prediction[output_slice]

            metrics_per_output[output_name] = {
                "scenario_target": self.target_scenario_outputs[index],
                "rmse": self._calculate_rmse(y_true, y_pred),
            }

        return {
            "metric": "RMSE",
            "overall": {
                "rmse": self._calculate_rmse(self.ydata, prediction),
            },
            "per_output": metrics_per_output,
        }

    def _prepare_episode_simulation(  # noqa: PLR0913
        self,
        model_parameters: dict,
        sensitive_parameters: list[str],
        step_size: float,
        episode_duration: float,
        scenario_to_fmu_inputs: dict,
        fmu_output_to_scenario_target: dict,
        start_csv_index: int = 0,
        overwrite_column: bool = False,
        column_to_overwrite=None,
        column_to_cumulate=None,
        csv_scaling_factors=None,
        sim2real_cvrmse_groups: dict | None = None,
    ) -> Path | str | pd.DataFrame:
        self.step_size = step_size
        self.episode_duration = episode_duration
        self.scenario_to_fmu_inputs = self._normalize_scenario_to_fmu_inputs(scenario_to_fmu_inputs)
        self.fmu_output_to_scenario_target = fmu_output_to_scenario_target
        self.start_csv_index = start_csv_index

        self.overwrite_column = overwrite_column
        self.column_to_overwrite = column_to_overwrite
        self.column_to_cumulate = column_to_cumulate
        self.csv_scaling_factors = csv_scaling_factors
        self.sim2real_cvrmse_groups = sim2real_cvrmse_groups or {}

        self.target_scenario_outputs = list(self.fmu_output_to_scenario_target.values())
        self.target_fmu_outputs = list(self.fmu_output_to_scenario_target.keys())

        xdata1d = list(range(0, self.episode_duration, self.step_size))
        self.n_timesteps = len(xdata1d)
        self.xdata = np.tile(xdata1d, len(self.target_fmu_outputs))

        self.model_description = read_model_description(self.path_to_fmu)
        self._type_map = {"Real": "real", "Boolean": "bool", "Integer": "int", "Enumeration": "enum"}
        self._model_vars = {
            var.name: {"ref": var.valueReference, "type": self._type_map[var.type]}
            for var in self.model_description.modelVariables
        }
        self.csv_inputs = self._load_csv_source(self.path_to_scenario_csv)

        if csv_scaling_factors is not None:
            for column_name, factor in csv_scaling_factors.items():
                if column_name in self.csv_inputs.columns:
                    logger.info("[INFO] Scaling column '%s' by factor %s", column_name, factor)
                    self.csv_inputs[column_name] *= factor

        self.csv_inputs = self.csv_inputs.drop(index=self.csv_inputs.index[0:start_csv_index]).copy()
        if overwrite_column:
            if column_to_overwrite is not None:
                self.csv_inputs.loc[start_csv_index, column_to_cumulate] = 0
                self.csv_inputs[column_to_overwrite] = self.csv_inputs[column_to_cumulate].cumsum()
            else:
                raise ValueError("overwrite_column is True, but column_to_overwrite is not specified!")

        self.fmu_temp_dir = extract(self.path_to_fmu)

        model_variables_dict = {
            model_variable.name: model_variable for model_variable in self.model_description.modelVariables
        }
        missing_fmu_parameters = [name for name in sensitive_parameters if name not in model_variables_dict]
        if missing_fmu_parameters:
            raise KeyError(
                "The following FMU parameter variables were not found in the model description: "
                f"{missing_fmu_parameters}"
            )

        requested_fmu_inputs = list(
            dict.fromkeys(
                fmu_input_name
                for mapped_fmu_inputs in self.scenario_to_fmu_inputs.values()
                for fmu_input_name in mapped_fmu_inputs
            )
        )
        missing_fmu_inputs = [name for name in requested_fmu_inputs if name not in model_variables_dict]
        if missing_fmu_inputs:
            raise KeyError(
                "The following FMU input variables from scenario_to_fmu_inputs were not found in the model "
                f"description: {missing_fmu_inputs}"
            )

        self.fmu_parameter_variables = [model_variables_dict[name] for name in sensitive_parameters]
        self.fmu_input_variables = [model_variables_dict[name] for name in requested_fmu_inputs]
        self.fmu_params_inputs = self.fmu_parameter_variables + self.fmu_input_variables

        column_names = [details["name"] for details in model_parameters.values()]
        init_values = self._load_csv_source(self.path_to_scenario_csv, usecols=column_names).iloc[start_csv_index]
        reversed_csv_inits = {details["name"]: key for key, details in model_parameters.items()}
        self.model_parameters_init_values = {
            reversed_csv_inits[col]: (init_values[col] + model_parameters[reversed_csv_inits[col]]["add"])
            * model_parameters[reversed_csv_inits[col]]["multiply"]
            for col in init_values.index
        }

        self.model_function = partial(
            self._get_system_response,
            fmu_outputs=self.target_fmu_outputs,
            fmu_parameter_variables=self.fmu_parameter_variables,
            fmu_input_variables=self.fmu_input_variables,
            fmu_temp_dir=self.fmu_temp_dir,
        )

        results_csv_source = self.path_to_scenario_csv if self.path_to_results_csv is None else self.path_to_results_csv
        csv_results = self._load_csv_source(results_csv_source)
        csv_results = csv_results.drop(index=csv_results.index[0:start_csv_index]).copy()
        self.csv_results = csv_results
        self.ydata = (
            csv_results[self.target_scenario_outputs]
            .iloc[0 : int(self.episode_duration / self.step_size)]
            .to_numpy()
            .T.flatten()
        )

        return results_csv_source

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
        sim2real_cvrmse_groups: dict | None = None,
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
            sim2real_cvrmse_groups (dict, optional): Additional CVRMSE output groups for post-fit evaluation.

        Returns:
            dict: Dictionary containing the identified parameters and their covariance.
        """
        self.initial_guess = initial_guess
        self.diff_step = diff_step

        # read sensitive parameters from variance info
        sensitive_parameters = list(variances.keys())
        results_csv_source = self._prepare_episode_simulation(
            model_parameters=model_parameters,
            sensitive_parameters=sensitive_parameters,
            step_size=step_size,
            episode_duration=episode_duration,
            scenario_to_fmu_inputs=scenario_to_fmu_inputs,
            fmu_output_to_scenario_target=fmu_output_to_scenario_target,
            start_csv_index=start_csv_index,
            overwrite_column=overwrite_column,
            column_to_overwrite=column_to_overwrite,
            column_to_cumulate=column_to_cumulate,
            csv_scaling_factors=csv_scaling_factors,
            sim2real_cvrmse_groups=sim2real_cvrmse_groups,
        )

        # Creating the list of tuples again with the updated dictionary
        bounds = [tuple(values[i] for values in variances.values()) for i in range(len(next(iter(variances.values()))))]

        logger.info("Performing parameter identification, please wait...")
        # perform curve_fit as many times as needed
        self.popt, self.pcov = curve_fit(
            f=self.model_function,
            xdata=self.xdata,
            ydata=self.ydata,
            p0=self.initial_guess,
            bounds=bounds,
            diff_step=diff_step,
        )

        sim2real_cvrmse_groups = self._get_available_sim2real_cvrmse_groups()
        post_fit_outputs = self._get_outputs_with_sim2real_metrics(sim2real_cvrmse_groups)
        prediction_before_all = self._simulate_outputs(self.initial_guess, post_fit_outputs)
        prediction_after_all = self._simulate_outputs(self.popt, post_fit_outputs)
        prediction_before_dataframe = self._prediction_to_dataframe(prediction_before_all, post_fit_outputs)
        prediction_after_dataframe = self._prediction_to_dataframe(prediction_after_all, post_fit_outputs)
        self.prediction_before = self._flatten_dataframe_outputs(
            prediction_before_dataframe,
            self.target_fmu_outputs,
        )
        self.prediction_after = self._flatten_dataframe_outputs(
            prediction_after_dataframe,
            self.target_fmu_outputs,
        )
        self.fit_metrics = self._calculate_fit_metrics(self.prediction_before, self.prediction_after)
        if sim2real_cvrmse_groups:
            output_scaling = self._get_output_scaling_for_groups(sim2real_cvrmse_groups)
            self.fit_metrics["sim2real_gap"] = self._calculate_sim2real_fit_metrics_for_dataframes(
                self._prediction_to_dataframe(prediction_before_all, post_fit_outputs, output_scaling),
                self._prediction_to_dataframe(prediction_after_all, post_fit_outputs, output_scaling),
                sim2real_cvrmse_groups,
            )

        # create output dict
        output_dict = {
            "name": run_name,
            "fmu_parameters": {sensitive_parameters[i]: self.popt[i] for i in range(len(sensitive_parameters))},
            "fit_metrics": self.fit_metrics,
            "identification_source": {
                "fmu": str(self.path_to_fmu),
                "scenario_csv": self._describe_csv_source(self.path_to_scenario_csv),
                "results_csv": self._describe_csv_source(results_csv_source),
                "step_size": self.step_size,
                "episode_duration": self.episode_duration,
            },
        }

        # path to store results
        file_path_output_dict = self.path_results / self.series_name / f"results_{run_name}.json"

        with Path.open(file_path_output_dict, "w") as json_file:
            json.dump(output_dict, json_file, indent=4)

        if plot_results:
            save_name = f"{run_name}.png"
            self._plot_results(save_name)

        return output_dict

    def simulate_single_episode(  # noqa: PLR0913
        self,
        model_parameters: dict,
        simulation_parameters: dict[str, float],
        step_size: float,
        episode_duration: float,
        scenario_to_fmu_inputs: dict,
        fmu_output_to_scenario_target: dict,
        start_csv_index: int = 0,
        plot_results: bool = True,
        run_name: str = "simulation_1",
        overwrite_column: bool = False,
        column_to_overwrite=None,
        column_to_cumulate=None,
        csv_scaling_factors=None,
        sim2real_cvrmse_groups: dict | None = None,
    ) -> dict:
        """
        Simulate exactly one FMU episode with a fixed parameter set and optionally plot the results.

        Args:
            model_parameters (dict): Fixed parameters of the FMU at t = 0.
            simulation_parameters (dict[str, float]): FMU parameter values used for the single episode simulation.
            step_size (float): Simulation step size in seconds.
            episode_duration (float): Duration of a single simulation episode in seconds.
            scenario_to_fmu_inputs (dict): Mapping of scenario CSV columns to FMU input variables.
            fmu_output_to_scenario_target (dict): Mapping of FMU output variables to scenario target columns.
            start_csv_index (int, optional): Starting index in the scenario CSV (default: 0).
            plot_results (bool, optional): If True, generate a comparison plot (default: True).
            run_name (str, optional): Name of the current simulation run (default: "simulation_1").
            overwrite_column (bool, optional): If True, overwrite the specified CSV column (default: False).
            column_to_overwrite (str, optional): Name of the CSV column to overwrite, if applicable.
            column_to_cumulate (str, optional): Name of the CSV column to cumulate.
            csv_scaling_factors (dict, optional): Scaling factors for CSV columns, if applicable.
            sim2real_cvrmse_groups (dict, optional): Additional CVRMSE output groups for post-simulation evaluation.

        Returns:
            dict: Dictionary containing the simulated parameters and RMSE metrics.
        """
        sensitive_parameters = list(simulation_parameters.keys())
        results_csv_source = self._prepare_episode_simulation(
            model_parameters=model_parameters,
            sensitive_parameters=sensitive_parameters,
            step_size=step_size,
            episode_duration=episode_duration,
            scenario_to_fmu_inputs=scenario_to_fmu_inputs,
            fmu_output_to_scenario_target=fmu_output_to_scenario_target,
            start_csv_index=start_csv_index,
            overwrite_column=overwrite_column,
            column_to_overwrite=column_to_overwrite,
            column_to_cumulate=column_to_cumulate,
            csv_scaling_factors=csv_scaling_factors,
            sim2real_cvrmse_groups=sim2real_cvrmse_groups,
        )

        logger.info("Performing single episode simulation, please wait...")
        sim2real_cvrmse_groups = self._get_available_sim2real_cvrmse_groups()
        simulation_outputs = self._get_outputs_with_sim2real_metrics(sim2real_cvrmse_groups)
        simulation_prediction_all = self._simulate_outputs(
            list(simulation_parameters.values()),
            simulation_outputs,
        )
        simulation_prediction_dataframe = self._prediction_to_dataframe(
            simulation_prediction_all,
            simulation_outputs,
        )
        self.simulation_prediction = self._flatten_dataframe_outputs(
            simulation_prediction_dataframe,
            self.target_fmu_outputs,
        )
        self.simulation_metrics = self._calculate_simulation_metrics(self.simulation_prediction)
        if sim2real_cvrmse_groups:
            output_scaling = self._get_output_scaling_for_groups(sim2real_cvrmse_groups)
            self.simulation_metrics["sim2real_gap"] = self._calculate_simulation_sim2real_metrics_for_dataframe(
                self._prediction_to_dataframe(simulation_prediction_all, simulation_outputs, output_scaling),
                sim2real_cvrmse_groups,
            )

        output_dict = {
            "name": run_name,
            "fmu_parameters": simulation_parameters,
            "simulation_metrics": self.simulation_metrics,
            "identification_source": {
                "fmu": str(self.path_to_fmu),
                "scenario_csv": self._describe_csv_source(self.path_to_scenario_csv),
                "results_csv": self._describe_csv_source(results_csv_source),
                "step_size": self.step_size,
                "episode_duration": self.episode_duration,
            },
        }

        file_path_output_dict = self.path_results / self.series_name / f"results_{run_name}.json"

        with Path.open(file_path_output_dict, "w") as json_file:
            json.dump(output_dict, json_file, indent=4)

        if plot_results:
            save_name = f"{run_name}.png"
            self._plot_simulation_results(save_name)

        return output_dict

    def _get_system_response(
        self, xdata, *args, fmu_outputs, fmu_parameter_variables, fmu_input_variables, fmu_temp_dir
    ) -> np.array:
        """
        Simulate the FMU over a single episode and collect selected outputs for parameter identification.

        This function runs an FMU simulation for the duration of `self.episode_duration`,
        setting both fixed model_parameters and time-varying inputs, and collects the specified outputs.

        Args:
            xdata (array-like): Independent variable values corresponding to the measurement data.
            *args: Parameter values for the current simulation instance (typically from the optimizer).
            fmu_outputs (list[str]): Names of the FMU output variables to collect.
            fmu_parameter_variables (list): FMU parameter variables to be set before the simulation step.
            fmu_input_variables (list): FMU variables driven by the scenario data during the simulation step.
            fmu_temp_dir (str or Path): Temporary directory for FMU instantiation and extraction.

        Returns:
            numpy.ndarray: Flattened FMU outputs with shape (n_timesteps * n_outputs).
            Outputs are stacked as [y1_all_times, y2_all_times, ...] for fitting with curve_fit.
        """

        # transform parameter tuple from curve_fit into list
        args = list(args)
        logger.info("Trying parameters: %s", args)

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

        parameter_values = {
            fmu_parameter_variable.name: args[index]
            for index, fmu_parameter_variable in enumerate(fmu_parameter_variables)
        }
        self._set_fmu_values(fmu, self.model_parameters_init_values | parameter_values)

        fmu.enterInitializationMode()
        fmu.exitInitializationMode()

        logger.debug("Initial values for simulation: %s", self.model_parameters_init_values)

        fmu_episode_outputs = []  # prepare list to collect step outputs from the episode
        current_csv_index = self.start_csv_index  # set current index to start index

        refs = []
        vars_ = []
        for var in fmu_outputs:
            try:
                refs.append(self._model_vars[var]["ref"])
                vars_.append(var)
            except KeyError as e:
                raise KeyError(
                    f"Specified an output value for a variable which is not available in the FMU: {var}"
                ) from e

        # create flipped dictiary for csv -> fmu linkage
        csv_columns_for_fmu_input = {
            fmu_input_name: scenario_column
            for scenario_column, mapped_fmu_inputs in self.scenario_to_fmu_inputs.items()
            for fmu_input_name in mapped_fmu_inputs
        }

        # simulate one episode
        while current_time < self.episode_duration:
            input_values = {
                fmu_input_info.name: self.csv_inputs.loc[
                    current_csv_index,
                    csv_columns_for_fmu_input[fmu_input_info.name],
                ]
                for fmu_input_info in fmu_input_variables
            }
            self._set_fmu_values(fmu, input_values)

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

    def _plot_predictions(
        self,
        save_name: str,
        prediction_series: dict[str, np.ndarray],
        figure_title: str,
        per_output_titles: dict[str, str],
    ):
        xdata1d = list(range(0, self.episode_duration, self.step_size))
        number_of_plots = len(self.target_fmu_outputs)

        fig, axes = plt.subplots(number_of_plots, 1, figsize=(10, 4 * number_of_plots))

        if number_of_plots == 1:
            axes = [axes]

        fig.suptitle(figure_title)

        # Create ticks every 2 hours
        tick_positions, tick_labels = [], []
        max_time = max(xdata1d)
        tick_positions = list(range(0, int(max_time) + 1, 2 * SECONDS_PER_HOUR))
        tick_labels = [str(int(tp / SECONDS_PER_HOUR)) for tp in tick_positions]

        plot_styles = [
            {"color": "blue", "linestyle": "-", "linewidth": 1.5},
            {"color": "green", "linestyle": "-.", "linewidth": 3.0},
            {"color": "red", "linestyle": ":", "linewidth": 2.0},
        ]

        for i, output_name in enumerate(self.target_fmu_outputs):
            # Extract data for this specific output
            y_real = self.ydata[i * self.n_timesteps : (i + 1) * self.n_timesteps]

            # Plot on the corresponding subplot
            axes[i].plot(xdata1d, y_real, label="real", color="black")
            for series_index, (series_label, series_values) in enumerate(prediction_series.items()):
                plot_style = plot_styles[series_index % len(plot_styles)]
                y_series = series_values[i * self.n_timesteps : (i + 1) * self.n_timesteps]
                axes[i].plot(xdata1d, y_series, label=series_label, **plot_style)

            # Convert x-axis ticks to hours
            axes[i].set_xticks(tick_positions)
            axes[i].set_xticklabels(tick_labels)

            # Set labels and title for this subplot
            axes[i].set_xlabel("Time in hours")
            axes[i].set_ylabel("Values")
            axes[i].set_title(per_output_titles[output_name])
            axes[i].legend()
            axes[i].grid(True, alpha=0.3)

            # Adjust layout to prevent overlap
        plt.tight_layout(rect=[0, 0, 1, 0.97])

        # Save the plot
        plt.savefig(Path(self.path_results) / self.series_name / save_name, dpi=300, bbox_inches="tight")
        plt.close()

    def _plot_results(self, save_name: str):
        overall_metrics = self.fit_metrics["overall"]
        figure_title = (
            "Parameter Identification\n"
            f"Overall RMSE before: {overall_metrics['rmse_before']:.4f} | "
            f"after: {overall_metrics['rmse_after']:.4f}"
        )
        per_output_titles = {
            output_name: (
                f"{output_name} -> {output_metrics['scenario_target']}\n"
                f"RMSE before: {output_metrics['rmse_before']:.4f} | "
                f"after: {output_metrics['rmse_after']:.4f}"
            )
            for output_name, output_metrics in self.fit_metrics["per_output"].items()
        }
        self._plot_predictions(
            save_name=save_name,
            prediction_series={
                "initial guess": self.prediction_before,
                "identified": self.prediction_after,
            },
            figure_title=figure_title,
            per_output_titles=per_output_titles,
        )

    def _plot_simulation_results(self, save_name: str):
        overall_metrics = self.simulation_metrics["overall"]
        figure_title = f"Single Episode Simulation\nOverall RMSE: {overall_metrics['rmse']:.4f}"
        per_output_titles = {
            output_name: (f"{output_name} -> {output_metrics['scenario_target']}\nRMSE: {output_metrics['rmse']:.4f}")
            for output_name, output_metrics in self.simulation_metrics["per_output"].items()
        }
        self._plot_predictions(
            save_name=save_name,
            prediction_series={"simulation": self.simulation_prediction},
            figure_title=figure_title,
            per_output_titles=per_output_titles,
        )
