from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import matplotlib.dates as mdates
import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.data.plot_training_data import plot_dataframe

TZ = "Europe/Berlin"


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


def rebuild_datetime_index(
    df: pd.DataFrame,
    start_time: str = "01.01.2000",
    time_format: str = "%d.%m.%Y",
) -> pd.DataFrame:
    out = df.copy()

    start = pd.to_datetime(start_time, format=time_format)

    freq = pd.infer_freq(out.index)
    if freq is None:
        freq = out.index[1] - out.index[0]

    new_index = pd.date_range(
        start=start,
        periods=len(out),
        freq=freq,
    )

    if out.index.tz is not None:
        new_index = new_index.tz_localize(out.index.tz)

    out.index = new_index
    out.index.name = df.index.name

    return out


def save_as_utc_csv(df: pd.DataFrame, save_path: Path) -> None:
    out_df = df.copy()
    out_df.index = pd.to_datetime(out_df.index, utc=True).tz_convert("UTC")
    out_df.index.name = "Time (UTC)"
    out_df.index = out_df.index.tz_localize(None).strftime("%Y-%m-%d %H:%M:%S")
    out_df.to_csv(path_or_buf=save_path, sep=";", decimal=",")


def main() -> None:
    """
    Generate a "live scenario" timeseries dataset and plot from an existing ETAFactory HNHT scenario CSV.
    This function performs the following steps:
    1. Loads a timeseries CSV file (expected to be readable by `load_timeseries`) containing
        ETAFactory HNHT scenario data.
    2. Selects four specific single-day time ranges from the loaded data:
        - 30.08.2024 00:00:00 to 30.08.2024 23:59:00 (production day)
        - 05.09.2024 00:00:00 to 05.09.2024 23:59:00 (production day)
        - 14.09.2024 00:00:00 to 14.09.2024 23:59:00 (production day)
        - 29.09.2024 00:00:00 to 29.09.2024 23:59:00 (sunday)
    3. Rebuilds the datetime index of the concatenated selection so that the new series starts
        at 01.01.2026 (preserving the original relative spacing between timestamps).
    4. Produces and saves a plot of the resulting dataframe (PDF)
    5. Saves the processed dataframe to a CSV file in UTC.
    Files:
    - Reads: eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData.csv
    - Writes: eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData_LiveScenario.csv
    - Writes: eta_factory_thermal_system_operation/eta_hnht_only/data/plots/live_scenario_data.pdf
    Returns:
         None
    Notes:
    - The function relies on helper utilities: `load_timeseries`, `select_timeranges`,
      `rebuild_datetime_index`, `plot_dataframe`, and `save_as_utc_csv`.
    - The exact expected format of the input CSV (column names / index) should be compatible
      with `load_timeseries`.


    """

    base_dir = Path.cwd()
    file_path = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData.csv"
    save_path = (
        base_dir
        / "eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData_LiveScenario.csv"
    )
    save_path_plot = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/plots/live_scenario_data.pdf"

    df = load_timeseries(file_path)

    ranges = [
        TimeRange("30.08.2024 00:00:00", "30.08.2024 23:59:00"),
        TimeRange("05.09.2024 00:00:00", "05.09.2024 23:59:00"),
        TimeRange("14.09.2024 00:00:00", "14.09.2024 23:59:00"),
        TimeRange("29.09.2024 00:00:00", "29.09.2024 23:59:00"),
    ]

    df_selected = select_timeranges(df, ranges)
    df_selected = rebuild_datetime_index(df_selected, start_time="01.01.2026")

    plot_dataframe(
        df=df_selected,
        save_path=save_path_plot,
        x_locator=mdates.HourLocator(interval=6),
        x_formatter=mdates.DateFormatter("%Y-%m-%d %H:%M"),
        title_suffix="Aus",
    )

    save_as_utc_csv(df_selected, save_path)


if __name__ == "__main__":
    main()
