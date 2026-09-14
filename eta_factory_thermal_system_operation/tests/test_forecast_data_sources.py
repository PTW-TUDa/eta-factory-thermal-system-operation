import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting import (
    HistoricalObservationRequest,
    KnownFutureExogenousRequest,
    OracleTargetRequest,
    SimulationScenarioDataSource,
)


class IndexedSource:
    def __init__(self, values: dict[float, float]):
        self.values = values
        self.windows: list[tuple[float, float]] = []

    def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
        self.windows.append((start_time, end_time))
        selected = {time: value for time, value in self.values.items() if start_time <= time < end_time}
        return pd.DataFrame({"value": selected.values()}, index=selected.keys())


def test_historical_request_rejects_access_after_decision_time():
    with pytest.raises(ValueError, match="must not extend beyond"):
        HistoricalObservationRequest(
            signal_id="load",
            start_time_s=0.0,
            end_time_s=61.0,
            as_of_time_s=60.0,
        )


def test_simulation_source_exposes_only_requested_historical_window():
    history = IndexedSource({0.0: 1.0, 60.0: 2.0, 120.0: 3.0})
    data_source = SimulationScenarioDataSource(historical_sources={"load": history})

    values = data_source.historical_observations(
        HistoricalObservationRequest(
            signal_id="load",
            start_time_s=0.0,
            end_time_s=60.0,
            as_of_time_s=60.0,
        )
    )

    assert values["value"].tolist() == [1.0]
    assert history.windows == [(0.0, 60.0)]


def test_known_future_requires_separate_explicit_registration():
    history = IndexedSource({0.0: 1.0})
    known_future = IndexedSource({120.0: 8.0})
    data_source = SimulationScenarioDataSource(
        historical_sources={"ambient_temperature": history},
        known_future_sources={"ambient_temperature_forecast": known_future},
    )
    request = KnownFutureExogenousRequest(
        signal_id="ambient_temperature_forecast",
        start_time_s=120.0,
        end_time_s=180.0,
        as_of_time_s=60.0,
    )

    values = data_source.known_future_exogenous(request)

    assert values["value"].tolist() == [8.0]
    with pytest.raises(ValueError, match="not registered for known-future"):
        data_source.known_future_exogenous(
            KnownFutureExogenousRequest(
                signal_id="ambient_temperature",
                start_time_s=120.0,
                end_time_s=180.0,
                as_of_time_s=60.0,
            )
        )


def test_oracle_target_values_are_not_available_through_causal_channels():
    target = IndexedSource({120.0: -4.0})
    data_source = SimulationScenarioDataSource(
        historical_sources={},
        oracle_sources={"load": target},
    )

    values = data_source.oracle_target_values(
        OracleTargetRequest(
            signal_id="load",
            start_time_s=120.0,
            end_time_s=180.0,
            as_of_time_s=60.0,
        )
    )

    assert values["value"].tolist() == [-4.0]
    with pytest.raises(ValueError, match="not registered for historical"):
        data_source.historical_observations(
            HistoricalObservationRequest(
                signal_id="load",
                start_time_s=0.0,
                end_time_s=60.0,
                as_of_time_s=60.0,
            )
        )
