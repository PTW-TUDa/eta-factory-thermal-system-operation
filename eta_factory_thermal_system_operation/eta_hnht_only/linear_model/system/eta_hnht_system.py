from linear_model.components.converter import CombinedHeatPower, CondensingBoiler
from linear_model.components.storage import BufferStorage1R1C, Storage1R1C
from linear_model.system.base_system import BaseSystem
from linear_model.utils.utils import generate_variable_time_array
from pyomo.environ import (
    AbstractModel,
    Binary,
    Constraint,
    Expression,
    Integers,
    NegativeReals,
    NonNegativeReals,
    Objective,
    Param,
    Reals,
    Set,
    SolverFactory,
    Var,
    minimize,
)


class ETASystem(BaseSystem):
    def __init__(self):
        super().__init__()
        self.CHP1 = CombinedHeatPower("CHP1")
        self.CHP2 = CombinedHeatPower("CHP2")
        self.CB = CondensingBoiler("CB")
        self.VSI = Storage1R1C("VSI")
        self.BS = BufferStorage1R1C("BS")
        self.solver = SolverFactory("gurobi")

    def _initialize(self, time_start, prediction_duration) -> AbstractModel:
        """
        Initializes a concrete model for the HNHT system of the ETA factory of TU Darmstadt.

        Parameters:

        Returns:
            ConcreteModel: The initialized concrete model.
        """
        # create variable time array
        self.time_array = generate_variable_time_array(
            start_time=time_start,
            prediction_duration=prediction_duration,
            time_delta_hours=[1, 5],
            time_delta_minutesteps=[3, 15, 30],
        )
        time_in_seconds = [int((time_t - self.time_array[0]).total_seconds()) for time_t in self.time_array]
        self.ts_data = self.ts_data.loc[time_in_seconds]
        self.cost_temperature_per_degree = 1
        # create model
        m = AbstractModel()

        # set time index
        m.t = Set(initialize=time_in_seconds, ordered=True)

        # add parameter from data
        self._add_parameter(m)

        # set parameter
        self.CHP1.set_parameters(
            {
                "must_run_initial": m.must_run_initial_chp1,
            }
        )
        self.CHP2.set_parameters(
            {
                "must_run_initial": m.must_run_initial_chp2,
            }
        )

        # variables producers
        self._add_variables(m)

        # set variables of producers
        self.CHP1.set_variables(
            {
                "Q_th": m.q_th_chp1,
                "control_signal": m.control_chp1,
                "P_el": m.p_el_chp1,
                "switch": m.switch_chp1,
                "is_on": m.is_on_chp1,
                "startup": m.startup_chp1,
            }
        )
        self.CHP2.set_variables(
            {
                "Q_th": m.q_th_chp2,
                "control_signal": m.control_chp2,
                "P_el": m.p_el_chp2,
                "switch": m.switch_chp2,
                "is_on": m.is_on_chp2,
                "startup": m.startup_chp2,
            }
        )
        self.CB.set_variables(
            {
                "Q_th": m.q_th_cb,
                "control_signal": m.control_cb,
                "switch": m.switch_cb,
                "is_on": m.is_on_cb,
            }
        )
        # set variables of storages
        self.VSI.set_variables(
            {
                "Q_th": m.q_th_VSI,
                "T": m.T_VSI,
                "T_HNHT": m.T_HNHT,
                "loading_possible": m.loading_possible_VSI,
            }
        )
        self.BS.set_variables({"Q_th": m.q_th_BS, "T_HNHT": m.T_HNHT})

        # Constraints of producers
        self.CHP1.get_constraints(model=m)
        self.CHP2.get_constraints(model=m)
        self.CB.get_constraints(model=m)
        # Constraints of storages
        self.VSI.get_constraints(model=m)
        self.BS.get_constraints(model=m)

        # define model constraints
        def thermal_balance_rule(m, t):
            return (
                m.q_th_chp1[t]
                + m.q_th_chp2[t]
                + m.q_th_cb[t]
                + m.q_th_VSI[t]
                + m.q_th_BS[t]
                + m.DEBUG[t]
                + m.DEBUG_neg[t]
                == m.consumption[t]
            )

        # add constraints of the system to the model
        m.thermal_balance = Constraint(m.t, rule=thermal_balance_rule)

        # add constraints for fixing the initialized state
        # set the last control signals
        def t_hnht_init_rule(m):
            t_0 = m.t.first()
            return m.T_HNHT[t_0] == m.T_HNHT_obs

        def t_vsi_init_rule(m):
            t_0 = m.t.first()
            return m.T_VSI[t_0] == m.T_VSI_obs

        def control_chp1_init_rule(m):
            t_0 = m.t.first()
            return m.control_chp1[t_0] == m.HNHT_CHP1System_CHP_bStatusOn

        def control_chp2_init_rule(m):
            t_0 = m.t.first()
            return m.control_chp2[t_0] == m.HNHT_CHP2System_CHP_bStatusOn

        def control_cb_init_rule(m):
            t_0 = m.t.first()
            return m.control_cb[t_0] == m.HNHT_CondensingBoilerSystem_controlState_bStatusOn

        m.T_HNHT_init = Constraint(rule=t_hnht_init_rule)
        m.T_VSI_init = Constraint(rule=t_vsi_init_rule)
        m.control_chp1_init = Constraint(rule=control_chp1_init_rule)
        m.control_chp2_init = Constraint(rule=control_chp2_init_rule)
        m.control_cb_init = Constraint(rule=control_cb_init_rule)

        # calculate costs
        m.c_debug = Expression(rule=self.cost_debug)
        m.c_chp1 = Expression(rule=self.CHP1.calculate_cost_operation)
        m.c_s_chp1 = Expression(rule=self.CHP1.calculate_cost_switch)
        m.c_chp2 = Expression(rule=self.CHP2.calculate_cost_operation)
        m.c_s_chp2 = Expression(rule=self.CHP2.calculate_cost_switch)
        m.c_cb = Expression(rule=self.CB.calculate_cost_operation)
        m.c_s_cb = Expression(rule=self.CB.calculate_cost_switch)
        m.cost_operation = Expression(expr=m.c_chp1 + m.c_chp2 + m.c_cb)
        m.cost_switch = Expression(expr=m.c_s_chp1 + m.c_s_chp2 + m.c_s_cb)

        # Temperature costs
        m.temp_dev = Var(m.t, within=NonNegativeReals)

        def temp_dev_pos_rule(m, t):
            # don't go under target temperature
            return m.temp_dev[t] >= m.target_temp[t] - m.T_HNHT[t]

        def temp_dev_neg_rule(m, t):
            # don't exceed 70 degrees --> mean of all levels 68°
            return m.temp_dev[t] >= -(68 - m.T_HNHT[t])

        def temp_bigger_zero_rule(m, t):
            # temp deviation can't be negative
            return m.temp_dev[t] >= 0

        m.temp_dev_pos = Constraint(m.t, rule=temp_dev_pos_rule)
        m.temp_dev_neg = Constraint(m.t, rule=temp_dev_neg_rule)
        m.temp_bigger_zero = Constraint(m.t, rule=temp_bigger_zero_rule)
        m.cost_temperature = Expression(rule=self.cost_temperature_deviation)

        # objective function of the optimization
        m.obj = Objective(expr=m.cost_operation + m.cost_switch + m.c_debug + m.cost_temperature, sense=minimize)
        return m

    def cost_debug(self, model):
        """
        Input:
        model: The optimization model to which the cost is added.

        Output:
        cost_debug: The cost of a debugging component.
        """
        return sum(model.DEBUG[t] * 1000 - model.DEBUG_neg[t] * 1000 for t in model.t)

    def cost_temperature_deviation(self, model):
        return sum(model.temp_dev[t] * self.cost_temperature_per_degree for t in model.t)

    def _add_parameter(self, m):
        m.price_el = Param(m.t, initialize=self.ts_data["price_el"], mutable=True)
        m.price_gas = Param(m.t, initialize=self.ts_data["price_gas"], mutable=True)
        m.consumption = Param(m.t, initialize=self.ts_data["consumption"], mutable=True)
        m.t_env = Param(m.t, initialize=self.ts_data["t_amb"], mutable=True)
        m.productionmode = Param(m.t, initialize=self.ts_data["bproductionmodeactivated"], mutable=True)
        m.target_temp = Param(m.t, initialize=self.ts_data["target_temp"], mutable=True)
        # add parameters from observation handling
        m.HNHT_CHP1System_CHP_bStatusOn = Param(initialize=0, mutable=True)
        m.HNHT_CHP2System_CHP_bStatusOn = Param(initialize=0, mutable=True)
        m.HNHT_CondensingBoilerSystem_controlState_bStatusOn = Param(initialize=0, mutable=True)
        m.T_HNHT_obs = Param(initialize=0, mutable=True)
        m.T_VSI_obs = Param(initialize=0, mutable=True)
        # add params for min running time
        m.must_run_initial_chp1 = Param(m.t, initialize=0, mutable=True)
        m.must_run_initial_chp2 = Param(m.t, initialize=0, mutable=True)

    def _add_variables(self, m):
        # CHP1
        m.q_th_chp1 = Var(m.t, within=NonNegativeReals)
        m.p_el_chp1 = Var(m.t, within=NonNegativeReals)
        m.is_on_chp1 = Var(m.t, within=Binary)
        m.control_chp1 = Var(m.t, within=NonNegativeReals, bounds=(0, 1))
        m.switch_chp1 = Var(m.t, within=Binary)
        m.startup_chp1 = Var(m.t, within=Binary)
        # CHP2
        m.q_th_chp2 = Var(m.t, within=NonNegativeReals)
        m.p_el_chp2 = Var(m.t, within=NonNegativeReals)
        m.is_on_chp2 = Var(m.t, within=Binary)
        m.control_chp2 = Var(m.t, within=NonNegativeReals, bounds=(0, 1))
        m.switch_chp2 = Var(m.t, within=Binary)
        m.startup_chp2 = Var(m.t, within=Binary)
        # CB
        m.q_th_cb = Var(m.t, within=NonNegativeReals)
        m.control_cb = Var(m.t, within=Integers, bounds=(0, 10))
        m.is_on_cb = Var(m.t, within=Binary)
        m.switch_cb = Var(m.t, within=Binary)
        # variables storages
        # VSI
        m.q_th_VSI = Var(m.t, within=Reals)
        m.T_VSI = Var(m.t, within=NonNegativeReals)
        m.loading_possible_VSI = Var(m.t, within=Binary)
        # BS
        m.q_th_BS = Var(
            m.t,
            within=Reals,
            bounds=lambda model, t: (
                self.BS.params["Q_th_min"],
                self.BS.params["Q_th_max"],
            ),
        )
        m.T_HNHT = Var(
            m.t,
            within=NonNegativeReals,
            bounds=lambda model, t: (self.BS.params["T_min"], self.BS.params["T_max"]),
        )
        # add debug variable
        m.DEBUG = Var(m.t, within=NonNegativeReals)
        m.DEBUG_neg = Var(m.t, within=NegativeReals)
