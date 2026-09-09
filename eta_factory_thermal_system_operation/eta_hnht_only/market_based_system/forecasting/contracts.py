from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from typing import Protocol, runtime_checkable


class ForecastContractError(ValueError):
    """Raised when forecast inputs or outputs violate the MBC contract."""


class ForecastUnavailableError(ForecastContractError):
    """Raised when a configured provider cannot supply a valid forecast."""


class ForecastStatus(StrEnum):
    """Information status carried by each demand forecast."""

    OK = "ok"
    ORACLE = "oracle"
    FALLBACK = "fallback"


class DemandSignConvention(StrEnum):
    """Sign used by the forecast source before conversion to MBC demand."""

    NEGATIVE_FOR_CONSUMPTION = "negative_for_consumption"
    POSITIVE_FOR_CONSUMPTION = "positive_for_consumption"


@dataclass(frozen=True, slots=True)
class DemandForecastRequest:
    """One product-aligned forecast request on the scenario time axis."""

    agent_id: str
    signal_id: str
    issued_at_s: float
    product_duration_s: int
    lead_time_s: int

    def __post_init__(self) -> None:
        if not self.agent_id.strip() or not self.signal_id.strip():
            raise ForecastContractError("agent_id and signal_id must not be empty")
        if not isfinite(self.issued_at_s):
            raise ForecastContractError("issued_at_s must be finite")
        if (
            isinstance(self.product_duration_s, bool)
            or not isinstance(self.product_duration_s, int)
            or self.product_duration_s <= 0
        ):
            raise ForecastContractError("product_duration_s must be a positive integer")
        if isinstance(self.lead_time_s, bool) or not isinstance(self.lead_time_s, int) or self.lead_time_s < 0:
            raise ForecastContractError("lead_time_s must be a non-negative integer")

    @property
    def target_start_s(self) -> float:
        return self.issued_at_s + self.lead_time_s

    @property
    def target_end_s(self) -> float:
        return self.target_start_s + self.product_duration_s


@dataclass(frozen=True, slots=True)
class DemandForecast:
    """Product-aligned demand point forecast with explicit provenance."""

    point_kw: float
    sign_convention: DemandSignConvention
    provider_id: str
    model_version: str
    status: ForecastStatus
    issued_at_s: float
    target_start_s: float
    target_end_s: float
    information_cutoff_s: float | None
    fallback_from: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "status", ForecastStatus(self.status))
        object.__setattr__(self, "sign_convention", DemandSignConvention(self.sign_convention))
        if not isfinite(self.point_kw):
            raise ForecastContractError("point_kw must be finite")
        if not all(isfinite(value) for value in (self.issued_at_s, self.target_start_s, self.target_end_s)):
            raise ForecastContractError("forecast time boundaries must be finite")
        if not self.provider_id.strip() or not self.model_version.strip():
            raise ForecastContractError("provider_id and model_version must not be empty")
        if self.target_start_s < self.issued_at_s or self.target_end_s <= self.target_start_s:
            raise ForecastContractError("forecast target window is invalid")
        if self.information_cutoff_s is not None and not isfinite(self.information_cutoff_s):
            raise ForecastContractError("information_cutoff_s must be finite when provided")
        if (
            self.status is not ForecastStatus.ORACLE
            and self.information_cutoff_s is not None
            and self.information_cutoff_s > self.issued_at_s
        ):
            raise ForecastContractError("causal forecast information exceeds issued_at_s")
        if self.status is ForecastStatus.FALLBACK and not self.fallback_from:
            raise ForecastContractError("fallback forecasts must identify the failed primary provider")
        if self.status is not ForecastStatus.FALLBACK and self.fallback_from is not None:
            raise ForecastContractError("fallback_from is only valid for fallback forecasts")


@runtime_checkable
class DemandForecastProvider(Protocol):
    """Interface implemented by legacy, baseline, and learned demand models."""

    provider_id: str
    model_version: str

    def predict(self, request: DemandForecastRequest) -> DemandForecast:
        """Return one forecast for the requested MBC product window."""
