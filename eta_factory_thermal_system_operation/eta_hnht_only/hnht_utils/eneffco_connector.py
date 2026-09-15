from __future__ import annotations

import datetime
import logging
from contextlib import nullcontext
from getpass import getpass
from pathlib import Path

import pandas as pd
from eta_nexus.connections.eneffco_connection import EneffcoConnection

logger = logging.getLogger(__name__)


def _read_eneffco_request(
    datapoints: list[str],
    from_datetime: datetime.datetime,
    to_datetime: datetime.datetime,
    interval: int | None,
    username: str,
    password: str,
    use_cache: bool,
) -> pd.DataFrame:
    """Execute one EnEffCo request for one signal batch and time window."""
    connection = EneffcoConnection.from_ids(
        datapoints,
        url="https://eta-eneffco.ptw.maschinenbau.tu-darmstadt.de/",
        usr=username,
        pwd=password,
    )
    try:
        cache_context = nullcontext() if use_cache else connection._session.cache_disabled()
        with cache_context:
            # Load the code-to-ID table once before read_series starts one
            # worker per datapoint. This avoids concurrent metadata requests.
            connection.id_from_code(datapoints[0])
            return connection.read_series(from_datetime, to_datetime, interval=interval)
    except ValueError as error:
        raise ValueError("No connection possible at the moment.") from error


def get_eneffco_data(
    datapoints: list[str],
    from_time: str,
    to_time: str | None = None,
    interval: int | None = 60,
    save_path: str | None = None,
    *,
    username: str | None = None,
    password: str | None = None,
    use_cache: bool = True,
    signal_batch_size: int | None = None,
    time_chunk_days: int | None = None,
) -> pd.DataFrame:
    """
    Fetch energy efficiency data.

    Args:
    datapoints (list): List of datapoint identifiers.
    from_time (str): Start date and time in ISO 8601 format ("YYYY-MM-DD HH:MM:SS").
    to_time (str): End date and time in ISO 8601 format ("YYYY-MM-DD HH:MM:SS"). If not specified, current time is used.
    interval (int): Time interval in seconds (default is 60).
    save_path (str, optional): Path to save the fetched data as a CSV file.
    username/password: Optional credentials. Missing values are requested interactively.
    use_cache: Whether to use the shared requests cache.
    signal_batch_size: Maximum signals per sequential request. None requests all signals together.
    time_chunk_days: Maximum days per sequential request. None requests the complete interval.

    Returns:
    DataFrame: Energy data fetched for the given datapoints within the specified interval.
    """
    # Check if datapoints is a list containing strings
    if not isinstance(datapoints, list) or not datapoints or not all(isinstance(item, str) for item in datapoints):
        raise ValueError("datapoints must be a non-empty list of strings")

    if signal_batch_size is not None and signal_batch_size <= 0:
        raise ValueError("signal_batch_size must be positive or None")
    if time_chunk_days is not None and time_chunk_days <= 0:
        raise ValueError("time_chunk_days must be positive or None")

    # get datetime
    from_datetime = datetime.datetime.fromisoformat(from_time)

    # Set to_time to current time if not specified
    to_datetime = datetime.datetime.fromisoformat(to_time) if to_time else datetime.now()

    if from_datetime >= to_datetime:
        raise ValueError("from_time must be before to_time")

    # Prompt only for credentials that were not supplied by the caller.
    if username is None or password is None:
        logger.info("EnEffCo Login required. Please enter your credentials:")
    username = input("Enter your username: ") if username is None else username
    password = getpass("Enter your password: ") if password is None else password

    batch_size = signal_batch_size or len(datapoints)
    signal_batches = [datapoints[start : start + batch_size] for start in range(0, len(datapoints), batch_size)]
    time_windows: list[tuple[datetime.datetime, datetime.datetime]] = []
    window_start = from_datetime
    while window_start < to_datetime:
        window_end = (
            to_datetime
            if time_chunk_days is None
            else min(window_start + datetime.timedelta(days=time_chunk_days), to_datetime)
        )
        time_windows.append((window_start, window_end))
        window_start = window_end

    request_count = len(signal_batches) * len(time_windows)
    request_number = 0
    window_frames: list[pd.DataFrame] = []
    for window_start, window_end in time_windows:
        batch_frames: list[pd.DataFrame] = []
        for signal_batch in signal_batches:
            request_number += 1
            if request_count > 1:
                logger.info(
                    "EnEffCo request %s/%s: %s signals, %s to %s.",
                    request_number,
                    request_count,
                    len(signal_batch),
                    window_start,
                    window_end,
                )
            batch_frames.append(
                _read_eneffco_request(
                    signal_batch,
                    window_start,
                    window_end,
                    interval,
                    username,
                    password,
                    use_cache,
                )
            )
        window_frames.append(pd.concat(batch_frames, axis=1, sort=False))

    data = pd.concat(window_frames, axis=0, sort=False)
    data = data.loc[~data.index.duplicated(keep="first")].sort_index()

    # Save to CSV if save_path is provided and valid
    if save_path:
        dir_path = Path(save_path).parent
        if str(dir_path) == "" or dir_path.is_dir():
            data.to_csv(save_path)
        else:
            raise ValueError("The directory specified in save_path does not exist")

    return data
