from __future__ import annotations

from logging import getLogger
from typing import Any

import pyomo.environ as pyo
from eta_ctrl.simulators.pyomo_model import PyomoModel

from eta_factory_thermal_system_operation.eta_hnht_only.linear_model.system.eta_hnht_system import ETASystem

log = getLogger(__name__)


class HNHTonlyModel(PyomoModel):
    def __init__(self, **kwargs: Any) -> None:
        raw_params = kwargs.get("model_parameters") or {}
        self.scenario_data = raw_params.pop("scenario_data")
        self.prediction_horizon = float(kwargs["prediction_horizon"])
        self.sampling_time = float(kwargs["sampling_time"])
        self.number_timesteps_per_timedelta = raw_params.pop(
            "number_timesteps_per_timedelta",
            None,
        )
        self.time_delta_minutes = raw_params.pop(
            "time_delta_minutes",
            None,
        )
        self.scenario_time_begin = raw_params.pop("scenario_time_begin")
        kwargs["model_parameters"] = raw_params
        super().__init__(**kwargs)

    def _model(self) -> pyo.AbstractModel:
        """
        Defines the model which optimizes the actions given to the interaction environment

        Returns: Concrete Model of ETA HNHT
        """
        system = ETASystem()
        fehlerfaktor_pumpe = 2.456

        system.CHP1.set_parameters(
            {
                "efficiency_th": 0.67,
                "efficiency_el": 0.27,
                "Q_th_intercept": 5.227,
                "Q_th_slope": 6.85,
                "P_el_max": 6,
                "switch_cost": 0.4,
                "min_runtime_seconds": 10800,
            }
        )
        system.CHP2.set_parameters(
            {
                "efficiency_th": 0.001,  # 0.668,
                "efficiency_el": 0.001,  # 0.282,
                "Q_th_intercept": 0,  # 5.207,
                "Q_th_slope": 0,  # 10.579,
                "P_el_max": 0,  # 8.5,
                "switch_cost": 10000,  # 0.4,
                "min_runtime_seconds": 10800,
            }
        )
        system.CB.set_parameters({"efficiency_th": 0.959, "Q_th_max": 23.7, "switch_cost": 0.3})
        system.VSI.set_parameters(
            {
                "m": 7000,
                "c_p": 4.18,
                "dot(m)_const": 5000 / (3600 * fehlerfaktor_pumpe),
                "ua": 0.0153,
                "delta_t_deadband": 1.0,
            }
        )
        system.BS.set_parameters(
            {
                "C": 950 * 4.18,
                "Q_th_min": -75,
                "Q_th_max": 75,
                "T_min": 45,
                "T_max": 85,
                "ua": 0.006,
            }
        )

        scenario_data = self.scenario_data[
            ["consumption", "price_el", "price_gas", "t_amb", "bproductionmodeactivated"]
        ].copy()

        scenario_data["target_temp"] = (
            54.0 + 14.0 * scenario_data["bproductionmodeactivated"].rolling(window=4, min_periods=1).mean()
        )

        # Vielleicht nicht notwendig, da Daten aus Interaction_environment kommen --> also aus observations entnehmen
        system.initialize(
            ts_data=scenario_data,
            time_start=self.scenario_time_begin,
            prediction_duration=self.prediction_horizon,
            sampling_time=self.sampling_time,
            number_timesteps_per_timedelta=self.number_timesteps_per_timedelta,
            time_delta_minutes=self.time_delta_minutes,
        )

        return system.model
