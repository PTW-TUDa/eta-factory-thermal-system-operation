from pathlib import Path

from hnht_utils.render import ComparisonPlotter

comparison_plotter = ComparisonPlotter(path_results=Path("eta_factory_thermal_system_operation/eta_hnht_only/results"))

results_to_compare = {
    "conventional": Path(
        "eta_factory_thermal_system_operation/eta_hnht_only/results/EISKIG_sim_automatic_mode_benchmark/experiment_1_000-01_episode_evaluation.json"
    ),
    "ppo_baseline": Path(
        "eta_factory_thermal_system_operation/eta_hnht_only/results/EISKIG_agent_baseline/experiment_1_play_000-01_episode_evaluation.json"
    ),
    "ppo_gamma_0995": Path(
        "eta_factory_thermal_system_operation/eta_hnht_only/results/EISKIG_agent_gamma_0_995/experiment_1_play_000-01_episode_evaluation.json"
    ),
    "ppo_high_switch_costs": Path(
        "eta_factory_thermal_system_operation/eta_hnht_only/results/EISKIG_agent_higher_chp_switching_costs/experiment_1_play_000-01_episode_evaluation.json"
    ),
    "ppo_netarch_32_32": Path(
        "eta_factory_thermal_system_operation/eta_hnht_only/results/EISKIG_agent_netarch_32_32/experiment_1_play_000-01_episode_evaluation.json"
    ),
    "ppo_extended_obs": Path(
        "eta_factory_thermal_system_operation/eta_hnht_only/results/EISKIG_agent_extended_obs/experiment_1_play_000-01_episode_evaluation.json"
    ),
}

metric_to_compare = {
    "energy_efficiency": "max",
    "costs_of_thermal_energy": "min",
    "rmse": "min",
    "exceeded_temperature_limits_relative": "min",
    "chp_mean_runtime": "max",
}

comparison_plotter.render_bar_plot(
    results_to_compare=results_to_compare, metric_to_compare=metric_to_compare, save_name="comparison_ppo_agents.pdf"
)
