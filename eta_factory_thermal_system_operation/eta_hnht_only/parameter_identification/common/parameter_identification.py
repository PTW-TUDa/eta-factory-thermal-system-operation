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

def fmu_parameter_identification(  # noqa: PLR0913
    initial_guess: list,
    diff_step,
    plot: bool,
    path_to_fmu,
    path_to_csv,
    start_csv_index,
    csv_inits,
    variances,
    step_size,
    episode_duration,
    csv_to_fmu_inputs,
    fmu_output_to_csv_target,
    day,
    overwrite_column:bool = False,
    column_to_overwrite=None,
    column_to_cumulate=None,
    csv_scaling_factors=None
):
    """
    Parameter Identification an einer FMU welche Custom Inputs pro Zeitschritt übergeben bekommt

    Args:
        initial_guess: Initiale Schätzung der Parameter
        diff_step: wie stark die Parameter pro Zeitschritt variieren sollen (0.1 = 10% Variation je Schritt)
        plot: plotten wenn True
        path_to_fmu: Pfad zur FMU-Datei
        path_to_csv: Pfad zur CSV-Datei, aus der die Szenariodaten gelesen werden sollen
        start_csv_index: Startindex, ab welchem die CSV ausgelesen soll
        csv_inits: Initiale Werte der CSV Datei, welche verwendet werden sollen
        variances: Parameter, die in der PI variiert werden sollen
        step_size: Größe der Zeitschritte in Sekunden
        episode_duration: Dauer der Episode in Sekunden (=Simulationszeit)
        csv_to_fmu_inputs: Inputs, die zu jedem Zeitschritt in die FMU gegeben werden sollen
        fmu_output_to_csv_target: FMU-Outputs (entspricht der variierten Parameter)
        PI_days: Tage innerhalb eines Experiments
        overwrite_column: wenn True, wird die Spalte column_to_overwrite ueberschrieben (Standard:False)
        column_to_overwrite: Spalte in der input-csv, die überschrieben werden soll
                             (Usecase: Kumulierung eines Wertes soll erst ab start_csv_index starten)
        column_to_cumulate: Spalte, welche kumuliert werden soll (z.B. Energieverbrauch)
    Returns:
        keine Richtige Rückgabe, Ergebnisse werden geprintet
    """

    # read sensitive parameters from variance info
    sensitive_parameters = list(variances.keys())

    target_csv_output = next(iter(fmu_output_to_csv_target.values()))
    fmu_output = list(fmu_output_to_csv_target.keys())

    # x create list of time steps
    x = list(range(0, episode_duration, step_size))

    # read fmu and csv
    model_description = read_model_description(path_to_fmu)
    csv_inputs = pd.read_csv(path_to_csv, sep=";")  #, usecols=list(csv_to_fmu_inputs.keys())

    if csv_scaling_factors is not None:
        for column_name, factor in csv_scaling_factors.items():
            if column_name in csv_inputs.columns:
                logging.info("[INFO] Scaling column '%s' by factor %s", column_name, factor)
                csv_inputs[column_name] *= factor

    logging.info("Columns of input csv:\n%s",csv_inputs.columns)

    csv_inputs = csv_inputs.drop(index=csv_inputs.index[0:start_csv_index])
    if  overwrite_column:
         if column_to_overwrite is not None:
            csv_inputs.loc[start_csv_index, column_to_cumulate] = 0
            csv_inputs[column_to_overwrite] = csv_inputs[column_to_cumulate].cumsum()
         else:
            raise ValueError("overwrite_column is True, but column_to_overwrite is not specified!")

    logging.info("\nFirst lines of input file: \n%s", csv_inputs.head())

    # get temporary directory of unzipped fmu
    fmu_temp_dir = extract(path_to_fmu)

    # Custom Inputs/Outputs/Varianzparameter werden aus der FMU ausgelesen
    fmu_inputs = [v for v in model_description.modelVariables if v.causality == "input"]

    all_fmu_parameters = [v for v in model_description.modelVariables if v.causality == "parameter"]
    # Create a dictionary for quick lookups by name
    parameters_dict = {param.name: param for param in all_fmu_parameters}
    # Find parameters that are specified in sensitive_parameters
    fmu_variance_parameters = [parameters_dict[name] for name in sensitive_parameters if name in parameters_dict]

    # Create list of all variance parameters and inputs for the FMU
    fmu_params_inputs = fmu_variance_parameters + fmu_inputs

    # Extract the column names for usecols in pd.read_csv()
    column_names = [details["name"] for details in csv_inits.values()]

    # Reading the initialization values from the CSV
    init_values = pd.read_csv(path_to_csv, sep=";", usecols=column_names).iloc[start_csv_index]

    # Creating a reversed dictionary for mapping CSV column names back to the original keys in csv_inits
    reversed_csv_inits = {details["name"]: key for key, details in csv_inits.items()}

    # Applying the specified 'add' and 'multiply' operations to the initialization values
    csv_init_values = {
        reversed_csv_inits[col]: (init_values[col] + csv_inits[reversed_csv_inits[col]]["add"])
        * csv_inits[reversed_csv_inits[col]]["multiply"]
        for col in init_values.index
    }

    f = partial(
        get_system_response,
        csv_inputs=csv_inputs,
        fmu_output=fmu_output,
        fmu_params_inputs=fmu_params_inputs,
        model_description=model_description,
        fmu_temp_dir=fmu_temp_dir,
        episode_duration=episode_duration,
        step_size=step_size,
        start_csv_index=start_csv_index,
        csv_init_values=csv_init_values,
        csv_to_fmu_inputs=csv_to_fmu_inputs,
    )

    # Creating the list of tuples again with the updated dictionary
    bounds = [tuple(values[i] for values in variances.values()) for i in range(len(next(iter(variances.values()))))]

    y = csv_inputs[target_csv_output].iloc[0:int(episode_duration / step_size)]

    logging.info("\nFirst lines of %s:\n%s", format(target_csv_output), y.head(5))

    logging.info("Performing parameter identification, please wait...")
    # perform curve_fit as many times as needed
    popt, pcov = curve_fit(f=f, xdata=x, ydata=y, p0=initial_guess, bounds=bounds, diff_step=diff_step)

    # create output dict
    output_dict = {
        fmu_output[0]: {sensitive_parameters[i]: popt[i] for i in range(len(sensitive_parameters))},
        "pcov of " + str(fmu_output[0]): str(pcov),
    }

    # plot here

    if plot:
        directory = current_file_path.parent.parent / "ReducedBoschSystem" / "results" / "parameter_identification"

        compare_parameters = {
                "base": initial_guess,
                "identified": popt,
        }
        # fill plot dict
        plot_dict = {}
        for i in range(len(compare_parameters)):
            # add args depending on popt length
            args = ()
            for pos in range(len(popt)):
                args = (*args, list(compare_parameters.values())[i][pos])
            # fill plot dict
            plot_dict[list(compare_parameters.keys())[i]] = f(
                x,
                *args,
                csv_inputs=csv_inputs,
                fmu_output=fmu_output,
                fmu_params_inputs=fmu_params_inputs,
                model_description=model_description,
                fmu_temp_dir=fmu_temp_dir,
                episode_duration=episode_duration,
                step_size=step_size,
                start_csv_index=start_csv_index,
                csv_init_values=csv_init_values,
                csv_to_fmu_inputs=csv_to_fmu_inputs,
            )

        plt.figure(figsize=(10, 5))  # Optional: Sets the figure size

        # Plotting both lists
        plt.plot(x, y, label="real", color="black")
        plt.plot(x, plot_dict["base"], label="initial guess", color="blue", linestyle = "-")
        plt.plot(x, plot_dict["identified"], label="identified", color="green", linestyle = "-.", linewidth = 3.0)

        # Adding labels and title
        plt.xlabel("Index")
        plt.ylabel("Values")
        plt.title("Parameteridentification of " + str(fmu_output[0]))
        plt.legend()  # This adds a legend using the labels provided in the plot calls

        # Ensure the output directory exists
        if not directory.exists():
            directory.mkdir(parents=True)

        # Save the plot
        #for day in PI_days:
        plot_filename = directory / f"day_{day}_{(next(iter(fmu_output_to_csv_target.values())))}.png"
        plt.savefig(plot_filename)

    return output_dict





def get_system_response(  # noqa: PLR0913
    xdata,
    *args,
    csv_inputs,
    fmu_output,
    fmu_params_inputs,
    model_description,
    fmu_temp_dir,
    episode_duration: float,
    step_size: float,
    start_csv_index: int,
    csv_init_values: dict,
    csv_to_fmu_inputs: dict,
):
    """
    FMU Simulation mit Custom Inputs und Multiprocessing

    Args:
        args: Übergebene Zufallswerte für die Varianzparameter für die aktuelle Instanz
        csv_inputs:Inputs, welche jeden Zeitschritt gesetzt werden
        outputs:Outputs der FMU
        fmu_params_inputs: Liste für die Values die übergeben werden
        model_decription: Model Beschreibung der FMU
        step_size: Schrittgröße der Zeitschritt während der FMU Simulation
        episode_duration: Endzeitpunkt
        inputOrder: Reihenfolge in der die csv_inputs in die FMU gegeben sollen(gleicher Name wie die Cols in der CSV)
        start_csv_index: Startindex, ab welchem die CSV ausgelesen soll

    Returns:
        iterationvalue: Liste mit den Varianzen der Outputs
    """

    # transform parameter touple from curve_fit into list
    args = list(args)
    logging.info("Trying parameters: %s", args)

    # setup fmu
    fmu = FMU2Slave(
        guid=model_description.guid,
        unzipDirectory=fmu_temp_dir,
        modelIdentifier=model_description.coSimulation.modelIdentifier,
        instanceName="fmu_instance",
    )

    fmu.instantiate()
    current_time = 0.0
    fmu.setupExperiment(startTime=current_time)

    # Initialize
    fmu.enterInitializationMode()
    # Set the initialization values here
    for value_name, value_ in csv_init_values.items():
        tempvalue = [v for v in model_description.modelVariables if v.name == value_name]
        if tempvalue:  # Check if the variable was found
            logging.debug("Setting %s to %s.", value_name, value_)
            fmu.setReal([tempvalue[0].valueReference], [value_])
        else:
            logging.warning("Initialization variable %s not found in FMU.", value_name)

    fmu.exitInitializationMode()

    logging.debug("Initial values for simulation: %s", csv_init_values)


    fmu_episode_outputs = []  # prepare list to collect step outputs from the episode
    current_csv_index = start_csv_index  # set current index to start index

    # get the indices of the selected outputs for the sensitivity analysis
    all_outputs = [v for v in model_description.modelVariables if v.causality == "output"]
    selected_outputs = [output for output in all_outputs if output.name in fmu_output]

    # create flipped dictiary for csv -> fmu linkage
    csv_colums_for_fmu_input = {value: key for key, value in csv_to_fmu_inputs.items()}

    # simulate one episode
    while current_time < episode_duration:
        # setting fmu variance parameters (stay constant) and inputs (change)
        for counter_of_params, fmu_param_info in enumerate(fmu_params_inputs):
            if fmu_param_info.causality == "parameter":
                # set values in fmu
                fmu.setReal([fmu_param_info.valueReference], [args[counter_of_params]])
            elif fmu_param_info.causality == "input":
                current_value = csv_inputs.loc[
                    current_csv_index,
                    csv_colums_for_fmu_input[fmu_param_info.name],
                ]
                # set values in fmu
                if fmu_param_info.type == "Real":
                    fmu.setReal([fmu_param_info.valueReference], [current_value])
                elif fmu_param_info.type == "Boolean":
                    fmu.setBoolean([fmu_param_info.valueReference], [int(current_value)])

        # Collecting and storing output values
        fmu_step_outputs = [fmu.getReal([v.valueReference])[0] for v in selected_outputs]
        fmu_episode_outputs.append(fmu_step_outputs[0])

        # perform step and collect step outputs of the chosen
        try:
            fmu.doStep(currentCommunicationPoint=current_time, communicationStepSize=step_size)
        except FMICallException:
            return [1e10] * len(xdata)  # penalize invalid parameter guess
        current_time += step_size
        current_csv_index += 1

    # terminate fmu after episode simulation
    fmu.terminate()
    fmu.freeInstance()

    # return list of chosen fmu output
    return np.array(fmu_episode_outputs)
