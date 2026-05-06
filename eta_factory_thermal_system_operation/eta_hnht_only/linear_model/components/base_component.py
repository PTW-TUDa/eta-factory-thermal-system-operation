from __future__ import annotations

"""
This class is the base class for all components in the modular system.
It provides methods for setting parameters and variables, as well as for parameter identification and prediction.
"""


class BaseComponent:
    def __init__(self, *args, **kwargs):
        self.params = {}
        self.vars = {}

    def set_parameters(self, param_dict) -> None:
        """
        Set the component parameters.

        Input
        param_dict: Dictionary containing parameter names and values.
        """
        for p in param_dict:
            if p in self.params:
                self.params[p] = param_dict[p]
            else:
                raise KeyError(f"Parameter '{p}' is not a valid parameter for this component.")

    def set_variables(self, var_dict) -> None:
        """
        Set the component variables.

        Input:
        var_dict: Dictionary containing variable names and values.
        """
        for v in var_dict:
            if v in self.vars:
                self.vars[v] = var_dict[v]
            else:
                raise KeyError(f"Variable '{v}' is not a valid variable for this component.")

    def parameter_identification(self, input_data, target_output, method="minimize", loss="mae", **args):
        """
        Identify and update optimal component parameters using scipy.optimize.

        Input:
        input_data: Input data for the optimization.
        target_output: Target output for the optimization.
        """
        raise NotImplementedError()

    def predict(self, *args, **kwargs):
        raise NotImplementedError()
