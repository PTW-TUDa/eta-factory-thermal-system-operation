from __future__ import annotations

import pathlib

from eta_utility import get_logger
from eta_utility.eta_x import ETAx
from eta_utility.eta_x.common import LinearSchedule

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    get_logger()
    root_path = pathlib.Path(__file__).parent

    ##################
    #                #
    #    TRAINING    #
    #                #
    ##################

    config = {
        "settings": {
            "n_environments": 16,
            "n_episodes_learn": 1000,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 7,  # 7 days,
            "sampling_time": 60 * 3,  # 5 min
            "plot_interval": 100,
        },
        "environment_specific": {
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-20 00:00",
        },
        "agent_specific": {
            "learning_rate": LinearSchedule(0.0002, 0.00002).value,
            "device": "cuda",  # "cuda" on systems with cuda installed
        },
    }
    experiment_1 = ETAx(
        root_path=root_path,
        config_name="eta_hnht_only_ppo",
        config_overwrite=config,
        relpath_config="config/",
    )

    config_overwrite = config
    config_overwrite["agent_specific"]["gamma"] = 0.995
    experiment_2 = ETAx(  # noqa: F841
        root_path=root_path,
        config_name="eta_hnht_only_ppo",
        config_overwrite=config_overwrite,
        relpath_config="config/",
    )

    config_overwrite = config
    config_overwrite["agent_specific"]["policy_kwargs"]["net_arch"] = [32, 32]
    experiment_3 = ETAx(  # noqa: F841
        root_path=root_path,
        config_name="eta_hnht_only_ppo",
        config_overwrite=config_overwrite,
        relpath_config="config/",
    )

    config_overwrite = config
    config_overwrite["agent_specific"]["gamma"] = 0.995
    config_overwrite["agent_specific"]["policy_kwargs"]["net_arch"] = [32, 32]
    experiment_4 = ETAx(  # noqa: F841
        root_path=root_path,
        config_name="eta_hnht_only_ppo",
        config_overwrite=config_overwrite,
        relpath_config="config/",
    )

    config = {
        "settings": {
            "n_environments": 16,
            "n_episodes_learn": 1000,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 7,  # 7 days,
            "sampling_time": 60 * 3,  # 5 min
            "plot_interval": 100,
        },
        "environment_specific": {
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-20 00:00",
            "reward_settings": {
                "chp1_switching_costs": 1.2,
                "chp2_switching_costs": 1.2,
                "CondensingBoiler_switching_costs": 0.1,
                "vsi_storage_switching_costs": 0.1,
                "chp1_maintenance_costs": 0.41,
                "chp2_maintenance_costs": 0.41,
                "termination_costs": 200,
                "temperature_costs": 0.01,
            },
        },
        "agent_specific": {
            "learning_rate": LinearSchedule(0.0002, 0.00002).value,
            "device": "cuda",  # "cuda" on systems with cuda installed
        },
    }
    config_overwrite = config
    experiment_5 = ETAx(
        root_path=root_path,
        config_name="eta_hnht_only_ppo",
        config_overwrite=config_overwrite,
        relpath_config="config/",
    )

    # experiment_1.learn("EISKIG_agent_Baseline", "experiment_1")  # noqa: ERA001
    # experiment_2.learn("EISKIG_agent_gamma_0_995", "experiment_1")  # noqa: ERA001
    # experiment_3.learn("EISKIG_agent_netarch_32_32", "experiment_1")  # noqa: ERA001
    # experiment_4.learn("EISKIG_agent_gamma_0_995_netarch_32_32", "experiment_1")  # noqa: ERA001
    experiment_5.learn("EISKIG_agent_higher_chp_switching_costs", "experiment_1")

    ##################
    #                #
    #   EXECUTING    #
    #                #
    ##################

    # for evaluation, use full month September 2025

    evaluation_config = {
        "settings": {
            "n_environments": 1,
            "n_episodes_learn": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 28,
            "sampling_time": 60 * 3,  # 5 min
            "plot_interval": 1,
        },
        "environment_specific": {
            "scenario_time_begin": "2025-09-01 00:00",
            "scenario_time_end": "2025-09-30 23:00",
            "random_sampling": False,
        },
        "agent_specific": {
            "learning_rate": LinearSchedule(0.0002, 0.00002).value,
            "device": "cuda",  # "cuda" on systems with cuda installed
        },
    }
    experiment_1 = ETAx(  # noqa: F841
        root_path=root_path,
        config_name="eta_hnht_only_ppo",
        config_overwrite=evaluation_config,
        relpath_config="config/",
    )

    # experiment_1.play("EISKIG_agent_baseline", "experiment_1_play")  # noqa: ERA001


if __name__ == "__main__":
    main()
