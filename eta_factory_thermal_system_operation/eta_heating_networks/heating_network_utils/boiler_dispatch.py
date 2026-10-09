"""Simulation-only inverse heat balance; local FMU control remains authoritative."""

from collections.abc import Mapping

import numpy as np

BOILER_DISPATCH_MODES = ("fixed_temperature", "quantity_temperature")
BOILER_RETURN_K = "diagnostic_CB_return_temperature_K"
BOILER_VOLUME_FLOW_M3_S = "diagnostic_CB_volume_flow_m3_s"
MIN_BOILER_FLOW_M3_H = 0.01  # Same low-flow threshold as the existing HNHT MPC translation.
VOLUMETRIC_HEAT_CAPACITY_KJ_M3_K = 4180.0
MAX_BOILER_SETPOINT_C = 82.0

# SI aliases are confirmed by the FMU's typed physical sensor outputs.
BOILER_OBSERVATIONS = {
    BOILER_RETURN_K: "HNHT.CondensingBoilerSystem.WMZ331.heatMeter_Physical.T_Return.T",
    BOILER_VOLUME_FLOW_M3_S: "HNHT.CondensingBoilerSystem.WMZ331.heatMeter_Physical.volumeFlowRate.V_flow",
    "diagnostic_CB_feed_temperature_K": "HNHT.CondensingBoilerSystem.temperature.T",
    "diagnostic_CB_selected_on": "HNHT.CondensingBoilerSystem.selectControlMode.bSetStatusOn",
    "diagnostic_CB_selected_setpoint_C": "HNHT.CondensingBoilerSystem.selectSetPoint.fSetPoint",
    "diagnostic_CB_nested_selected_on": "HNHT.CondensingBoilerSystem.CondensingBoiler.selectControlMode.bSetStatusOn",
    "diagnostic_CB_nested_selected_setpoint_C": "HNHT.CondensingBoilerSystem.CondensingBoiler.selectSetPoint.fSetPoint",
    "diagnostic_CB_physical_on": "HNHT.CondensingBoilerSystem.CondensingBoiler.bStatusOn",
}


def validate_boiler_dispatch_mode(mode: str) -> None:
    if mode not in BOILER_DISPATCH_MODES:
        raise ValueError(f"boiler_dispatch_mode must be one of {BOILER_DISPATCH_MODES}, got {mode!r}")


def boiler_temperature(
    requested_power_kw: float,
    baseline_c: float,
    observation: Mapping[str, float],
) -> dict:
    """Return a bounded temperature and diagnostic reason, never a delivered-power promise."""
    result = {
        "requested_power_kw": requested_power_kw,
        "return_temperature_c": None,
        "volume_flow_m3_h": None,
        "inverse_temperature_c": None,
        "mapped_temperature_c": baseline_c,
        "status": "fallback",
        "reason": "missing_or_invalid_input",
    }
    try:
        return_k = float(observation[BOILER_RETURN_K])
        flow_m3_s = float(observation[BOILER_VOLUME_FLOW_M3_S])
        power_kw = float(requested_power_kw)
    except (KeyError, TypeError, ValueError):
        return result
    if not all(np.isfinite(v) for v in (return_k, flow_m3_s, power_kw)):
        result["reason"] = "non_finite_input"
        return result
    result.update(return_temperature_c=return_k - 273.15, volume_flow_m3_h=flow_m3_s * 3600)
    if not 273.15 <= return_k <= 353.15 or power_kw < 0:
        result["reason"] = "outside_physical_input_range"
        return result
    if flow_m3_s * 3600 < MIN_BOILER_FLOW_M3_H:
        result["reason"] = "reverse_zero_or_low_flow"
        return result
    inverse = return_k - 273.15 + 3600 * power_kw / (VOLUMETRIC_HEAT_CAPACITY_KJ_M3_K * flow_m3_s * 3600)
    if not np.isfinite(inverse):
        result["reason"] = "non_finite_inverse"
        return result
    status = "lower_bound_clipped" if inverse < baseline_c else "upper_bound_clipped" if inverse > 82 else "normal"
    result.update(
        inverse_temperature_c=inverse,
        mapped_temperature_c=float(np.clip(inverse, baseline_c, MAX_BOILER_SETPOINT_C)),
        status=status,
        reason="",
    )
    return result
