from pathlib import Path

HEATING_NETWORKS_ROOT = Path(__file__).resolve().parent
MBC_EXPERIMENT_ROOT = HEATING_NETWORKS_ROOT / "experiments" / "mbc"
MBC_AGENTS_CONFIG_PATH = HEATING_NETWORKS_ROOT / "controller" / "eta_heating_networks_mbc_agents.json"
