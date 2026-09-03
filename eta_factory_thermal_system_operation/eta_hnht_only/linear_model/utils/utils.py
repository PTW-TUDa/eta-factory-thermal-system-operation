from datetime import timedelta

import numpy as np
import pandas as pd


def generate_variable_time_array(
    start_time,
    prediction_duration,
    sampling_time,
    number_timesteps_per_timedelta,
    time_delta_minutes,
):
    """
    Create a time_array which lasts from start_time to end_time. In the beginning it has a high resolution
    decreasing towards the end time. The time_steps are defined in time_delta_minutesteps and
    switch after time_delta_hours hours.

    Input:
    start_time: start time of array
    end_time: end time of array
    time_delta_hours: array with hours after which the time step of the array changes
    time_delta_minutesteps: stepsize for the different intervals

    Output:
    Series with seconds relative to the starting point, starting with 0
    """

    # Catch errors:
    if len(time_delta_minutes) != len(number_timesteps_per_timedelta):
        raise ValueError("time_delta_minutes and number_timesteps_per_timedelta must have equal lengths.")
    if any(step % 5 != 0 for step in time_delta_minutes):
        raise ValueError("All time-step durations must be divisible by 5 minutes.")
    if not np.isclose(
        sum(
            step_minutes * number_steps
            for step_minutes, number_steps in zip(
                time_delta_minutes,
                number_timesteps_per_timedelta,
                strict=True,
            )
        ),
        prediction_duration / 60,
    ):
        raise ValueError("Configured time is not equal to the prediction_horizon.")

    time_array = [start_time]
    current_time = start_time

    for step_minutes, n_steps in zip(time_delta_minutes, number_timesteps_per_timedelta, strict=True):
        for _ in range(n_steps):
            current_time += timedelta(minutes=step_minutes)
            time_array.append(current_time)

    return pd.DatetimeIndex(time_array)


def datetime_index_to_seconds(idx: pd.DatetimeIndex) -> pd.Series:
    """
    Convert a series of datetime objects seconds starting with 0.
    The first value of the datetime series is used as the starting point 0.
    All next values are referenced in seconds to this starting point.
    The datetime objects should be monotonically increasing to yield useful results.

    Input:
    idx: Array of datetime objects

    Output:
    Series with seconds relative to the starting point, starting with 0
    """
    index = (np.array(pd.to_datetime(idx).astype("int64") / 10**9) - pd.to_datetime(idx)[0].timestamp()).astype("int64")

    return np.array(index)


def aggregate_to_variable_time_grid(ts_data: pd.DataFrame, target_seconds: list[int]) -> pd.DataFrame:
    """Aggregate time-series data to a variable grid using interval means.

    The value at each target time is the mean over the interval since the
    previous target time, i.e. ``(target[i - 1], target[i]]``. The first target
    time retains the value at that exact time.
    """
    target = np.asarray(target_seconds, dtype=np.int64)
    if target.ndim != 1 or target.size == 0 or np.any(np.diff(target) <= 0):
        raise ValueError("target_seconds must be a non-empty, strictly increasing sequence.")

    source = ts_data.sort_index()
    source_seconds = source.index.to_numpy(dtype=np.int64)
    group_ids = np.searchsorted(target, source_seconds, side="left")
    inside_horizon = (source_seconds >= target[0]) & (group_ids < target.size)

    aggregated = source.loc[inside_horizon].groupby(group_ids[inside_horizon]).mean()
    aggregated = aggregated.reindex(range(target.size))
    if aggregated.isna().any(axis=None):
        missing_times = target[aggregated.isna().any(axis=1)].tolist()
        raise ValueError(f"No complete source data available for target times {missing_times}.")

    aggregated.index = target
    return aggregated
