from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


class DynamicObject:
    """Read time-dependent values from an xlsx sheet or static input."""

    def __init__(self, filename: str | float, sheet_name: str, signal_name: str | None = None):
        if isinstance(filename, str):
            self.dynamic = True
            suffix = Path(filename).suffix.lower()
            if suffix == ".csv":
                df = self._load_csv_values(filename=filename, signal_name=signal_name)
            else:
                df = self._load_excel_values(filename=filename, sheet_name=sheet_name)
        else:
            self.dynamic = False
            df = pd.DataFrame({"value": [float(filename)], "seconds": [0]})
            df["datetime"] = pd.to_datetime(["1900-01-01 00:00:00"])
        df = df.set_index("seconds", drop=True)
        self.df = df

    def is_dynamic(self) -> bool:
        return self.dynamic

    def get_values(self, start_time: float, end_time: float) -> pd.DataFrame:
        if self.dynamic:
            return self.df[
                np.logical_and(
                    self.df.index.get_level_values(0) >= start_time,
                    self.df.index.get_level_values(0) < end_time,
                )
            ]
        return self.df

    @staticmethod
    def _load_excel_values(filename: str, sheet_name: str) -> pd.DataFrame:
        df = pd.read_excel(filename, sheet_name=sheet_name)
        df["combined"] = df["date"].astype(str) + " " + df["start_time"].astype(str)
        df["datetime"] = pd.to_datetime(df["combined"], format="%Y-%m-%d %H:%M:%S")
        return df.drop(["date", "start_time", "end_time", "combined"], axis=1)

    @staticmethod
    def _load_csv_values(filename: str, signal_name: str | None) -> pd.DataFrame:
        if not signal_name:
            raise ValueError("CSV forecast input requires a signal_name.")

        required_columns = ["Time (UTC)", signal_name]
        try:
            df_raw = pd.read_csv(filename, sep=";", decimal=",", usecols=required_columns)
        except ValueError as exc:
            columns = pd.read_csv(filename, sep=";", decimal=",", nrows=0).columns
            if "Time (UTC)" not in columns:
                raise ValueError("CSV forecast input is missing required 'Time (UTC)' column.") from exc
            if signal_name not in columns:
                raise ValueError(f"CSV forecast input is missing signal column: {signal_name}") from exc
            raise

        datetimes = pd.to_datetime(df_raw["Time (UTC)"], errors="coerce")
        valid_mask = datetimes.notna()
        if not valid_mask.any():
            raise ValueError("CSV forecast input does not contain valid timestamps in 'Time (UTC)'.")

        datetimes = datetimes.loc[valid_mask].reset_index(drop=True)
        values = pd.to_numeric(df_raw.loc[valid_mask, signal_name], errors="coerce").fillna(0.0).reset_index(drop=True)
        seconds = (datetimes - datetimes.iloc[0]).dt.total_seconds()

        return pd.DataFrame({"seconds": seconds, "value": values, "datetime": datetimes})
