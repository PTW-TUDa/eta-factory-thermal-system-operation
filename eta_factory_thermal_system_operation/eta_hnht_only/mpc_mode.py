from __future__ import annotations

import pathlib

from eta_ctrl import EtaCtrl, log_add_filehandler

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    """
    This is the main function to run the HNHT optimization using model predictive control (MPC)
    """
    # decide if experiment on live environment or simulation environment
    is_live_experiment = False

    # choose correct config file
    config_name_mpc = "eta_hnht_only_mpc_live" if is_live_experiment else "eta_hnht_only_mpc"

    # add a logging file tracking everything
    log_add_filehandler(filename="output.log")

    # build experiment
    root_path = pathlib.Path(__file__).parent
    config_experiment_mpc = {"settings": {"episode_duration": SECONDS_PER_DAY * 3}}
    experiment_1 = EtaCtrl(
        root_path=root_path,
        config_name=config_name_mpc,
        config_overwrite=config_experiment_mpc,
        config_relpath="config/",
    )

    # run experiment
    experiment_1.play(series_name="MPCMode", run_name="MPC_Test")


if __name__ == "__main__":
    main()
