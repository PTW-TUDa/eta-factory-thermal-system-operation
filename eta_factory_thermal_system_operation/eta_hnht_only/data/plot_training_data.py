from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd


def load_timeseries(file_path: Path) -> pd.DataFrame:
    return pd.read_csv(
        file_path,
        sep=";",
        decimal=",",
        parse_dates=["Time (UTC)"],
        index_col="Time (UTC)",
    )


def ensure_iterable_axes(axes):
    try:
        iter(axes)
    except TypeError:
        axes = [axes]
    return axes


def plot_dataframe(
    df: pd.DataFrame,
    save_path: Path,
    x_locator,
    x_formatter,
    xlabel: str = "Time",
    title_suffix: str = "",
) -> None:
    num_columns = len(df.columns)
    fig, axes = plt.subplots(
        nrows=num_columns,
        ncols=1,
        figsize=(12, num_columns * 3),
        sharex=True,
    )

    axes = ensure_iterable_axes(axes)

    for ax, column in zip(axes, df.columns, strict=False):
        ax.plot(df.index, df[column], linewidth=0.5)
        ax.set_ylabel(column, fontsize=12)
        ax.set_title(f"{column}{title_suffix}", fontsize=14)
        ax.grid(True)

    axes[-1].set_xlabel(xlabel, fontsize=14)
    axes[-1].xaxis.set_major_locator(x_locator)
    axes[-1].xaxis.set_major_formatter(x_formatter)
    plt.setp(axes[-1].get_xticklabels(), rotation=-30, ha="left")

    plt.tight_layout()
    plt.savefig(save_path)
    plt.close(fig)


def select_last_days(df: pd.DataFrame, days: int) -> pd.DataFrame:
    return df.loc[df.index >= df.index[-1] - pd.Timedelta(days=days)]


def main() -> None:
    base_dir = Path.cwd()

    file_path = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData.csv"
    save_path = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/plots/training_data.pdf"
    save_path_3days = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/plots/training_data_3days.pdf"

    dataframe = load_timeseries(file_path)

    plot_dataframe(
        df=dataframe,
        save_path=save_path,
        x_locator=mdates.HourLocator(interval=24 * 14),
        x_formatter=mdates.DateFormatter("%Y-%m-%d %H:%M"),
    )

    last_3days_df = select_last_days(dataframe, days=3)

    plot_dataframe(
        df=last_3days_df,
        save_path=save_path_3days,
        x_locator=mdates.HourLocator(interval=6),
        x_formatter=mdates.DateFormatter("%Y-%m-%d %H:%M"),
        title_suffix=" (Last 3 days)",
    )


if __name__ == "__main__":
    main()
