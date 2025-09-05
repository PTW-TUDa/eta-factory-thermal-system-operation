import pandas as pd
from eta_utility.eta_x.envs import StateVar


def get_state_vars(paths_to_csv: list[str], decimal=",", sep=";"):
    """
    This function extracts the state variables from a given csv config.

    input:
        paths_to_csv: list of paths to the csv config files
        decimal: decimal separator
        sep: separator
    output:
        statevarlist: tuple of state variables
    """
    statevarlist = []

    for path in paths_to_csv:
        dataframe = pd.read_csv(
            path,
            sep=sep,
            decimal=decimal,
            true_values=["True"],
            false_values=["False"],
        )

        for _, row in dataframe.iterrows():
            statevar = StateVar.from_dict(row.dropna())
            statevarlist.append(statevar)

    return tuple(statevarlist)


def get_scenario_id_to_ext_id_mappings(paths_to_csv: list[str], decimal=",", sep=";"):
    """
    This function extracts the mappings between scenario ids and external ids (fmu) for a given csv config.

    input:
        paths_to_csv: list of paths to the csv config files
        decimal: decimal separator
        sep: separator
    output:
        mappings: list of mappings
    """
    mapping = {}

    for path in paths_to_csv:
        dataframe = pd.read_csv(
            path,
            sep=sep,
            decimal=decimal,
            true_values=["True"],
            false_values=["False"],
        )

        for _, row in dataframe.iterrows():
            is_ext_input = row["is_ext_input"]
            from_scenario = row["from_scenario"]
            if is_ext_input is True and from_scenario is True:
                mapping[row["scenario_id"]] = row["ext_id"]

    return mapping
