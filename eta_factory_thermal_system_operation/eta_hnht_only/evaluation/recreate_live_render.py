"""Recreate live-environment render artifacts from an ``episode_raw`` CSV."""

from __future__ import annotations

import argparse
import json
import logging
import re
from pathlib import Path
from typing import Any

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.live_episode_render import LiveEpisodeRenderer

RAW_FILE_PATTERN = re.compile(r"^(?P<prefix>.+)_\d{3}-\d{2}_episode_raw\.csv$")
logger = logging.getLogger(__name__)


def _load_timing_from_run_info(raw_path: Path) -> tuple[float, float]:
    match = RAW_FILE_PATTERN.fullmatch(raw_path.name)
    if match is None:
        raise ValueError(f"Expected a file named '*_NNN-NN_episode_raw.csv', got '{raw_path.name}'.")
    info_path = raw_path.with_name(f"{match.group('prefix')}_info.json")
    if not info_path.is_file():
        raise FileNotFoundError(
            f"Run info file '{info_path.name}' was not found. Pass --sampling-time and --episode-duration explicitly."
        )
    with info_path.open(encoding="utf-8") as file:
        run_info: dict[str, Any] = json.load(file)
    settings = run_info.get("settings", {})
    return float(settings["sampling_time"]), float(settings["episode_duration"])


def recreate_live_render(
    episode_raw_path: Path | str,
    *,
    sampling_time: float | None = None,
    episode_duration: float | None = None,
) -> list[Path]:
    """Populate a raw episode's folder with the artifacts from ``LiveEnv.render``.

    Timing defaults are taken from the matching run ``*_info.json`` file. The
    raw input is always read-only.
    """
    raw_path = Path(episode_raw_path).resolve()
    if not raw_path.is_file():
        raise FileNotFoundError(raw_path)
    if RAW_FILE_PATTERN.fullmatch(raw_path.name) is None:
        raise ValueError(f"Expected a file named '*_NNN-NN_episode_raw.csv', got '{raw_path.name}'.")
    file_name_prefix = raw_path.name.removesuffix("_episode_raw.csv")

    if sampling_time is None or episode_duration is None:
        info_sampling_time, info_episode_duration = _load_timing_from_run_info(raw_path)
        sampling_time = info_sampling_time if sampling_time is None else sampling_time
        episode_duration = info_episode_duration if episode_duration is None else episode_duration
    if sampling_time <= 0 or episode_duration <= 0:
        raise ValueError("sampling_time and episode_duration must be positive.")

    episode_df = pd.read_csv(raw_path, sep=";", decimal=",", index_col=0)
    parsed_time = pd.to_datetime(episode_df["time"], errors="raise")
    episode_df["time"] = parsed_time.dt.strftime("%Y-%m-%d %H:%M:%S")

    result = LiveEpisodeRenderer(raw_path.parent, sampling_time, episode_duration).render(
        episode_df, file_name_prefix, save_raw=False
    )
    return [raw_path.parent / name for key, name in result.file_names.items() if key != "episode_raw"]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode_raw", type=Path, help="Path to a *_episode_raw.csv file")
    parser.add_argument("--sampling-time", type=float, help="Override sampling time in seconds")
    parser.add_argument("--episode-duration", type=float, help="Override configured episode duration in seconds")
    args = parser.parse_args()
    for output_path in recreate_live_render(
        args.episode_raw,
        sampling_time=args.sampling_time,
        episode_duration=args.episode_duration,
    ):
        logger.info("Created %s", output_path)


if __name__ == "__main__":
    main()
