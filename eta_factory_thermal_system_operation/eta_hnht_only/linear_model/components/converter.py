from __future__ import annotations

from typing import TYPE_CHECKING

from linear_model.components.base_component import BaseComponent
from pyomo.environ import Constraint

if TYPE_CHECKING:
    pass

"""
This class is the modular component for the combined heat and power plant.
It inherits from the BaseComponent class and implements the necessary methods.
"""


class CombinedHeatPower(BaseComponent):
    def __init__(self, unique_name) -> None:
        super().__init__()
        self.params = {
            "efficiency_el": None,
            "efficiency_th": None,
            "Q_th_intercept": None,
            "Q_th_slope": None,
            "P_el_max": None,
            "switch_cost": None,
            "min_runtime_seconds": None,
            "must_run_initial": None,
        }
        self.vars = {
            "control_signal": None,
            "is_on": None,
            "switch": None,
            "Q_th": None,
            "P_el": None,
            "startup": None,  # for min runtime of CHP
        }
        self.unique_name = unique_name

    def get_constraints(self, model):
        """
        Define optimization constraints for the combined heat and power plant component.

        Input:
        model: The optimization model to which the constraints are added.
        unique_name: A unique name for the component.
        """

        # define constraints
        # CHP can be off (0, if is_on_chp1 = 0) or on and between 0.5 and 1
        def constraint_q_th(m, t):
            u = getattr(m, self.vars["control_signal"].name)
            b_z = getattr(m, self.vars["is_on"].name)
            q_th = getattr(m, self.vars["Q_th"].name)
            return self.params["Q_th_slope"] * u[t] + self.params["Q_th_intercept"] * b_z[t] == q_th[t]

        def constraint_p_el(m, t):
            u = getattr(m, self.vars["control_signal"].name)
            p_el = getattr(m, self.vars["P_el"].name)
            return self.params["P_el_max"] * u[t] == p_el[t]

        def switch_constraint_pos(m, t):
            b_z = getattr(m, self.vars["is_on"].name)
            b_s = getattr(m, self.vars["switch"].name)
            if t == m.t.first():
                return Constraint.Skip
            return b_s[t] >= b_z[t] - b_z[m.t.prev(t)]

        def switch_constraint_neg(m, t):
            b_z = getattr(m, self.vars["is_on"].name)
            b_s = getattr(m, self.vars["switch"].name)
            if t == m.t.first():
                return Constraint.Skip
            return b_s[t] >= b_z[m.t.prev(t)] - b_z[t]

        def control_rule_upper(m, t):
            b_z = getattr(m, self.vars["is_on"].name)
            u = getattr(m, self.vars["control_signal"].name)
            return u[t] <= 1.0 * b_z[t]

        def control_rule_lower(m, t):
            b_z = getattr(m, self.vars["is_on"].name)
            u = getattr(m, self.vars["control_signal"].name)
            return u[t] >= 0.5 * b_z[t]

        # define runtime constraints
        def startup_constraint(m, t):
            b_z = getattr(m, self.vars["is_on"].name)
            b_start = getattr(m, self.vars["startup"].name)
            if t == m.t.first():
                return Constraint.Skip
            return b_start[t] >= b_z[t] - b_z[m.t.prev(t)]

        # Logic behind this constraint:
        # If in the last interval [t, t + min_runtime_seconds] was a start
        # Then the CHP should still be running
        def minimum_runtime_rule(m, t):
            b_z = getattr(m, self.vars["is_on"].name)
            b_start = getattr(m, self.vars["startup"].name)
            relevant_starts = [tau for tau in m.t if 0 <= t - tau < self.params["min_runtime_seconds"]]
            return sum(b_start[tau] for tau in relevant_starts) <= b_z[t]

        def minimum_runtime_initial_rule(m, t):
            b_z = getattr(m, self.vars["is_on"].name)
            must_run_initial = getattr(m, self.params["must_run_initial"].name)
            return b_z[t] >= must_run_initial[t]

        setattr(
            model,
            f"constraint_CHP_power_th_{self.unique_name}",
            Constraint(model.t, rule=constraint_q_th),
        )
        setattr(
            model,
            f"constraint_CHP_power_el_{self.unique_name}",
            Constraint(model.t, rule=constraint_p_el),
        )
        setattr(
            model,
            f"constraint_switch_CHP_pos_{self.unique_name}",
            Constraint(model.t, rule=switch_constraint_pos),
        )
        setattr(
            model,
            f"constraint_switch_CHP_neg_{self.unique_name}",
            Constraint(model.t, rule=switch_constraint_neg),
        )
        setattr(
            model,
            f"constraint_control_CHP_upper_{self.unique_name}",
            Constraint(model.t, rule=control_rule_upper),
        )
        setattr(
            model,
            f"constraint_control_CHP_lower_{self.unique_name}",
            Constraint(model.t, rule=control_rule_lower),
        )
        setattr(
            model,
            f"constraint_start_up_{self.unique_name}",
            Constraint(model.t, rule=startup_constraint),
        )
        setattr(
            model,
            f"constraint_minimum_runtime_{self.unique_name}",
            Constraint(model.t, rule=minimum_runtime_rule),
        )
        setattr(
            model,
            f"constraint_minimum_runtime_initial_{self.unique_name}",
            Constraint(model.t, rule=minimum_runtime_initial_rule),
        )

    def calculate_cost_operation(self, model):
        """
        Calculate the cost of the combined heat and power plant component.

        Input:
        model: The optimization model to which the cost is added.

        Output:
        cost_operation: The cost of the combined heat and power plant component.
        """
        # add (4ct/kWh / 3600s/h) KWK subsidies
        return sum(
            (
                model.price_gas[t] * self.vars["Q_th"][t] / self.params["efficiency_th"]
                - (model.price_el[t] + 0.04 / 3600) * self.vars["P_el"][t]
            )
            * (model.t.next(t) - t)
            for t in model.t
            if t != model.t.last()
        )

    def calculate_cost_switch(self, model):
        """
        Calculate the cost of the combined heat and power plant component.

        Input:
        model: The optimization model to which the cost is added.

        Output:
        cost_switch: The cost of the switch of the combined heat and power plant component.
        """
        return sum(self.params["switch_cost"] * self.vars["switch"][t] for t in model.t if t != model.t.first())


"""
This class is the modular component for the condensing boiler.
It inherits from the BaseComponent class and implements the necessary methods.
"""


class CondensingBoiler(BaseComponent):
    def __init__(self, unique_name) -> None:
        super().__init__()
        self.params = {"efficiency_th": None, "Q_th_max": None, "switch_cost": None}
        self.vars = {
            "control_signal": None,  # gamma in Thesis
            "is_on": None,  # b^z in Thesis
            "switch": None,  # b^s in Thesis
            "Q_th": None,
        }
        self.unique_name = unique_name

    def get_constraints(self, model):
        """
        Define optimization constraints for the condensing boiler component.

        Input:
        model: The optimization model to which the constraints are added.
        unique_name: A unique name for the component.
        """

        # Steuerung aus {0.1, 0.2, ... , 0.9, 1}, deshalb mit 0.1 skalieren
        def constraint_q_th(m, t):
            u = getattr(m, self.vars["control_signal"].name)
            q_th = getattr(m, self.vars["Q_th"].name)
            return self.params["Q_th_max"] * (u[t] / 10) == q_th[t]

        def switch_constraint_pos(m, t):
            b_z = getattr(m, self.vars["is_on"].name)
            b_s = getattr(m, self.vars["switch"].name)
            if t == m.t.first():
                return Constraint.Skip
            return b_s[t] >= b_z[t] - b_z[m.t.prev(t)]

        def switch_constraint_neg(m, t):
            b_s = getattr(m, self.vars["switch"].name)
            b_z = getattr(m, self.vars["is_on"].name)
            if t == m.t.first():
                return Constraint.Skip
            return b_s[t] >= b_z[m.t.prev(t)] - b_z[t]

        def control_rule_upper(m, t):
            u = getattr(m, self.vars["control_signal"].name)
            b_z = getattr(m, self.vars["is_on"].name)
            return u[t] <= 10 * b_z[t]

        def control_rule_lower(m, t):
            u = getattr(m, self.vars["control_signal"].name)
            b_z = getattr(m, self.vars["is_on"].name)
            return u[t] >= 1 * b_z[t]

        setattr(
            model,
            f"constraint_CB_power_th_{self.unique_name}",
            Constraint(model.t, rule=constraint_q_th),
        )
        setattr(
            model,
            f"switch_CB_pos_{self.unique_name}",
            Constraint(model.t, rule=switch_constraint_pos),
        )
        setattr(
            model,
            f"switch_CB_neg_{self.unique_name}",
            Constraint(model.t, rule=switch_constraint_neg),
        )
        setattr(
            model,
            f"constraint_control_CB_upper_{self.unique_name}",
            Constraint(model.t, rule=control_rule_upper),
        )
        setattr(
            model,
            f"constraint_control_CB_lower_{self.unique_name}",
            Constraint(model.t, rule=control_rule_lower),
        )

    def calculate_cost_operation(self, model):
        """
        Calculate the cost of the condensing boiler component.

        Input:
        model: The optimization model to which the cost is added.

        Output:
        cost_operation: The cost of the condensing boiler component.
        """

        return sum(
            (model.price_gas[t] * self.vars["Q_th"][t] / self.params["efficiency_th"]) * (model.t.next(t) - t)
            for t in model.t
            if t != model.t.last()
        )

    def calculate_cost_switch(self, model):
        """
        Calculate the cost of the condensing boiler component.

        Input:
        model: The optimization model to which the cost is added.

        Output:
        cost_operation: The cost of the condensing boiler component.
        """
        return sum(self.params["switch_cost"] * self.vars["switch"][t] for t in model.t if t != model.t.first())
