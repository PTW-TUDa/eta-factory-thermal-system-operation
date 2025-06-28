import pandas as pd
from eta_utility.eta_x.envs import StateVar


def get_state_vars(paths_to_csv: list[str], decimal=",", sep=";"):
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
