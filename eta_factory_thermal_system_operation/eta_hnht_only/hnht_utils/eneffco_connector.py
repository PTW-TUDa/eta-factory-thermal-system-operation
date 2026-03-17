from __future__ import annotations

import datetime
import logging
from getpass import getpass
from pathlib import Path

import pandas as pd
from eta_nexus.connections.eneffco_connection import EneffcoConnection

logger = logging.getLogger(__name__)


def get_eneffco_data(
    datapoints: list[str],
    from_time: str,
    to_time: str | None = None,
    interval: int | None = 60,
    save_path: str | None = None,
) -> pd.DataFrame:
    """
    Fetch energy efficiency data.

    Args:
    datapoints (list): List of datapoint identifiers.
    from_time (str): Start date and time in ISO 8601 format ("YYYY-MM-DD HH:MM:SS").
    to_time (str): End date and time in ISO 8601 format ("YYYY-MM-DD HH:MM:SS"). If not specified, current time is used.
    interval (int): Time interval in seconds (default is 60).
    save_path (str, optional): Path to save the fetched data as a CSV file.

    Returns:
    DataFrame: Energy data fetched for the given datapoints within the specified interval.
    """
    # Check if datapoints is a list containing strings
    if not isinstance(datapoints, list) or not all(isinstance(item, str) for item in datapoints):
        raise ValueError("datapoints must be a list of strings")

    # get datetime
    from_datetime = datetime.datetime.fromisoformat(from_time)

    # Set to_time to current time if not specified
    to_datetime = datetime.datetime.fromisoformat(to_time) if to_time else datetime.now()

    if from_datetime >= to_datetime:
        raise ValueError("from_time must be before to_time")

    # Prompt for username and password
    logger.log(logging.INFO, msg="EnEffCo Login required. Please enter your credentials:")
    username = input("Enter your username: ")
    password = getpass("Enter your password: ")

    # Create the connection object
    connection = EneffcoConnection.from_ids(
        datapoints,
        url="https://eta-eneffco.ptw.maschinenbau.tu-darmstadt.de/",
        usr=username,
        pwd=password,
        api_token="",
    )

    try:
        # Read series data within the specified time interval
        data = connection.read_series(from_datetime, to_datetime, interval=interval)
    except ValueError as e:
        raise ValueError("No connection possible at the moment.") from e

    # Save to CSV if save_path is provided and valid
    if save_path:
        dir_path = Path(save_path).parent
        if str(dir_path) == "" or dir_path.is_dir():
            data.to_csv(save_path)
        else:
            raise ValueError("The directory specified in save_path does not exist")

    return data
