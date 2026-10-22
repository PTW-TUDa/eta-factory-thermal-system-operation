"""Identity guard shared by the opt-in legacy input adapter and corrected replay."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

MODE = "MAS_LEGACY_UFH_ICTM_X1000"
LEGACY_SHA256 = "916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84"
LEGACY_PATH = Path(__file__).resolve().with_name("eta_heating_networks.fmu")
THERMAL_INPUTS = ("fHeatFlowRate_UnderfloorHeating", "fHeatFlowRate_InnerCapillaryTubeMats")


def adapter_enabled() -> bool:
    mode = os.environ.get(MODE, "0")
    if mode not in ("0", "1"):
        raise ValueError(f"{MODE} must be 0 or 1.")
    return mode == "1"


def verify_legacy_fmu(path: Path) -> str:
    path = Path(path).resolve()
    if path != LEGACY_PATH:
        raise RuntimeError(f"Temporary kW/W adapter rejected: unexpected simulator FMU path: {path}")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != LEGACY_SHA256:
        raise RuntimeError(f"Temporary kW/W adapter forbidden for this FMU: SHA256={actual}")
    return actual
