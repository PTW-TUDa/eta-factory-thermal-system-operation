from datetime import timedelta

import numpy as np
import pandas as pd


def generate_variable_time_array(start_time, prediction_duration, time_delta_hours, time_delta_minutesteps):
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
    current_time = start_time
    time_array = []

    while current_time < start_time + timedelta(seconds=prediction_duration):
        time_array.append(current_time)

        if current_time < start_time + timedelta(hours=time_delta_hours[0]):
            step = timedelta(minutes=time_delta_minutesteps[0])
        elif current_time < start_time + timedelta(hours=time_delta_hours[1]):
            step = timedelta(minutes=time_delta_minutesteps[1])
        else:
            step = timedelta(minutes=time_delta_minutesteps[2])

        current_time += step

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
