from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from typing import Protocol, runtime_checkable

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.base.dynamic_object import DynamicObject
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.forecasting.contracts import (
    ForecastContractError,
    ForecastUnavailableError,
)


class TimeSeriesSource(Protocol):
    """Minimal time-series reader used by the simulation adapter."""

    def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
        """Return values in the half-open interval ``[start_time, end_time)``."""


def _validate_window(signal_id: str, start_time_s: float, end_time_s: float, as_of_time_s: float) -> None:
    if not signal_id.strip():
        raise ForecastContractError("signal_id must not be empty")
    if not all(isfinite(value) for value in (start_time_s, end_time_s, as_of_time_s)):
        raise ForecastContractError("forecast data-source times must be finite")
    if end_time_s <= start_time_s:
        raise ForecastContractError("forecast data-source window must have positive duration")


@dataclass(frozen=True, slots=True)
class HistoricalObservationRequest:
    """Causal historical window available at a forecast decision time."""

    signal_id: str
    start_time_s: float
    end_time_s: float
    as_of_time_s: float

    def __post_init__(self) -> None:
        _validate_window(self.signal_id, self.start_time_s, self.end_time_s, self.as_of_time_s)
        if self.end_time_s > self.as_of_time_s:
            raise ForecastContractError("historical observations must not extend beyond as_of_time_s")


@dataclass(frozen=True, slots=True)
class KnownFutureExogenousRequest:
    """Future exogenous window explicitly known at a decision time."""

    signal_id: str
    start_time_s: float
    end_time_s: float
    as_of_time_s: float

    def __post_init__(self) -> None:
        _validate_window(self.signal_id, self.start_time_s, self.end_time_s, self.as_of_time_s)
        if self.start_time_s < self.as_of_time_s:
            raise ForecastContractError("known-future windows must start at or after as_of_time_s")


@dataclass(frozen=True, slots=True)
class OracleTargetRequest:
    """Privileged target window used only by explicitly labelled oracle modes."""

    signal_id: str
    start_time_s: float
    end_time_s: float
    as_of_time_s: float

    def __post_init__(self) -> None:
        _validate_window(self.signal_id, self.start_time_s, self.end_time_s, self.as_of_time_s)
        if self.start_time_s < self.as_of_time_s:
            raise ForecastContractError("oracle target windows must start at or after as_of_time_s")


@runtime_checkable
class ForecastDataSource(Protocol):
    """Causal input boundary for forecast providers."""

    @property
    def time_origin(self) -> datetime | None:
        """Return the origin of the source time axis when one exists."""

    def historical_observations(self, request: HistoricalObservationRequest) -> pd.DataFrame:
        """Return observations without exposing values after the decision time."""

    def known_future_exogenous(self, request: KnownFutureExogenousRequest) -> pd.DataFrame:
        """Return only exogenous values explicitly declared known at the decision time."""


@runtime_checkable
class OracleForecastDataSource(ForecastDataSource, Protocol):
    """Simulation-only extension exposing target values to labelled oracle providers."""

    def oracle_target_values(self, request: OracleTargetRequest) -> pd.DataFrame:
        """Return privileged future target values for an oracle benchmark."""


class SimulationScenarioDataSource:
    """Expose scenario data through explicit historical, known-future, and oracle channels."""

    def __init__(
        self,
        *,
        historical_sources: Mapping[str, TimeSeriesSource],
        known_future_sources: Mapping[str, TimeSeriesSource] | None = None,
        oracle_sources: Mapping[str, TimeSeriesSource] | None = None,
    ) -> None:
        self._historical_sources = dict(historical_sources)
        self._known_future_sources = dict(known_future_sources or {})
        self._oracle_sources = dict(oracle_sources or {})

    @property
    def time_origin(self) -> datetime | None:
        for source in self._historical_sources.values():
            frame = getattr(source, "df", None)
            if frame is None or "datetime" not in frame or frame.empty:
                continue
            origin = frame["datetime"].iloc[0]
            return origin.to_pydatetime() if hasattr(origin, "to_pydatetime") else origin
        return None

    @classmethod
    def from_scenario_file(
        cls,
        filename: str,
        *,
        sheet_name: str,
        historical_signal_ids: Collection[str],
        known_future_signal_ids: Collection[str] = (),
        oracle_signal_ids: Collection[str] = (),
    ) -> SimulationScenarioDataSource:
        signal_ids = set(historical_signal_ids) | set(known_future_signal_ids) | set(oracle_signal_ids)
        sources = {
            signal_id: DynamicObject(filename=filename, sheet_name=sheet_name, signal_name=signal_id)
            for signal_id in signal_ids
        }
        return cls(
            historical_sources={signal_id: sources[signal_id] for signal_id in historical_signal_ids},
            known_future_sources={signal_id: sources[signal_id] for signal_id in known_future_signal_ids},
            oracle_sources={signal_id: sources[signal_id] for signal_id in oracle_signal_ids},
        )

    @staticmethod
    def _read(
        sources: Mapping[str, TimeSeriesSource],
        signal_id: str,
        start_time_s: float,
        end_time_s: float,
        channel: str,
    ) -> pd.DataFrame:
        try:
            source = sources[signal_id]
        except KeyError as error:
            raise ForecastUnavailableError(f"signal {signal_id!r} is not registered for {channel} access") from error
        return source.get_values(start_time=start_time_s, end_time=end_time_s)

    def historical_observations(self, request: HistoricalObservationRequest) -> pd.DataFrame:
        return self._read(
            self._historical_sources,
            request.signal_id,
            request.start_time_s,
            request.end_time_s,
            "historical",
        )

    def known_future_exogenous(self, request: KnownFutureExogenousRequest) -> pd.DataFrame:
        return self._read(
            self._known_future_sources,
            request.signal_id,
            request.start_time_s,
            request.end_time_s,
            "known-future",
        )

    def oracle_target_values(self, request: OracleTargetRequest) -> pd.DataFrame:
        return self._read(
            self._oracle_sources,
            request.signal_id,
            request.start_time_s,
            request.end_time_s,
            "oracle",
        )
