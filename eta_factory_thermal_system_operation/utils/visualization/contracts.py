"""Narrow plotting views; native artifacts remain the source of truth."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from math import isfinite
from typing import ClassVar

import pandas as pd

from .validation import validate_frame, validate_signal


class Stage(StrEnum):
    REQUESTED = "REQUESTED"
    WRITTEN = "WRITTEN"
    SELECTED = "SELECTED"
    PHYSICAL = "PHYSICAL"
    EXOGENOUS = "EXOGENOUS"
    DERIVED = "DERIVED"
    REPLAYED = "REPLAYED"


@dataclass(frozen=True)
class RunContext:
    experiment_id: str
    scenario: str
    variant: str
    run_id: str
    use_case: str
    start_utc: pd.Timestamp
    sampling_time_s: float
    seed: int | None = None

    def __post_init__(self) -> None:
        if (
            pd.isna(self.start_utc)
            or self.start_utc.tzinfo is None
            or not isfinite(self.sampling_time_s)
            or self.sampling_time_s <= 0
        ):
            raise ValueError("RunContext requires timezone-aware start and positive sampling time")


@dataclass(frozen=True)
class SignalSpec:
    unit: str
    quantity_kind: str
    stage: Stage
    timestamp_phase: str
    evidence_kind: str
    source_column: str = ""
    network: str | None = None
    component: str | None = None
    agent: str | None = None
    positive_direction: str | None = None

    def __post_init__(self) -> None:
        validate_signal(self)


@dataclass(frozen=True)
class DataView:
    frame: pd.DataFrame
    specs: dict[str, SignalSpec]
    contexts: tuple[RunContext, ...] = ()
    required: ClassVar[tuple[str, ...]] = ()
    identity: ClassVar[tuple[str, ...]] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "frame", self.frame.copy(deep=True))
        object.__setattr__(self, "specs", dict(self.specs))
        validate_frame(self.frame, self.required, self.identity, self.specs)


@dataclass(frozen=True)
class ForecastView(DataView):
    required: ClassVar = (
        "variant",
        "network",
        "agent",
        "issue_s",
        "start_s",
        "end_s",
        "duration_s",
        "lead_s",
        "actual_kw",
        "prediction_kw",
        "provider",
    )
    identity: ClassVar = ("variant", "network", "agent", "duration_s", "lead_s", "issue_s")


@dataclass(frozen=True)
class ClearingView(DataView):
    required: ClassVar = (
        "variant",
        "network",
        "agent",
        "issue_s",
        "duration_s",
        "lead_s",
        "bid_buy_kwh",
        "bid_sell_kwh",
        "cleared_buy_kwh",
        "cleared_sell_kwh",
        "clearing_price",
    )
    identity: ClassVar = ("variant", "network", "agent", "duration_s", "lead_s", "issue_s")


@dataclass(frozen=True)
class SettlementView(DataView):
    required: ClassVar = (
        "variant",
        "network",
        "agent",
        "start_s",
        "end_s",
        "buy_kwh",
        "sell_kwh",
        "balance_kwh",
        "physical_injection_kwh",
        "physical_withdrawal_kwh",
        "cohort",
        "status",
    )
    identity: ClassVar = ("variant", "network", "agent", "start_s")


@dataclass(frozen=True)
class ActionTraceView(DataView):
    required: ClassVar = ("variant", "component", "time_s", "endpoint_s")
    identity: ClassVar = ("variant", "component", "time_s")


@dataclass(frozen=True)
class KPIView(DataView):
    required: ClassVar = ("variant", "metric", "value", "unit", "origin", "scope")
    identity: ClassVar = ("variant", "metric")


@dataclass(frozen=True)
class PeriodEnergyView(DataView):
    required: ClassVar = ("variant", "component", "start_s", "end_s", "requested_kwh", "delivered_kwh")
    identity: ClassVar = ("variant", "component", "start_s")


@dataclass(frozen=True)
class PlotStyle:
    labels: dict[str, str] = field(default_factory=dict)
    colors: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class DispatchView(DataView):
    required: ClassVar = ("variant", "component", "time_s", "endpoint_s", "state", "state_evidence")
    identity: ClassVar = ("variant", "component", "time_s")

    def __post_init__(self) -> None:
        super().__post_init__()
        allowed = {"off", "on", "system on", "loading", "discharging", "unknown"}
        if self.frame.state.isna().any() or not set(self.frame.state) <= allowed:
            raise ValueError("Dispatch requires explicit categorical states, including unknown")
        if (self.frame.endpoint_s <= self.frame.time_s).any():
            raise ValueError("Dispatch intervals must be positive")
        for _, group in self.frame.groupby(["variant", "component"]):
            if (group.time_s.iloc[1:].to_numpy() < group.endpoint_s.iloc[:-1].to_numpy()).any():
                raise ValueError("Dispatch intervals overlap")


@dataclass(frozen=True)
class PowerView(DataView):
    required: ClassVar = ("variant", "network", "component", "signal", "time_s", "endpoint_s", "value_kw", "side")
    identity: ClassVar = ("variant", "network", "component", "signal", "time_s")


@dataclass(frozen=True)
class TemperatureView(DataView):
    required: ClassVar = (
        "variant",
        "network",
        "time_s",
        "endpoint_s",
        "upper_c",
        "middle_c",
        "lower_c",
        "heating_target_c",
        "cooling_target_c",
        "heating_error_k",
        "cooling_error_k",
        "production_mode",
        "heating_mode",
    )
    identity: ClassVar = ("variant", "network", "time_s")


@dataclass(frozen=True)
class CollapseView(DataView):
    required: ClassVar = ("variant", "cohort", "subject", "pair_id", "first_stage", "evidence_kind")
    identity: ClassVar = ("variant", "cohort", "subject", "pair_id")

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.frame[["first_stage", "evidence_kind"]].isna().any().any():
            raise ValueError("Collapse labels and evidence origins must be explicit")
