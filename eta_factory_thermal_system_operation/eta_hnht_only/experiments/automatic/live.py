from __future__ import annotations

from eta_ctrl import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT


def main() -> None:
    ## --- settings for every experiment --- ##

    series_name = "eta_hnht_only_live_ICAE_study_noCHP2"
    run_name = "baseline_for_v5_noCHP2/6_noCHP2"

    ## --- start live env --- ##

    experiment_live = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config_live",
        config_relpath="experiments/automatic",
    )

    experiment_live.play(series_name=series_name, run_name=run_name)


if __name__ == "__main__":
    main()
