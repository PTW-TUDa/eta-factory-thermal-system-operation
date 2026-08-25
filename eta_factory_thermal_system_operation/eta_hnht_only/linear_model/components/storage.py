from __future__ import annotations

from typing import TYPE_CHECKING

from pyomo.environ import Constraint

from eta_factory_thermal_system_operation.eta_hnht_only.linear_model.components.base_component import BaseComponent

if TYPE_CHECKING:
    pass

"""
This class is the modular component for storage.
It inherits from the BaseComponent class and implements the necessary methods.
"""


class Storage1R1C(BaseComponent):
    def __init__(self, unique_name) -> None:
        super().__init__()
        self.params = {
            "m": None,
            "c_p": None,
            "dot(m)_const": None,  # fluid mass flow into the storage
            "ua": None,
        }
        self.vars = {
            "Q_th": None,
            "T": None,
            "T_HNHT": None,
            "loading_possible": None,
        }
        self.unique_name = unique_name
        self.BigM_temp = 1e2
        self.BigM_q = 2e2

    def get_constraints(self, model):
        """
        Apply constraints related to thermal storage component to the Pyomo model.

        Input
        model: Pyomo model to which constraints are applied.
        """

        def storage_filling(m, t):
            q_th = getattr(m, self.vars["Q_th"].name)
            temp = getattr(m, self.vars["T"].name)
            if t == m.t.last():
                return Constraint.Skip
            t_next = m.t.next(t)
            delta_t = t_next - t

            return (
                temp[t_next]
                == temp[t]
                - ((q_th[t] - self.params["ua"] * (m.t_env[t] - temp[t])) / (self.params["m"] * self.params["c_p"]))
                * delta_t
            )

        # Loading the storage is only possible if the temperature of the system is above the one from the VSI-storage
        def storage_loading_possible_lower(m, t):
            temp_hnht = getattr(m, self.vars["T_HNHT"].name)
            temp = getattr(m, self.vars["T"].name)
            b_zl = getattr(m, self.vars["loading_possible"].name)

            return temp_hnht[t] - temp[t] <= self.BigM_temp * b_zl[t]

        def storage_loading_possible_upper(m, t):
            temp_hnht = getattr(m, self.vars["T_HNHT"].name)
            temp = getattr(m, self.vars["T"].name)
            b_zl = getattr(m, self.vars["loading_possible"].name)

            return temp_hnht[t] - temp[t] >= -self.BigM_temp * (1 - b_zl[t])

        def storage_q_th_rule_lower1(m, t):
            temp = getattr(m, self.vars["T"].name)
            b_zl = getattr(m, self.vars["loading_possible"].name)
            q_th = getattr(m, self.vars["Q_th"].name)
            temp_hnht = getattr(m, self.vars["T_HNHT"].name)

            return q_th[t] >= (temp[t] - temp_hnht[t]) * self.params["dot(m)_const"] * self.params[
                "c_p"
            ] - self.BigM_q * (1 - b_zl[t])

        def storage_q_th_rule_lower2(m, t):
            b_zl = getattr(m, self.vars["loading_possible"].name)
            q_th = getattr(m, self.vars["Q_th"].name)

            return q_th[t] >= -self.BigM_q * b_zl[t]

        def storage_q_th_rule_upper1(m, t):
            temp = getattr(m, self.vars["T"].name)
            b_zl = getattr(m, self.vars["loading_possible"].name)
            q_th = getattr(m, self.vars["Q_th"].name)
            temp_hnht = getattr(m, self.vars["T_HNHT"].name)

            return (
                q_th[t]
                <= (temp[t] - temp_hnht[t]) * self.params["dot(m)_const"] * self.params["c_p"] + self.BigM_q * b_zl[t]
            )

        def storage_q_th_rule_upper2(m, t):
            q_th = getattr(m, self.vars["Q_th"].name)
            b_zl = getattr(m, self.vars["loading_possible"].name)

            return q_th[t] <= self.BigM_q * (1 - b_zl[t])

        setattr(
            model,
            f"constraint_storage_filling_{self.unique_name}",
            Constraint(model.t, rule=storage_filling),
        )
        setattr(
            model,
            f"constraint_storage_loading_possible_lower_{self.unique_name}",
            Constraint(model.t, rule=storage_loading_possible_lower),
        )
        setattr(
            model,
            f"constraint_storage_loading_possible_upper_{self.unique_name}",
            Constraint(model.t, rule=storage_loading_possible_upper),
        )
        setattr(
            model,
            f"constraint_storage_q_th_rule_lower1_{self.unique_name}",
            Constraint(model.t, rule=storage_q_th_rule_lower1),
        )
        setattr(
            model,
            f"constraint_storage_q_th_rule_lower2_{self.unique_name}",
            Constraint(model.t, rule=storage_q_th_rule_lower2),
        )
        setattr(
            model,
            f"constraint_storage_q_th_rule_upper1_{self.unique_name}",
            Constraint(model.t, rule=storage_q_th_rule_upper1),
        )
        setattr(
            model,
            f"constraint_storage_q_th_rule_upper2_{self.unique_name}",
            Constraint(model.t, rule=storage_q_th_rule_upper2),
        )


class Storage1R1C_deadband(BaseComponent):  # noqa: N801
    """Linear 1R1C storage with mutually exclusive charging and discharging modes."""

    def __init__(self, unique_name) -> None:
        super().__init__(unique_name)
        self.params = {
            "m": None,
            "c_p": None,
            "dot(m)_const": None,  # fluid mass flow into the storage
            "ua": None,
            "delta_t_deadband": 1.0,
        }
        self.vars = {
            "Q_th": None,
            "T": None,
            "T_HNHT": None,
            "is_charging": None,
            "is_discharging": None,
        }
        self.unique_name = unique_name
        self.BigM_temp = 1e2
        self.BigM_q = 2e2

    def get_constraints(self, model):
        """
        Apply constraints related to thermal storage component to the Pyomo model.

        Input
        model: Pyomo model to which constraints are applied.
        """

        def storage_filling(m, t):
            q_th = getattr(m, self.vars["Q_th"].name)
            temp = getattr(m, self.vars["T"].name)
            if t == m.t.last():
                return Constraint.Skip
            t_next = m.t.next(t)
            delta_t = t_next - t
            return (
                temp[t_next]
                == temp[t]
                - ((q_th[t] - self.params["ua"] * (m.t_env[t] - temp[t])) / (self.params["m"] * self.params["c_p"]))
                * delta_t
            )

        def storage_mode_rule(m, t):
            is_charging = getattr(m, self.vars["is_charging"].name)
            is_discharging = getattr(m, self.vars["is_discharging"].name)
            return is_charging[t] + is_discharging[t] <= 1

        def charging_temperature_rule(m, t):
            temp_hnht = getattr(m, self.vars["T_HNHT"].name)
            temp = getattr(m, self.vars["T"].name)
            is_charging = getattr(m, self.vars["is_charging"].name)
            return temp_hnht[t] - temp[t] >= (
                self.params["delta_t_deadband"] * is_charging[t] - self.BigM_temp * (1 - is_charging[t])
            )

        def discharging_temperature_rule(m, t):
            temp_hnht = getattr(m, self.vars["T_HNHT"].name)
            temp = getattr(m, self.vars["T"].name)
            is_discharging = getattr(m, self.vars["is_discharging"].name)
            return temp_hnht[t] - temp[t] <= (
                -self.params["delta_t_deadband"] * is_discharging[t] + self.BigM_temp * (1 - is_discharging[t])
            )

        def heat_flow_lower_rule(m, t):
            q_th = getattr(m, self.vars["Q_th"].name)
            is_charging = getattr(m, self.vars["is_charging"].name)
            return q_th[t] >= -self.BigM_q * is_charging[t]

        def heat_flow_upper_rule(m, t):
            q_th = getattr(m, self.vars["Q_th"].name)
            is_discharging = getattr(m, self.vars["is_discharging"].name)
            return q_th[t] <= self.BigM_q * is_discharging[t]

        def charging_capacity_rule(m, t):
            q_th = getattr(m, self.vars["Q_th"].name)
            temp_hnht = getattr(m, self.vars["T_HNHT"].name)
            temp = getattr(m, self.vars["T"].name)
            is_charging = getattr(m, self.vars["is_charging"].name)
            return q_th[t] >= (
                -(temp_hnht[t] - temp[t]) * self.params["dot(m)_const"] * self.params["c_p"]
                - self.BigM_q * (1 - is_charging[t])
            )

        def discharging_capacity_rule(m, t):
            q_th = getattr(m, self.vars["Q_th"].name)
            temp_hnht = getattr(m, self.vars["T_HNHT"].name)
            temp = getattr(m, self.vars["T"].name)
            is_discharging = getattr(m, self.vars["is_discharging"].name)
            return q_th[t] <= (
                -(temp_hnht[t] - temp[t]) * self.params["dot(m)_const"] * self.params["c_p"]
                + self.BigM_q * (1 - is_discharging[t])
            )

        constraints = {
            "storage_filling": storage_filling,
            "storage_mode": storage_mode_rule,
            "storage_charging_temperature": charging_temperature_rule,
            "storage_discharging_temperature": discharging_temperature_rule,
            "storage_heat_flow_lower": heat_flow_lower_rule,
            "storage_heat_flow_upper": heat_flow_upper_rule,
            "storage_charging_capacity": charging_capacity_rule,
            "storage_discharging_capacity": discharging_capacity_rule,
        }
        for name, rule in constraints.items():
            setattr(model, f"constraint_{name}_{self.unique_name}", Constraint(model.t, rule=rule))


class Storage1R1Cnonlinear(BaseComponent):
    def __init__(self, unique_name) -> None:
        super().__init__()
        self.params = {
            "m": None,
            "c_p": None,
            "dot(m)_const": None,  # fluid flow into the storage
            "ua": None,
        }
        self.vars = {
            "Q_th": None,
            "T": None,
            "T_HNHT": None,
            "control_signal": None,
        }
        self.unique_name = unique_name

    def get_constraints(self, model):
        """
        Apply constraints related to thermal storage component to the Pyomo model.

        Input
        model: Pyomo model to which constraints are applied.
        """

        def storage_filling(m, t):
            q_th = getattr(m, self.vars["Q_th"].name)
            temp = getattr(m, self.vars["T"].name)

            if t == m.t.last():
                return Constraint.Skip
            t_next = m.t.next(t)
            delta_t = t_next - t

            return (
                temp[t_next]
                == temp[t]
                - ((q_th[t] - self.params["ua"] * (m.t_env[t] - temp[t])) / (self.params["m"] * self.params["c_p"]))
                * delta_t
            )

        def storage_q_th_rule(m, t):
            q_th = getattr(m, self.vars["Q_th"].name)
            temp = getattr(m, self.vars["T"].name)
            temp_hnht = getattr(m, self.vars["T_HNHT"].name)

            return (
                q_th[t]
                == self.vars["control_signal"][t]
                * (temp[t] - temp_hnht[t])
                * self.params["dot(m)_const"]
                * self.params["c_p"]
            )

        setattr(
            model,
            f"constraint_storage_filling_{self.unique_name}",
            Constraint(model.t, rule=storage_filling),
        )
        setattr(
            model,
            f"constraint_storage_rule_{self.unique_name}",
            Constraint(model.t, rule=storage_q_th_rule),
        )


class BufferStorage1R1C(BaseComponent):
    def __init__(self, unique_name) -> None:
        super().__init__()
        self.params = {
            "C": None,
            "Q_th_min": None,
            "Q_th_max": None,
            "T_min": None,
            "T_max": None,
            "ua": None,
        }
        self.vars = {
            "Q_th": None,
            "T_HNHT": None,
        }
        self.unique_name = unique_name
        self.t_amb_room = 23

    def get_constraints(self, model):
        """
        Apply constraints related to thermal storage component to the Pyomo model.

        Input
        model: Pyomo model to which constraints are applied.
        """

        def storage_filling(m, t):
            q_th = getattr(m, self.vars["Q_th"].name)
            temp_hnht = getattr(m, self.vars["T_HNHT"].name)
            if t == m.t.last():
                return Constraint.Skip
            t_next = m.t.next(t)
            delta_t = t_next - t
            return -q_th[t] == self.params["C"] * (temp_hnht[t_next] - temp_hnht[t]) / delta_t - self.params["ua"] * (
                self.t_amb_room - temp_hnht[t]
            )

        setattr(
            model,
            f"constraint_storage_filling_{self.unique_name}",
            Constraint(model.t, rule=storage_filling),
        )
