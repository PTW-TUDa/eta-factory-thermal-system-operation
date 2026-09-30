from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.replay_buffer_initialization import ReplayBufferInitEtaCtrl
from eta_factory_thermal_system_operation.utils.rl_utils.wandb_functions import EtaCtrlWandbCallback

REPLAY_BUFFER_PATH = HNHT_ROOT / "results" / "qrdqn_automatic_dataset" / "qrdqn_replay_buffer.pkl"


def main() -> None:
    config_overwrite = {
        "settings": {
            "n_episodes_learn": 1000,
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-20 00:00",
            "agent": {
                "learning_starts": 0,  # start learning immediately with the preloaded buffer
                "exploration_initial_eps": 0.3,
                "exploration_fraction": 0.02,
                "gradient_steps": 4,
            },
        },
    }

    experiment = ReplayBufferInitEtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config_overwrite,
        config_relpath="experiments/rl/qrdqn",
        replay_buffer_path=REPLAY_BUFFER_PATH,
    )

    series_name = "qrdqn_buffer_init"
    run_name = "experiment_1"
    wandb_callback = EtaCtrlWandbCallback(
        config=experiment.config,
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        series_name=series_name,
        run_name=run_name,
        tags=["qrdqn", "off-policy", "replay-buffer-init"],
    )
    experiment.learn(series_name=series_name, run_name=run_name, callbacks=wandb_callback)


if __name__ == "__main__":
    main()
