"""Episode sample spread and per-seed plotting for the standalone study."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.analysis import (
    evaluate_scenario_sensitivity as study,
)
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import (
    EpisodeResult,
    EvaluationResult,
    aggregate_metrics,
)


def test_episode_sample_std_uses_valid_episode_count() -> None:
    metric = "wear_and_tear/chp_mean_runtime"
    episodes = [
        EpisodeResult(index, 1, {"episode_steps": 480}, {"reward_total": reward, metric: runtime})
        for index, (reward, runtime) in enumerate(zip((1, 3, 5), (-1, 2, 6), strict=True))
    ]
    result = EvaluationResult(
        "randomized_7_day",
        123,
        3,
        {"sampling_time": 180},
        episodes,
        aggregate_metrics(episodes, {metric: (-1,)}),
        Path("unused.json"),
    )
    rows = {row["metric"]: row for row in study.metric_rows(result, days=1, episodes=3, seed=123, policy="iql")}
    assert rows["reward_total"]["episode_sample_std"] == pytest.approx(2)
    assert rows["reward_per_day"]["episode_sample_std"] == pytest.approx(2)
    assert rows[metric]["episode_sample_std"] == pytest.approx(np.sqrt(8))
    assert rows[metric]["valid_episodes"] == 2
    assert rows[metric]["excluded_episodes"] == 1


def test_plot_shows_each_seed_mean_and_episode_sample_std(monkeypatch) -> None:
    monkeypatch.setattr(study, "EPISODE_COUNTS", 32)
    monkeypatch.setattr(study, "SEEDS", (123, 124, 125))
    frame = pd.DataFrame(
        [
            {
                "metric": "reward_total",
                "days": 7,
                "episodes": 32,
                "policy": policy,
                "seed": seed,
                "mean": seed - 120,
                "episode_sample_std": 2,
            }
            for policy in study.POLICIES
            for seed in study.as_values(study.SEEDS)
        ]
    )
    fig, ax = study.plt.subplots()
    try:
        study.plot_metric(ax, frame, "reward_total", 7)
        assert len(ax.containers) == 6
        positions = []
        for index, container in enumerate(ax.containers):
            mean = 3 + index % 3
            assert container.lines[0].get_ydata()[0] == mean
            positions.append(container.lines[0].get_xdata()[0])
            segment = container.lines[2][0].get_segments()[0]
            assert segment[:, 1] == pytest.approx([mean - 2, mean + 2])
        assert len(set(positions)) == 6
    finally:
        study.plt.close(fig)
