from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.render import ComparisonPlotter
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

RESULTS_PATH = HNHT_ROOT / "results"
comparison_plotter = ComparisonPlotter(path_results=RESULTS_PATH)

results_to_compare = {
    "conventional": RESULTS_PATH / "automatic_mode_benchmark/experiment_1_000-01_episode_evaluation.json",
    "ppo_baseline": RESULTS_PATH / "agent_baseline/experiment_1_play_000-01_episode_evaluation.json",
}

metric_to_compare = {
    "overall_energy_efficiency": "max",
    "costs_of_thermal_energy": "min",
    "rmse": "min",
    "chp_mean_runtime": "max",
}

comparison_plotter.render_bar_plot(
    results_to_compare=results_to_compare, metric_to_compare=metric_to_compare, save_name="comparison_ppo_agents.pdf"
)
