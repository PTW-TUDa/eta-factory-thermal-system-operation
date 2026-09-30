"""Run the shared permission watchdog with the HNHT deployment configuration."""

from pathlib import Path

from eta_factory_thermal_system_operation.utils.live_utils.live_experiment_watchdog import main

DEFAULT_CONFIG_PATH = Path(__file__).with_suffix(".toml")


if __name__ == "__main__":
    main(default_config_path=DEFAULT_CONFIG_PATH)
