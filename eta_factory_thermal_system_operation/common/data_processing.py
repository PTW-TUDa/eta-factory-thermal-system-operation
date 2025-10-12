from __future__ import annotations

import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def apply_threshold_to_column(
    df: pd.DataFrame, column_names: list[str] | str, lower_threshold=None, upper_threshold=None
):
    """
    Sets values in the specified columns to NaN if they are outside the given thresholds.
    Prints a summary of the number and percentage of outliers per column.

    Parameters:
        df (pd.DataFrame): The DataFrame containing the columns to modify.
        column_names (list[str]): List of column names to apply the thresholds.
        lower_threshold (float, optional): The lower bound. Values below this will be set to NaN.
        upper_threshold (float, optional): The upper bound. Values above this will be set to NaN.

    Returns:
        pd.DataFrame: The modified DataFrame.
    """
    if isinstance(column_names, str):
        column_names = [column_names]

    for column_name in column_names:
        if column_name not in df.columns:
            logger.warning("Column '%s' not found in DataFrame. Skipping.", column_name)
            continue

        lower_outliers = (
            df[column_name] < lower_threshold if lower_threshold is not None else pd.Series(False, index=df.index)
        )
        upper_outliers = (
            df[column_name] > upper_threshold if upper_threshold is not None else pd.Series(False, index=df.index)
        )

        outliers = lower_outliers | upper_outliers
        num_outliers = outliers.sum()

        # Apply thresholds
        df.loc[outliers, column_name] = np.nan

        # Summary
        percentage = (num_outliers / len(df) * 100) if len(df) > 0 else 0
        logger.info("Column '%s': %d outliers (%.2f%%)", column_name, num_outliers, percentage)

    return df


def replace_nan(df: pd.DataFrame, column_name: str | list[str], method="ffill"):
    """
    Replaces all NaN values in the specified columns using the given method.
    Prints a summary of the number and percentage of replaced NaN values.

    Parameters:
        df (pd.DataFrame): The DataFrame where NaN values will be replaced.
        column_name (str | list[str]): The column(s) in which NaN values will be replaced.
        method (str): The method to use for replacing NaN values. Options are 'ffill', 'bfill', or 'zero'.

    Returns:
        pd.DataFrame: The modified DataFrame with NaN values replaced according to the specified method.
    """
    # Ensure column_name is always a list
    if isinstance(column_name, str):
        column_name = [column_name]  # Convert a single column name to a list

    for col in column_name:
        # Count total NaN values before replacement
        total_values = len(df[col])
        total_nan = df[col].isna().sum()
        percentage_nan = (total_nan / total_values) * 100

        # Replace NaN values using the specified method
        if method == "ffill":
            df[col] = df[col].ffill()
        elif method == "bfill":
            df[col] = df[col].bfill()
        elif method == "zero":
            df[col] = df[col].fillna(0)
        else:
            raise ValueError(f"Unsupported method '{method}' specified. Supported methods: 'ffill', 'bfill', 'zero'.")

        # summary
        logger.info("In %s, replaced %d NaN values (%.2f%%).", col, total_nan, percentage_nan)

    return df
