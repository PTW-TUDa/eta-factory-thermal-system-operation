import pandas as pd


def get_scenario_id_to_ext_id_mappings(paths_to_csv: list[str], decimal=",", sep=";"):
    """
    This function extracts the mappings between scenario ids and external ids (fmu) for a given csv config.

    input:
        paths_to_csv: list of paths to the csv config files
        decimal: decimal separator
        sep: separator
    output:
        mappings: dictionary mapping each scenario_id to one or more ext_id values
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
                scenario_id = row["scenario_id"]
                ext_id = row["ext_id"]
                if scenario_id not in mapping:
                    mapping[scenario_id] = []
                mapping[scenario_id].append(ext_id)

    return mapping


def find_mean_init_values(variances: dict) -> dict:
    # Compute the mean for each entry
    return {key: sum(values) / len(values) for key, values in variances.items()}
