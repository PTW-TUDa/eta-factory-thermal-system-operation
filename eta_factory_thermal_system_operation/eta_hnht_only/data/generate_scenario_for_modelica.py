from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass
class TimeRange:
    start: str
    end: str


def load_timeseries(file_path: Path) -> pd.DataFrame:
    return pd.read_csv(
        file_path,
        sep=";",
        decimal=",",
        parse_dates=["Time (UTC)"],
        index_col="Time (UTC)",
    )


def select_timeranges(
    df: pd.DataFrame,
    ranges: Iterable[TimeRange],
    time_format: str = "%d.%m.%Y %H:%M:%S",
) -> pd.DataFrame:
    parts = []

    for r in ranges:
        start = pd.to_datetime(r.start, format=time_format)
        end = pd.to_datetime(r.end, format=time_format)

        # match dataframe timezone if present
        if df.index.tz is not None:
            start = start.tz_localize(df.index.tz)
            end = end.tz_localize(df.index.tz)

        parts.append(df.loc[start:end])  # end included

    return pd.concat(parts).sort_index()


def save_csv(df: pd.DataFrame, save_path: Path) -> None:
    df.to_csv(
        path_or_buf=save_path,
        sep=",",
        decimal=".",
        index=True,
        header=False,  # no column names
    )


def main() -> None:
    """
    This script allows the conversion of a scenario data to a format where it can be imported with a CombiTimeTable in
    Modelica.
    """

    base_dir = Path.cwd()
    file_path = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData.csv"
    save_path = (
        base_dir
        / "eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData_ModelicaScenario.csv"
    )

    df = load_timeseries(file_path)

    ranges = [
        TimeRange("10.01.2025 00:01:00", "01.03.2025 23:59:00"),
    ]

    # select time range
    df_selected = select_timeranges(df, ranges)

    df_out = df_selected[
        [
            "bproductionmodeactivated",
            "bheatingmodeactivated",
            "t_amb",
            "static_heating_volume_flow",
            "static_heating_thermal_load",
            "central_machine_heating_volume_flow",
            "central_machine_heating_thermal_load",
            "hex1_volume_flow_hnht",
            "hex1_thermal_load",
        ]
    ]

    df_out = df_out.reset_index(drop=True)

    save_csv(df_out, save_path)


if __name__ == "__main__":
    main()
