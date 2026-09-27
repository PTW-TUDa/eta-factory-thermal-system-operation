import json
import logging
from copy import deepcopy
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from eta_ctrl.core import EtaCtrl
from hnht_utils.evaluation import EpisodeEvaluator
from matplotlib.backends.backend_pdf import PdfPages

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

logging.basicConfig(format="%(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24

INITIAL_TEMPERATURE_COLUMNS_TO_STORAGE = {
    "HNHT_localState_fLowerTemperature": "buffer_lower",
    "HNHT_localState_fMidTemperature": "buffer_mid",
    "HNHT_localState_fUpperTemperature": "buffer_upper",
    "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature": "vsi_lower",
    "HNHT_VSIStorageSystem_VSIStorage_localState_fMidTemperature": "vsi_mid",
    "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature": "vsi_upper",
}

CONFIG_EXPERIMENT_PLAY = {
    "settings": {
        "scenario_time_begin": "2026-01-01 00:00",
        "scenario_time_end": "2026-01-04 23:00",
        "use_random_time_slice": False,
        "n_environments": 1,
        "n_episodes_play": 1,
        "episode_duration": SECONDS_PER_DAY * 3,
        "sampling_time": 60 * 3,
        "plot_interval": 1,
        "environment": {
            "consider_algorithm_permission": False,
            "storage_initialization": {
                "method": "uniform",
                "temperature_unit": "degC",
                "ranges": {
                    "buffer_upper": [60, 70],
                    "buffer_mid": [55, 60],
                    "buffer_lower": [45, 55],
                    "vsi_upper": [60, 70],
                    "vsi_mid": [50, 60],
                    "vsi_lower": [45, 50],
                },
            },
        },
        "scenario_files": [
            {
                "path": "ETAFactory_HNHT_ScenarioData_LiveScenario.csv",
                "interpolation_method": "ffill",
                "time_conversion_str": "%Y-%m-%d %H:%M:%S",
                "scale_factors": {},
            }
        ],
    },
}


def _flatten_eval_dict(d: dict) -> dict:
    flat = {}
    for block_name, block in d.items():
        if not isinstance(block, dict):
            continue
        for metric_name, metric in block.items():
            if isinstance(metric, dict) and "value" in metric:
                unit = metric.get("unit", "")
                key = f"{block_name}.{metric_name}"
                if unit:
                    key = f"{key}[{unit}]"
                flat[key] = metric["value"]
            else:
                flat[f"{block_name}.{metric_name}"] = metric
    return flat


def _steps_to_evaluate(n_steps: int, every_n_steps: int) -> list[int]:
    if every_n_steps <= 0:
        raise ValueError("every_n_steps must be greater than 0.")

    steps = list(range(every_n_steps, n_steps + 1, every_n_steps))
    if not steps or steps[-1] != n_steps:
        steps.append(n_steps)
    return steps


def _initial_state_rows_at_interval(
    episode_df: pd.DataFrame,
    *,
    every_n_steps: int,
) -> pd.DataFrame:
    if every_n_steps <= 0:
        raise ValueError("every_n_steps must be greater than 0.")
    if episode_df.empty:
        return episode_df

    return episode_df.iloc[::every_n_steps].copy()


def _split_metric_name_and_unit(metric: str) -> tuple[str, str]:
    if metric.endswith("]") and "[" in metric:
        name, unit = metric.rsplit("[", maxsplit=1)
        return name, unit[:-1]
    return metric, "-"


def _y_limits_from_final_values(values: pd.Series, padding_fraction: float = 0.1) -> tuple[float, float] | None:
    values = values.dropna()
    if values.empty:
        return None

    ymin = float(values.min())
    ymax = float(values.max())
    padding = max(abs(ymin) * padding_fraction, padding_fraction) if ymin == ymax else (ymax - ymin) * padding_fraction
    return ymin - padding, ymax + padding


def calculate_metrics_over_time(
    results_dir: Path,
    *,
    output_csv: Path | None = None,
    episode_glob: str = "*_episode.csv",
    info_file_name: str = "experiment_1_info.json",
    every_n_steps: int = 10,
) -> Path:
    """
    Calculate all episode evaluation metrics over time and save them as CSV.

    The output contains one row per episode and evaluated time step.
    """
    results_dir = Path(results_dir)
    output_csv = output_csv or results_dir / "episode_metrics_over_time.csv"

    with (results_dir / info_file_name).open() as f:
        config = json.load(f)
    sampling_time = float(config["settings"]["sampling_time"])

    episode_files = sorted(results_dir.glob(episode_glob))
    if not episode_files:
        raise FileNotFoundError(f"No episode files found in {results_dir} with pattern {episode_glob!r}.")

    rows = []
    for episode_file in episode_files:
        episode_df = pd.read_csv(episode_file, sep=";", decimal=",", index_col=0)
        for end_step in _steps_to_evaluate(len(episode_df), every_n_steps):
            sub_df = episode_df.iloc[:end_step].copy()
            evaluator = EpisodeEvaluator(
                path_results=None,
                episode_df=sub_df,
                sampling_time=sampling_time,
                episode_duration=end_step * sampling_time,
            )
            rows.append(
                {
                    "episode": episode_file.stem,
                    "n_steps": end_step,
                    "time_hours": end_step * sampling_time / 3600,
                    **_flatten_eval_dict(evaluator.evaluate_hnht_only_episode(save_name=None)),
                }
            )

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).sort_values(["episode", "n_steps"]).to_csv(
        output_csv,
        sep=";",
        decimal=",",
        index=False,
    )
    return output_csv


def plot_metrics_over_time(  # noqa: PLR0912, PLR0915
    metrics_csv: Path,
    *,
    output_pdf: Path | None = None,
    metrics_to_plot: list[str] | dict[str, tuple[float | None, float | None] | None] | None = None,
    metrics_per_page: int = 99,
) -> Path:
    """
    Load the metrics-over-time CSV and create plots plus a final CV table.

    CV means coefficient of variation: standard deviation / absolute mean.
    metrics_to_plot can be a list of metric names or a dict of metric names to optional y-axis limits.
    metrics_per_page controls how many subplot rows are written to each PDF page.
    """
    metrics_csv = Path(metrics_csv)
    output_pdf = output_pdf or metrics_csv.with_name(f"{metrics_csv.stem}_plot.pdf")
    if metrics_per_page <= 0:
        raise ValueError("metrics_per_page must be greater than 0.")

    metrics_df = pd.read_csv(metrics_csv, sep=";", decimal=",")
    required_cols = {"episode", "n_steps", "time_hours"}
    missing_cols = required_cols - set(metrics_df.columns)
    if missing_cols:
        raise ValueError(f"Missing required columns in {metrics_csv}: {sorted(missing_cols)}.")

    available_metric_cols = [col for col in metrics_df.columns if col not in {"episode", "n_steps", "time_hours"}]
    if metrics_to_plot is None:
        metric_cols = available_metric_cols
        y_axis_ranges = {}
    elif isinstance(metrics_to_plot, dict):
        metric_cols = list(metrics_to_plot)
        y_axis_ranges = {
            metric: y_axis_range for metric, y_axis_range in metrics_to_plot.items() if y_axis_range is not None
        }
    else:
        metric_cols = list(metrics_to_plot)
        y_axis_ranges = {}

    if not metric_cols:
        raise ValueError(f"No metric columns found in {metrics_csv}.")

    missing_metrics = sorted(set(metric_cols) - set(available_metric_cols))
    if missing_metrics:
        raise ValueError(f"Metrics not found in {metrics_csv}: {missing_metrics}.")

    metrics_df[metric_cols] = metrics_df[metric_cols].apply(pd.to_numeric, errors="coerce")

    grouped_by_time = metrics_df.groupby("time_hours")[metric_cols]
    mean_df = grouped_by_time.mean()
    std_df = grouped_by_time.std(ddof=0)
    cv_df = std_df / mean_df.abs().replace(0, np.nan)

    final_rows = metrics_df.loc[metrics_df.groupby("episode")["n_steps"].idxmax()]
    final_mean = final_rows[metric_cols].mean()
    final_std = final_rows[metric_cols].std(ddof=0)
    final_cv = (final_std / final_mean.abs().replace(0, np.nan)).reindex(metric_cols)
    final_min = final_rows[metric_cols].min()
    final_max = final_rows[metric_cols].max()
    final_max_relative_deviation = (
        final_rows[metric_cols].sub(final_mean, axis=1).abs().max() / final_mean.abs().replace(0, np.nan)
    ).reindex(metric_cols)
    y_limits = {metric: _y_limits_from_final_values(final_rows[metric]) for metric in metric_cols}

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(output_pdf) as pdf:
        for start in range(0, len(metric_cols), metrics_per_page):
            page_metrics = metric_cols[start : start + metrics_per_page]
            fig, axes = plt.subplots(len(page_metrics), 1, figsize=(14, 3 * len(page_metrics)), sharex=True)
            axes = np.atleast_1d(axes)

            for ax, metric in zip(axes, page_metrics, strict=True):
                for _, episode_df in metrics_df.groupby("episode"):
                    ax.plot(episode_df["time_hours"], episode_df[metric], color="0.75", linewidth=0.7, alpha=0.6)
                ax.plot(mean_df.index, mean_df[metric], color="steelblue", linewidth=1.6, label="mean")
                metric_name, metric_unit = _split_metric_name_and_unit(metric)
                ax.set_title(metric_name)
                ax.set_ylabel(metric_unit)
                if metric in y_axis_ranges:
                    ax.set_ylim(y_axis_ranges[metric])
                elif y_limits[metric] is not None:
                    ax.set_ylim(y_limits[metric])
                ax.grid(True, alpha=0.3)

                ax_cv = ax.twinx()
                ax_cv.plot(cv_df.index, cv_df[metric], color="darkorange", linewidth=1.2, linestyle=":", label="CV")
                ax_cv.set_ylabel("CV [-]", color="darkorange")
                ax_cv.tick_params(axis="y", labelcolor="darkorange")

                handles, labels = ax.get_legend_handles_labels()
                cv_handles, cv_labels = ax_cv.get_legend_handles_labels()
                ax.legend(handles + cv_handles, labels + cv_labels, loc="best")

            axes[-1].set_xlabel("Time [h]")
            fig.suptitle("Episode Metrics Over Time")
            fig.tight_layout()
            pdf.savefig(fig, bbox_inches="tight")
            plt.close(fig)

        table_df = final_cv.rename("final_cv").reset_index().rename(columns={"index": "metric"})
        table_df["final_cv"] = table_df["final_cv"].map(lambda value: "" if pd.isna(value) else f"{value:.4f}")

        fig, ax = plt.subplots(figsize=(14, max(4, 0.35 * len(table_df))))
        ax.axis("off")
        ax.table(
            cellText=table_df.values,
            colLabels=table_df.columns,
            loc="center",
            cellLoc="left",
            colLoc="left",
        )
        fig.suptitle("Coefficient of Variation at Episode End")
        fig.tight_layout()
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

        deviation_table_df = pd.DataFrame(
            {
                "metric": metric_cols,
                "final_mean": final_mean.reindex(metric_cols).to_numpy(),
                "final_min": final_min.reindex(metric_cols).to_numpy(),
                "final_max": final_max.reindex(metric_cols).to_numpy(),
                "max_relative_deviation": final_max_relative_deviation.to_numpy(),
            }
        )
        for col in ["final_mean", "final_min", "final_max", "max_relative_deviation"]:
            deviation_table_df[col] = deviation_table_df[col].map(
                lambda value: "" if pd.isna(value) else f"{value:.4f}"
            )

        fig, ax = plt.subplots(figsize=(14, max(4, 0.35 * len(deviation_table_df))))
        ax.axis("off")
        ax.table(
            cellText=deviation_table_df.values,
            colLabels=deviation_table_df.columns,
            loc="center",
            cellLoc="left",
            colLoc="left",
        )
        fig.suptitle("Max Relative Deviation from Final Mean")
        fig.tight_layout()
        pdf.savefig(fig, bbox_inches="tight")
        plt.close(fig)

    return output_pdf


def perform_experiment_with_initial_temperatures_from_csv(
    episode_df_path: Path,
    *,
    every_n_steps: int = 1,
    series_name: str = "automatic_mode_over_time",
    run_name_prefix: str = "experiment",
    start_index: int = 1,
    root_path: Path | None = None,
    config_name: str = "config",
    config_relpath: str = "experiments/automatic",
    config_template: dict | None = None,
) -> list[str]:
    """
    Run one EtaCtrl episode per timestep from an episode CSV at a fixed interval.

    The six storage temperatures are read from the selected row and written as exact
    init ranges, e.g. [temperature, temperature].
    """
    episode_df_path = Path(episode_df_path)
    root_path = Path(root_path) if root_path is not None else HNHT_ROOT

    config_base = deepcopy(CONFIG_EXPERIMENT_PLAY if config_template is None else config_template)
    sampling_time = float(config_base["settings"]["sampling_time"])
    episode_df = pd.read_csv(episode_df_path, sep=";", decimal=",", index_col=0)
    columns_to_storage = INITIAL_TEMPERATURE_COLUMNS_TO_STORAGE
    missing_cols = sorted(set(columns_to_storage) - set(episode_df.columns))
    if missing_cols:
        raise ValueError(f"Missing required temperature columns in {episode_df_path}: {missing_cols}.")

    temperature_cols = list(columns_to_storage)
    interval_initial_states = _initial_state_rows_at_interval(
        episode_df,
        every_n_steps=every_n_steps,
    )
    valid_initial_states = interval_initial_states.dropna(subset=temperature_cols)
    skipped_initial_states = len(interval_initial_states) - len(valid_initial_states)
    if valid_initial_states.empty:
        raise ValueError(f"No valid initial states found in {episode_df_path} every {every_n_steps} steps.")

    first_run_name = f"{run_name_prefix}_{start_index}"
    last_run_name = f"{run_name_prefix}_{start_index + len(valid_initial_states) - 1}"
    logger.info(
        "Selected %d initial states from %s every %d steps (%g minutes).",
        len(valid_initial_states),
        episode_df_path,
        every_n_steps,
        every_n_steps * sampling_time / 60,
    )
    if skipped_initial_states:
        logger.info("Skipped %d selected rows with missing initial temperatures.", skipped_initial_states)
    logger.info(
        "Starting %d associated runs: %s to %s.",
        len(valid_initial_states),
        first_run_name,
        last_run_name,
    )

    run_names = []
    for offset, (_, initial_state) in enumerate(valid_initial_states.iterrows()):
        run_index = start_index + offset
        run_name = f"{run_name_prefix}_{run_index}"

        config_overwrite = deepcopy(config_base)
        config_overwrite["settings"]["n_episodes_play"] = 1
        config_overwrite["settings"]["use_random_time_slice"] = False

        config_overwrite["settings"]["environment"]["storage_initialization"] = {
            "method": "fixed",
            "temperature_unit": "degC",
            "values": {name: float(initial_state[column]) for column, name in columns_to_storage.items()},
        }

        experiment = EtaCtrl(
            root_path=root_path,
            config_name=config_name,
            config_overwrite=config_overwrite,
            config_relpath=config_relpath,
        )
        experiment.play(series_name=series_name, run_name=run_name)
        run_names.append(run_name)

    return run_names


if __name__ == "__main__":
    base_dir = Path("eta_factory_thermal_system_operation/eta_hnht_only/results/real_rulebased_monitoring")
    metrics_to_plot = {
        "energy_efficiency.overall_energy_efficiency[%]": (65, 75),
        "costs.costs_of_thermal_energy[Euro/kWh]": (0.05, 0.15),
        "security_of_supply.rmse[Kelvin]": (0, 5),
        "wear_and_tear.chp_mean_runtime[hours]": (3, 20),
        "CO2_emissions.CO2_of_thermal_energy[kg CO2/kWh]": (0.1, 1),
    }

    perform_experiment_with_initial_temperatures_from_csv(
        episode_df_path=base_dir / "experiment_1_000-01_episode.csv",
        every_n_steps=5,
        series_name="automatic_mode_over_time_init_temp_every_5_realworld_steps",
        run_name_prefix="experiment",
        start_index=1,
    )

    base_dir = Path(
        "eta_factory_thermal_system_operation/eta_hnht_only/results/automatic_mode_over_time_init_temp_every_5_realworld_steps"
    )

    metrics_csv_path = calculate_metrics_over_time(
        results_dir=base_dir,
        every_n_steps=100,
    )
    metrics_csv_path = base_dir / "episode_metrics_over_time.csv"
    plot_metrics_over_time(
        metrics_csv=metrics_csv_path,
        metrics_to_plot=metrics_to_plot,
    )
