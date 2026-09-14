from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from pyomo.environ import Param, SolverFactory, Var, value

from eta_factory_thermal_system_operation.eta_hnht_only.linear_model.utils.utils import datetime_index_to_seconds

"""
This class is the base class for all systems in the optimization framework.
It provides the basic functionality for initializing the system, optimizing it, and extracting results.
"""


class BaseSystem:
    def __init__(self) -> None:
        self.initialized = False
        self.date_time_index = None
        self.time_array = None
        self.ts_data = None
        self.solver = SolverFactory("gurobi_direct")
        self.objective_value = None
        self.cost_operation = None
        self.cost_switch = None

    def initialize(self, ts_data: pd.DataFrame, *args: Any, **kwargs: Any) -> None:
        """
        Initialize the optimization system with time series data.

        Input:
        ts_data: Time series data as a pandas DataFrame with a DateTimeIndex.
        """
        # Set date_time_index and time_array from ts_data.index
        if isinstance(ts_data.index, np.ndarray):
            self.time_array = ts_data.index
        else:
            self.date_time_index = ts_data.index
            self.time_array = datetime_index_to_seconds(ts_data.index)

        # Set data
        self.ts_data = ts_data
        self.ts_data.index = self.time_array

        # Set model options and solve
        self.solver.options["IntFeasTol"] = 0.01
        self.solver.options["MIPGap"] = 0.05
        self.solver.options["PreSparsify"] = 2

        self.model = self._initialize(*args, **kwargs)
        self.initialized = True

    def optimize(self, tee=True) -> tuple[pd.DataFrame, float, float]:
        """
        Optimize the system and return the results.

        Input:
        tee: Boolean flag to control whether to print solver output.

        Output:
        result: DataFrame with the optimization results.
        """
        # Check if the system is initialized
        if not self.initialized:
            raise ValueError("Optimization system not initialized. Call initialize() first.")

        # Solve the optimization problem
        self.solver.solve(self.model, tee=tee)

        # Return result as dataframe
        result = pd.DataFrame()
        model_vars = self.model.component_map(ctype=[Param, Var])
        for k in model_vars:
            v = model_vars[k]
            s = pd.Series(v.extract_values(), index=v.extract_values().keys())
            result[k] = s
        result.index = self.date_time_index

        # Set cost variables
        self.cost_el = (
            value(getattr(self.model, "cost_el", None)) if getattr(self.model, "cost_el", None) is not None else None
        )
        self.cost_switch = (
            value(getattr(self.model, "cost_switch", None))
            if getattr(self.model, "cost_switch", None) is not None
            else None
        )

        self.objective_value = value(self.model.obj)

        return result

    def _initialize(self):
        """
        Initialize the optimization model. This method should be overridden in subclasses.
        """
        raise NotImplementedError()
