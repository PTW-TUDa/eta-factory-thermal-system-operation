import logging
import math

import numpy as np

logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3600
FROM_JOULE_TO_KWH = 1 / 3.6e6
MIN_THERMAL_ENERGY_KWH = 1e-6


def sim2real_mbe(simulation: np.array, real: np.array) -> float:
    """
    Calculates the mean bias error (MBE) of a simulated and real series.

    Parameters:
        simulation (np.ndarray): Array of simulation values (prediction).
        real (np.array): Array of real values (reference).

    Returns:
        float: MBE in Kelvin.
    """
    if simulation.shape != real.shape:
        raise ValueError("simulation and real must have the same shape")

    return np.mean(real - simulation)


def sim2real_nmbe(simulation: np.array, real: np.array) -> float:
    """
    Calculates the normalized mean bias error (NMBE) of a simulated and real series.

    Parameters:
        simulation (np.darray): Array of simulation values (prediction).
        real (np.array): Array of real values (reference).

    Returns:
        float: NMBE in percentage.
    """
    if simulation.shape != real.shape:
        raise ValueError("simulation and real must have the same shape")

    mbe = sim2real_mbe(simulation, real)
    mean_real = np.mean(real)
    if not np.isfinite(mean_real) or np.isclose(mean_real, 0.0):
        return np.nan

    return mbe / mean_real * 100


def sim2real_rmse(simulation: np.array, real: np.array) -> float:
    """
    Calculates the root mean square error (RMSE) of a simulated and real series.

    This function can also be used for a multi-dimensional array e.g. for multiple sensors within one storage.

    Parameters:
        simulation (np.ndarray): Array of simulation values (prediction).
        real (np.array): Array of real values (reference).

    Returns:
        float: RMSE in Kelvin.
    """
    if simulation.shape != real.shape:
        raise ValueError("simulation and real must have the same shape")

    error = real - simulation

    return np.sqrt(np.mean(error**2))


def sim2real_cvrmse(simulation: np.array, real: np.array) -> float:
    """
    Calculates the coefficient of variances of root mean square error (CVRMSE) of a simulated and real series.

    Parameters:
    simulation (np.ndarray): Array of simulation values (prediction).
    real (np.array): Array of real values (reference).

    Returns:
        float: CVRMSE in percentage.
    """
    if simulation.shape != real.shape:
        raise ValueError("simulation and real must have the same shape")

    rmse = sim2real_rmse(simulation, real)
    mean_real = np.mean(real)
    if not np.isfinite(mean_real) or np.isclose(mean_real, 0.0):
        return np.nan

    return rmse / mean_real * 100


def sim2real_percentage_relative_error(simulation: float, real: float) -> float:
    """
    Calculates the percentage relative error between a simulated and real value.

    Parameters:
        simulation (float): Simulated value.
        real (float): Real value.

    Returns:
        float: relative error between simulated and real value.
    """
    if real == 0:
        return float("inf")

    return (simulation - real) / real * 100


def calculate_total_energy_consumption(power: np.array, sampling_time: float) -> float:
    """
    Converts a series from kW  to kWh.
    This function can also

    Parameters:
        power (np.array): Array of power values in kW.

    Returns:
        float: Total energy consumption in kWh.
    """
    sampling_time_in_hours = sampling_time / SECONDS_PER_HOUR

    return (power * sampling_time_in_hours).sum()


def costs_of_thermal_energy(
    costs: float, thermal_energy_produced: float, *, min_thermal_energy_kwh: float = MIN_THERMAL_ENERGY_KWH
) -> float:
    """
    This metric calculates the relative energy costs, which defines the relationship between overall energy costs and
    thermal energy produced within the supply system.

    Parameters:
        costs (float): Energy costs and other costs in € (costs are positive, remuneration is negative).
        thermal_energy_produced (float): Thermal energy produced in kWh.
        min_thermal_energy_kwh (float): Production at or below this threshold is treated as zero.

    Returns:
        float: Costs per thermal energy produced in €/kWh, or NaN for unavailable production.

    """
    if not math.isfinite(min_thermal_energy_kwh) or min_thermal_energy_kwh < 0:
        raise ValueError("min_thermal_energy_kwh must be finite and nonnegative.")
    if not math.isfinite(thermal_energy_produced) or thermal_energy_produced <= min_thermal_energy_kwh:
        return float("nan")

    return costs / thermal_energy_produced


def calc_stored_thermal_energy(
    storage_volume: float, start_temperatures: list, end_temperatures: list, specific_heat_capacity: float = 4190
) -> float:
    """
    This function calculates the stored energy within a thermal storage. A linear temperature sensor
    distribution is assumed. Therefore, the error may be significant in the event of large temperature stratification
    and an insufficient quantity of sensors.

    Parameters:
        storage_volume (float): Storage volume in kg.
        temperatures (list): Temperatures in consistent units, e.g.°C or Kelvin.
        specific_heat_capacity (float): Specific heat capacity of fluid in J/(kg*K).

    Returns:
        float: Thermal energy stored in kWh.
    """

    assert len(start_temperatures) == len(end_temperatures), "Temperature arrays must have the same shape."

    mean_temperature_difference = np.mean(np.array(end_temperatures) - np.array(start_temperatures))
    # positive if energy is stored

    return storage_volume * specific_heat_capacity * mean_temperature_difference * FROM_JOULE_TO_KWH


def calcuate_energy_costs(energy_balance: np.array, energy_tariff: np.array, sampling_time: float) -> float:
    """
    Calculates energy costs for the episode.

    Parameters:
        energy_balance (np.array): Energy balance in kW (energy consumption is positive, energy generation is negative).
        energy_tariff (np.array): Energy costs in €/kWh.
        sampling_time (float): Sampling time in seconds.

    Returns:
        float: Energy costs in € (costs are positive, remuneration is negative).
    """
    sampling_time_in_hours = sampling_time / SECONDS_PER_HOUR

    return (energy_balance * sampling_time_in_hours * energy_tariff).sum()


def calculate_operational_costs(bstatuson: np.array, maintenance_price_per_hour: float, sampling_time: float) -> float:
    """
    Calculates the operational costs for the episode.

    Parameters:
        bstatuson (np.array): Boolean array of the control signal 1/0.
        maintenance_price_per_hour (float): Maintenance costs in €/hour.
        sampling_time (float): Sampling time in seconds.

    Returns:
        float: Operational costs in € (costs are positive).
    """
    if not np.all((bstatuson == 0) | (bstatuson == 1)):
        raise ValueError("bStatusOn must be a boolean array of 1 and 0.")

    sampling_time_in_hours = sampling_time / SECONDS_PER_HOUR
    return (bstatuson * maintenance_price_per_hour * sampling_time_in_hours).sum()


def abs_temperature_error_heating_network(temperature: float, target_temperature: float) -> float:
    """
    Returns the deviation of the temperature from the target temperature only if the temperature is below the target for
    heating networks.

    Parameters:
        temperature (np.ndarray): Actual temperature values.
        target_temperature (float): Target temperature.

    Returns:
        float: Absolute error of temperature compared to target temperature in Kelvin.
    """
    return -min(0, temperature - target_temperature)


def abs_temperature_error_cooling_network(temperature: float, target_temperature: float) -> float:
    """
    Returns the deviation of the temperature from the target temperature only if the temperature is above the target for
    cooling networks.

    Parameters:
        temperature (np.ndarray): Actual temperature values.
        target_temperature (float): Target temperature.

    Returns:
        float: Absolutre error of temperature compared to target temperature in Kelvin.
    """
    return max(0, temperature - target_temperature)


def rmse_heating_network(temperature: np.array, target_temperature: np.array) -> float:
    """
    Calculates the root mean square error (RMSE) only for temperature below the target temperature of a series.

    Parameters:
        temperature (np.ndarray): Array of actual temperature.
        target_temperatre (np.array): Array of target temperatures.

    Returns:
        float: RMSE in Kelvin.
    """
    error = np.minimum(0, temperature - target_temperature)

    return np.sqrt(np.mean(error**2))


def rmse_cooling_network(temperature: np.array, target_temperature: np.array) -> float:
    """
    Calculates the root mean square error (RMSE) only for temperature above the target temperature of a series.

    Parameters:
        temperature (np.ndarray): Array of actual temperature.
        target_temperatre (np.array): Array of target temperatures.

    Returns:
        float: RMSE in Kelvin.
    """
    error = np.maximum(0, temperature - target_temperature)

    return np.sqrt(np.mean(error**2))


def count_switch_on(bstatuson: np.array) -> int:
    """
    Counts the number of times the signal indicates a transition from off to on.

    Parameters:
        bstatuson (np.array): Boolean array of the control signal.

    Returns:
        int: Number of transitions from off to on.
    """
    bstatuson_binary = (bstatuson > 0.1).astype(int)  # convert to a binary signal
    diffs = np.diff(bstatuson_binary)  # calculate the differences
    n_switch_on = np.sum(diffs == 1)  # count the number of rising edges

    return int(n_switch_on)


def count_switch_off(bstatuson: np.array) -> int:
    """
    Counts the number of times the signal indicates a transition from on to off.

    Parameters:
        bstatuson (np.array): Boolean array of the control signal.

    Returns:
        int: Number of transitions from off to on.
    """
    bstatuson_binary = (bstatuson > 0.1).astype(int)  # convert to a binary signal
    diffs = np.diff(bstatuson_binary)  # calculate the differences
    n_switch_on = np.sum(diffs == -1)  # count the number of falling edges

    return int(n_switch_on)


def mean_runtime(bstatuson: np.ndarray, sampling_time: float) -> float:
    """
    Calculates the mean runtime of fully observed on-periods.
    The function excludes periods, where the system was on at episode start or is still on at episode end.

    Parameters:
        bstatuson (np.ndarray): Boolean array of the control signal 1/0.
        sampling_time (float): Sampling time in seconds.

    Returns:
        float: Mean runtime in hours. Returns NaN if no complete runtime can be calculated.
    """
    runtimes = []
    i = 0
    n = len(bstatuson)

    while i < n:
        if bstatuson[i] > 0.1:
            start_idx = i
            while i < n and bstatuson[i] > 0.1:
                i += 1
            end_idx = i

            if start_idx > 0 and end_idx < n:
                runtimes.append((end_idx - start_idx) * sampling_time / SECONDS_PER_HOUR)
        else:
            i += 1

    if len(runtimes) == 0:
        return float("nan")

    return float(np.mean(runtimes))


def check_runtime_violation(bstatuson: np.array, min_runtime_in_hours: float, sampling_time: float) -> int:
    """
    Checks how many times the system violates the minimum required runtime.

    Parameters:
        bstatuson (np.array): Array of 0/1 values indicating system on/off.
        min_runtime_in_hours (float): Minimum required runtime in hours.
        sampling_time (float): Sampling time in seconds.

    Returns:
        int: Number of runtime violations (on-periods shorter than required).
    """
    n_runtime_violation = 0
    i = 0
    min_runtime_steps = math.ceil(min_runtime_in_hours * SECONDS_PER_HOUR / sampling_time)

    while i < len(bstatuson):
        if bstatuson[i] > 0.1:  # system turns on
            start_idx = i
            while i < len(bstatuson) and bstatuson[i] > 0.1:
                i += 1
            on_duration = i - start_idx
            if on_duration < min_runtime_steps:
                n_runtime_violation += 1
        else:
            i += 1

    return n_runtime_violation
