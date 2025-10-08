from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

# Base working directory
base_dir = Path.cwd()

# Paths
file_path = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_TrainingData_2024.csv"
save_path = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/plots/training_data.pdf"
save_path_3days = base_dir / "eta_factory_thermal_system_operation/eta_hnht_only/data/plots/training_data_3days.pdf"

# Load the CSV file using the constructed file path
dataframe = pd.read_csv(
    file_path,
    sep=";",
    decimal=",",
    parse_dates=["Time (with timezone)"],
    index_col="Time (with timezone)",
    infer_datetime_format=True,
)

# Full data plot
num_columns = len(dataframe.columns)
fig, axes = plt.subplots(nrows=num_columns, ncols=1, figsize=(12, num_columns * 3), sharex=True)

# Ensure axes is always iterable, even for a single column
try:
    iter(axes)
except TypeError:
    axes = [axes]

for ax, column in zip(axes, dataframe.columns, strict=False):
    ax.plot(dataframe.index, dataframe[column], linewidth=0.5)
    ax.set_ylabel(column, fontsize=12)
    ax.set_title(column, fontsize=14)
    ax.grid(True)

# Set time format on the last axis
axes[-1].set_xlabel("Time", fontsize=14)
axes[-1].xaxis.set_major_locator(mdates.HourLocator(interval=24 * 14))
axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d %H:%M"))
plt.setp(axes[-1].get_xticklabels(), rotation=-30, ha="left")

plt.tight_layout()
plt.savefig(save_path)

# One-week data plot
one_week_df = dataframe.loc[dataframe.index >= dataframe.index[-1] - pd.Timedelta(days=3)]
fig, axes = plt.subplots(nrows=num_columns, ncols=1, figsize=(12, num_columns * 3), sharex=True)

try:
    iter(axes)
except TypeError:
    axes = [axes]

for ax, column in zip(axes, one_week_df.columns, strict=False):
    ax.plot(one_week_df.index, one_week_df[column], linewidth=0.5)
    ax.set_ylabel(column, fontsize=12)
    ax.set_title(column + " (Last Week)", fontsize=14)
    ax.grid(True)

axes[-1].set_xlabel("Time", fontsize=14)
axes[-1].xaxis.set_major_locator(mdates.HourLocator(interval=6))
axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d %H:%M"))
plt.setp(axes[-1].get_xticklabels(), rotation=-30, ha="left")

plt.tight_layout()
plt.savefig(save_path_3days)
