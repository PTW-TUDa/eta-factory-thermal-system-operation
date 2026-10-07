import pandas as pd
import pytest

from eta_factory_thermal_system_operation.tests.helpers import make_observation
from eta_factory_thermal_system_operation.utils.mbc_utils.base.messages import trade_msg
from eta_factory_thermal_system_operation.utils.mbc_utils.components.consumer import ConsumerAgent
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting import (
    data_sources as data_sources_module,
)


def _make_consumer(  # noqa: PLR0913
    experiment_config: dict,
    *,
    demand: str | None = None,
    demand_signal: str | None = None,
    forecast_provider: str | None = None,
    forecast_sign_convention: str | None = None,
    forecast_source_cadence_s: int | None = None,
    short_product_forecast_mode: str | None = None,
    short_product_forecast_margin: float | None = None,
    short_product_forecast_std_factor: float | None = None,
    short_product_volatility_threshold: float | None = None,
    heat_energy_key: str = "fHeatEnergy_StaticHeating",
    heat_energy_aliases: list[str] | None = None,
) -> ConsumerAgent:
    model_parameters: dict[str, object] = {
        "min_acceptance_ratio": 0,
        "product_allocation": [[1], [1, 1, 1]],
        "short_product_forecast_mode": "max_mean_p95",
        "short_product_forecast_margin": 0.05,
        "short_product_forecast_std_factor": 1.0,
        "short_product_volatility_threshold": 0.25,
    }
    if demand is not None:
        model_parameters["demand"] = demand
    if demand_signal is not None:
        model_parameters["demand_signal"] = demand_signal
    elif demand is not None:
        model_parameters["demand_signal"] = "static_heating_thermal_load"
    if forecast_provider is not None:
        model_parameters["forecast_provider"] = forecast_provider
    if forecast_sign_convention is not None:
        model_parameters["forecast_sign_convention"] = forecast_sign_convention
    if forecast_source_cadence_s is not None:
        model_parameters["forecast_source_cadence_s"] = forecast_source_cadence_s
    if short_product_forecast_mode is not None:
        model_parameters["short_product_forecast_mode"] = short_product_forecast_mode
    if short_product_forecast_margin is not None:
        model_parameters["short_product_forecast_margin"] = short_product_forecast_margin
    if short_product_forecast_std_factor is not None:
        model_parameters["short_product_forecast_std_factor"] = short_product_forecast_std_factor
    if short_product_volatility_threshold is not None:
        model_parameters["short_product_volatility_threshold"] = short_product_volatility_threshold
    cfg = {
        "base_config": {
            "connections_markets": ["HNHT"],
            "connections_traders": [],
            "env_inputs": {"fHeatEnergy": heat_energy_key},
            "env_outputs": {},
        },
        "model_config": {
            "capacity_model": "demand_prescribed",
            "pricing_model": "demand_pricing",
            "model_parameters": model_parameters,
        },
    }
    if heat_energy_aliases is not None:
        cfg["base_config"]["observation_aliases"] = {"fHeatEnergy": heat_energy_aliases}
    agent = ConsumerAgent("StaticHeatingSystem", "consumer", cfg, experiment_config)
    agent.setup_agent()
    return agent


def test_consumer_get_state_uses_cumulative_energy(experiment_config):
    agent = _make_consumer(experiment_config)
    obs0 = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, **{"fHeatEnergy_StaticHeating": 102.5})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)
    assert agent.trading_table[0]["real_energy_neg"] == 2.5


@pytest.mark.parametrize(
    ("meter_delta", "trade_type", "bucket", "expected_residual"),
    [(2.5, "buy", "cleared_energy_neg", 1.5), (-2.5, "sell", "cleared_energy_pos", -1.5)],
)
def test_consumer_rebid_reduces_demand_after_clearing(
    experiment_config, meter_delta, trade_type, bucket, expected_residual
):
    agent = _make_consumer(experiment_config)
    agent.get_state(make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0}), 0)
    agent.get_state(make_observation(time=30, **{"fHeatEnergy_StaticHeating": 100.0 + meter_delta}), 1)
    product = {"product_type": 900, "lead_time": 0}
    initial_orders = agent.trade(product)
    assert initial_orders[0]["order_type"] == trade_type
    assert initial_orders[0]["quantity"] == pytest.approx(2.5)

    agent.process_msg(trade_msg("HNHT", agent.name, 900, 0, trade_type, 1.0, 0.2))
    assert agent.trading_table[0][bucket] == 1.0
    residual_orders = agent.trade(product)

    assert agent.min_demand == pytest.approx(expected_residual)
    assert residual_orders[0]["order_type"] == trade_type
    assert residual_orders[0]["quantity"] == pytest.approx(abs(expected_residual))


def test_consumer_set_actions_returns_empty_when_no_outputs(experiment_config):
    agent = _make_consumer(experiment_config)
    obs = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 0.0})
    agent.get_state(obs, 0)
    assert agent.set_actions() == {}


def test_consumer_converts_negative_consumption_forecast_to_buy_demand(experiment_config, monkeypatch):
    windows: list[tuple[float, float]] = []

    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            self.filename = filename
            self.sheet_name = sheet_name
            self.signal_name = signal_name

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            windows.append((start_time, end_time))
            return pd.DataFrame({"value": [-12.0, -12.0]})

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    agent = _make_consumer(
        experiment_config,
        demand="dummy.xlsx",
        forecast_sign_convention="negative_for_consumption",
    )
    obs0 = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, **{"fHeatEnergy_StaticHeating": 102.5})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)
    messages = agent.trade({"product_type": 900, "lead_time": 0})
    assert agent.min_demand == pytest.approx(3.15)
    assert messages[0]["order_type"] == "buy"
    assert windows == [(30, 930)]


def test_consumer_trade_falls_back_to_meter_delta_without_forecast(experiment_config):
    agent = _make_consumer(experiment_config)
    obs0 = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, **{"fHeatEnergy_StaticHeating": 102.5})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)
    messages = agent.trade({"product_type": 900, "lead_time": 0})
    assert agent.min_demand == pytest.approx(2.5)
    assert messages[0]["order_type"] == "buy"


def test_consumer_rejects_unknown_forecast_sign_convention(experiment_config):
    with pytest.raises(ValueError, match="invalid-sign"):
        _make_consumer(
            experiment_config,
            demand="dummy.xlsx",
            forecast_sign_convention="invalid-sign",
        )


def test_consumer_persistence_uses_completed_value_for_bid(experiment_config, monkeypatch):
    windows: list[tuple[float, float]] = []

    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            pass

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            windows.append((start_time, end_time))
            return pd.DataFrame({"value": [-12.0]}, index=[840.0])

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    agent = _make_consumer(
        experiment_config,
        demand="dummy.xlsx",
        forecast_provider="persistence",
        forecast_sign_convention="negative_for_consumption",
        forecast_source_cadence_s=60,
    )
    obs0 = make_observation(time=840, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=900, **{"fHeatEnergy_StaticHeating": 100.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)

    short_msgs = agent.trade({"product_type": 900, "lead_time": 0})
    long_msgs = agent.trade({"product_type": 3600, "lead_time": 7200})

    assert short_msgs[0]["quantity"] == pytest.approx(3.0)
    assert short_msgs[0]["order_type"] == "buy"
    assert long_msgs[0]["quantity"] == pytest.approx(12.0)
    assert long_msgs[0]["order_type"] == "buy"
    assert windows == [(840, 900), (840, 900)]


def test_consumer_forecast_uses_lead_time_window(experiment_config, monkeypatch):
    windows: list[tuple[float, float]] = []

    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            self.filename = filename
            self.sheet_name = sheet_name
            self.signal_name = signal_name

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            windows.append((start_time, end_time))
            value = -20.0 if start_time >= 3600 else -10.0
            return pd.DataFrame({"value": [value]})

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    agent = _make_consumer(experiment_config, demand="dummy.xlsx")
    obs0 = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, **{"fHeatEnergy_StaticHeating": 100.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)

    short_msgs = agent.trade({"product_type": 900, "lead_time": 0})
    long_msgs = agent.trade({"product_type": 3600, "lead_time": 7200})

    assert short_msgs[0]["quantity"] == pytest.approx(2.625)
    assert long_msgs[0]["quantity"] == pytest.approx(20.0)
    assert windows == [(30, 930), (7230, 10830)]


def test_consumer_forecast_uses_scenario_time_window(experiment_config, monkeypatch):
    windows: list[tuple[float, float]] = []

    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            self.filename = filename
            self.sheet_name = sheet_name
            self.signal_name = signal_name

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            windows.append((start_time, end_time))
            return pd.DataFrame({"value": [-10.0]})

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    agent = _make_consumer(experiment_config, demand="dummy.xlsx")
    obs0 = make_observation(time=0, scenario_time=7200, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, scenario_time=7230, **{"fHeatEnergy_StaticHeating": 100.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)

    agent.trade({"product_type": 900, "lead_time": 0})
    assert windows == [(7230, 8130)]


def test_consumer_short_product_uses_max_mean_p95_with_margin(experiment_config, monkeypatch):
    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            self.filename = filename
            self.sheet_name = sheet_name
            self.signal_name = signal_name

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            return pd.DataFrame({"value": [-10.0, -10.0, -10.0, -50.0]})

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    agent = _make_consumer(
        experiment_config,
        demand="dummy.xlsx",
        short_product_forecast_mode="max_mean_p95",
        short_product_forecast_margin=0.05,
    )
    obs0 = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, **{"fHeatEnergy_StaticHeating": 100.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)

    short_msgs = agent.trade({"product_type": 900, "lead_time": 0})
    assert short_msgs[0]["quantity"] == pytest.approx(2.625)


def test_consumer_hourly_product_keeps_mean(experiment_config, monkeypatch):
    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            self.filename = filename
            self.sheet_name = sheet_name
            self.signal_name = signal_name

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            return pd.DataFrame({"value": [-10.0, -10.0, -10.0, -50.0]})

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    agent = _make_consumer(
        experiment_config,
        demand="dummy.xlsx",
        short_product_forecast_mode="max_mean_p95",
        short_product_forecast_margin=0.05,
    )
    obs0 = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, **{"fHeatEnergy_StaticHeating": 100.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)

    long_msgs = agent.trade({"product_type": 3600, "lead_time": 0})
    assert long_msgs[0]["quantity"] == pytest.approx(20.0)


def test_consumer_short_product_mode_max_mean_p99(experiment_config, monkeypatch):
    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            self.filename = filename
            self.sheet_name = sheet_name
            self.signal_name = signal_name

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            return pd.DataFrame({"value": [-10.0, -10.0, -10.0, -50.0]})

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    agent = _make_consumer(
        experiment_config,
        demand="dummy.xlsx",
        short_product_forecast_mode="max_mean_p99",
        short_product_forecast_margin=0.05,
    )
    obs0 = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, **{"fHeatEnergy_StaticHeating": 100.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)

    short_msgs = agent.trade({"product_type": 900, "lead_time": 0})
    expected_power = -max(20.0, float(pd.Series([10.0, 10.0, 10.0, 50.0]).quantile(0.99))) * 1.05
    assert short_msgs[0]["quantity"] == pytest.approx(abs(expected_power) * 900 / 3600)


def test_consumer_short_product_mode_max_only(experiment_config, monkeypatch):
    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            self.filename = filename
            self.sheet_name = sheet_name
            self.signal_name = signal_name

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            return pd.DataFrame({"value": [-10.0, -10.0, -10.0, -50.0]})

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    agent = _make_consumer(
        experiment_config,
        demand="dummy.xlsx",
        short_product_forecast_mode="max_only",
        short_product_forecast_margin=0.05,
    )
    obs0 = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, **{"fHeatEnergy_StaticHeating": 100.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)

    short_msgs = agent.trade({"product_type": 900, "lead_time": 0})
    assert short_msgs[0]["quantity"] == pytest.approx(13.125)


def test_consumer_short_product_mode_mean_plus_std(experiment_config, monkeypatch):
    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            self.filename = filename
            self.sheet_name = sheet_name
            self.signal_name = signal_name

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            return pd.DataFrame({"value": [-10.0, -10.0, -10.0, -50.0]})

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    agent = _make_consumer(
        experiment_config,
        demand="dummy.xlsx",
        short_product_forecast_mode="mean_plus_std",
        short_product_forecast_margin=0.0,
        short_product_forecast_std_factor=1.0,
    )
    obs0 = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, **{"fHeatEnergy_StaticHeating": 100.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)

    short_msgs = agent.trade({"product_type": 900, "lead_time": 0})
    expected_power = -(20.0 + 17.320508075688775)
    assert short_msgs[0]["quantity"] == pytest.approx(abs(expected_power) * 900 / 3600)


def test_consumer_short_product_mode_adaptive_quantile_uses_p99(experiment_config, monkeypatch):
    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            self.filename = filename
            self.sheet_name = sheet_name
            self.signal_name = signal_name

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            return pd.DataFrame({"value": [-10.0, -10.0, -10.0, -50.0]})

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    agent = _make_consumer(
        experiment_config,
        demand="dummy.xlsx",
        short_product_forecast_mode="adaptive_quantile",
        short_product_forecast_margin=0.05,
        short_product_volatility_threshold=0.2,
    )
    obs0 = make_observation(time=0, **{"fHeatEnergy_StaticHeating": 100.0})
    obs1 = make_observation(time=30, **{"fHeatEnergy_StaticHeating": 100.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)

    short_msgs = agent.trade({"product_type": 900, "lead_time": 0})
    expected_power = -max(20.0, float(pd.Series([10.0, 10.0, 10.0, 50.0]).quantile(0.99))) * 1.05
    assert short_msgs[0]["quantity"] == pytest.approx(abs(expected_power) * 900 / 3600)


def test_consumer_passes_demand_signal_to_dynamic_object(experiment_config, monkeypatch):
    ctor_args: dict[str, object] = {}

    class FakeDynamicObject:
        def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
            ctor_args["filename"] = filename
            ctor_args["sheet_name"] = sheet_name
            ctor_args["signal_name"] = signal_name

        def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
            return pd.DataFrame({"value": [-5.0]})

    monkeypatch.setattr(data_sources_module, "DynamicObject", FakeDynamicObject)
    _make_consumer(
        experiment_config,
        demand="ETAFactory_HNHT_ScenarioData.csv",
        demand_signal="static_heating_thermal_load",
    )

    assert ctor_args["filename"] == "ETAFactory_HNHT_ScenarioData.csv" or str(ctor_args["filename"]).endswith(
        "ETAFactory_HNHT_ScenarioData.csv"
    ), "demand file path must be the given filename or a resolved path ending with it"
    assert ctor_args["sheet_name"] == "StaticHeatingSystem"
    assert ctor_args["signal_name"] == "static_heating_thermal_load"
