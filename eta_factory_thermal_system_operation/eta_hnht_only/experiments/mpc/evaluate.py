from __future__ import annotations

import logging
from collections.abc import Collection
from datetime import datetime

from eta_ctrl import EtaCtrl, log_add_filehandler

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

logging.getLogger("gurobipy").propagate = False

MPC_VARIANT_NAMES = (
    "12h_equidistant",
    "14h_variable_24_24_24",
    "15h_variable_18_36_18",
    "28_5h_variable_18_36_18",
    "28h_variable_24_24_24",
    "30h_equidistant",
    "54h_equidistant",
    "55_5h_variable_18_36_18",
    "56h_variable_24_24_24",
)

# In AAE Paper RuleBased cost 38.6€ for three days
RULE_BASED_COST_PER_HOUR = 38.6 / 72


MPC_VARIANTS = {
    # 24 times 5 min, 24 times 15 min, 24 times x min
    "28h_variable_24_24_24": {
        "prediction_horizon": 28 * 3600,
        "agent": {
            "solver_options": {
                "MIPGap": 0.0001,
                "TimeLimit": 300,
                "MIPGapAbs": RULE_BASED_COST_PER_HOUR * 28 * 0.01,
                "MIPFocus": 2,
            },
            "model_parameters": {
                "number_timesteps_per_timedelta": [24, 24, 24],
                "time_delta_minutes": [5, 15, 50],
            },
        },
    },
    "56h_variable_24_24_24": {
        "prediction_horizon": 56 * 3600,
        "agent": {
            "solver_options": {
                "MIPGap": 0.0001,
                "TimeLimit": 300,
                "MIPGapAbs": RULE_BASED_COST_PER_HOUR * 56 * 0.01,
                "MIPFocus": 2,
            },
            "model_parameters": {
                "number_timesteps_per_timedelta": [24, 24, 24],
                "time_delta_minutes": [5, 15, 120],
            },
        },
    },
    "14h_variable_24_24_24": {
        "prediction_horizon": 14 * 3600,
        "agent": {
            "solver_options": {
                "MIPGap": 0.0001,
                "TimeLimit": 300,
                "MIPGapAbs": RULE_BASED_COST_PER_HOUR * 14 * 0.01,
                "MIPFocus": 2,
            },
            "model_parameters": {
                "number_timesteps_per_timedelta": [24, 24, 24],
                "time_delta_minutes": [5, 15, 15],
            },
        },
    },
    # 18 times 5 min, 36 times 15 min, 18 times x min
    "15h_variable_18_36_18": {
        "prediction_horizon": 15 * 3600,
        "agent": {
            "solver_options": {
                "MIPGap": 0.0001,
                "TimeLimit": 300,
                "MIPGapAbs": RULE_BASED_COST_PER_HOUR * 15 * 0.01,
                "MIPFocus": 2,
            },
            "model_parameters": {
                "number_timesteps_per_timedelta": [18, 36, 18],
                "time_delta_minutes": [5, 15, 15],
            },
        },
    },
    "28_5h_variable_18_36_18": {
        "prediction_horizon": int(28.5 * 3600),
        "agent": {
            "solver_options": {
                "MIPGap": 0.0001,
                "TimeLimit": 300,
                "MIPGapAbs": RULE_BASED_COST_PER_HOUR * 28.5 * 0.01,
                "MIPFocus": 2,
            },
            "model_parameters": {
                "number_timesteps_per_timedelta": [18, 36, 18],
                "time_delta_minutes": [5, 15, 60],
            },
        },
    },
    "55_5h_variable_18_36_18": {
        "prediction_horizon": int(55.5 * 3600),
        "agent": {
            "solver_options": {
                "MIPGap": 0.0001,
                "TimeLimit": 300,
                "MIPGapAbs": RULE_BASED_COST_PER_HOUR * 55.5 * 0.01,
                "MIPFocus": 2,
            },
            "model_parameters": {
                "number_timesteps_per_timedelta": [18, 36, 18],
                "time_delta_minutes": [5, 15, 150],
            },
        },
    },
    # 72 äquidistante Zeitschritte
    "12h_equidistant": {
        "prediction_horizon": 12 * 3600,
        "agent": {
            "solver_options": {
                "MIPGap": 0.0001,
                "TimeLimit": 300,
                "MIPGapAbs": RULE_BASED_COST_PER_HOUR * 12 * 0.01,
                "MIPFocus": 2,
            },
            "model_parameters": {
                "number_timesteps_per_timedelta": [72],
                "time_delta_minutes": [10],
            },
        },
    },
    "30h_equidistant": {
        "prediction_horizon": 30 * 3600,
        "agent": {
            "solver_options": {
                "MIPGap": 0.0001,
                "TimeLimit": 300,
                "MIPGapAbs": RULE_BASED_COST_PER_HOUR * 30 * 0.01,
                "MIPFocus": 2,
            },
            "model_parameters": {
                "number_timesteps_per_timedelta": [72],
                "time_delta_minutes": [25],
            },
        },
    },
    "54h_equidistant": {
        "prediction_horizon": 54 * 3600,
        "agent": {
            "solver_options": {
                "MIPGap": 0.0001,
                "TimeLimit": 300,
                "MIPGapAbs": RULE_BASED_COST_PER_HOUR * 54 * 0.01,
                "MIPFocus": 2,
            },
            "model_parameters": {
                "number_timesteps_per_timedelta": [72],
                "time_delta_minutes": [45],
            },
        },
    },
}


def run_variants(
    variant_names: Collection[str] | None = None,
    run_timestamp: str | None = None,
    log_filename: str = "output.log",
    live: bool = False,
) -> None:
    """Run HNHT optimization variants using model predictive control (MPC)."""
    log_add_filehandler(filename=log_filename)

    selected_variants = set(MPC_VARIANT_NAMES if variant_names is None else variant_names)
    unknown_variants = selected_variants.difference(MPC_VARIANTS)
    if unknown_variants:
        unknown_names = ", ".join(sorted(unknown_variants))
        raise ValueError(f"Unknown MPC evaluation variant(s): {unknown_names}")

    # Colons in ISO timestamps are replaced because run names become Windows paths.
    if run_timestamp is None:
        run_timestamp = datetime.now().astimezone().isoformat(timespec="minutes").replace(":", "-")
    config_name = "config_live" if live else "config"
    for name, overwrite in MPC_VARIANTS.items():
        if name not in selected_variants:
            continue
        experiment = EtaCtrl(
            root_path=HNHT_ROOT,
            config_name=config_name,
            config_overwrite={"settings": overwrite},
            config_relpath="experiments/mpc",
        )

        experiment.play(
            series_name="mpc_ICAE_study_V4",
            run_name=f"mpc_{name}_{run_timestamp}",
        )


def main() -> None:
    """Run all MPC evaluation variants sequentially."""
    run_variants(variant_names=["12h_equidistant"], live=True)


if __name__ == "__main__":
    main()
