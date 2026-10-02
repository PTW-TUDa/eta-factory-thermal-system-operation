from __future__ import annotations

import json
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT_ROOTS = (
    PACKAGE_ROOT / "eta_hnht_only" / "experiments",
    PACKAGE_ROOT / "eta_heating_networks" / "experiments" / "mbc",
)
NON_MPC_RUN_CONFIG_PATHS = sorted(
    config_path
    for experiments in EXPERIMENT_ROOTS
    for config_path in experiments.glob("**/config*.json")
    if "mpc" not in config_path.parts
)

LEGACY_TOP_LEVEL_KEYS = {"agent_specific", "environment_specific"}
LEGACY_SETUP_KEYS = {
    "agent_class",
    "agent_package",
    "policy_class",
    "policy_package",
    "vectorizer_class",
    "vectorizer_package",
}


@pytest.mark.parametrize(
    "config_path",
    NON_MPC_RUN_CONFIG_PATHS,
    ids=lambda path: str(path.relative_to(PACKAGE_ROOT)),
)
def test_non_mpc_run_config_uses_eta_ctrl_v04_structure(config_path: Path) -> None:
    config = json.loads(config_path.read_text(encoding="utf-8"))

    assert not LEGACY_TOP_LEVEL_KEYS.intersection(config)
    assert not LEGACY_SETUP_KEYS.intersection(config["setup"])
    assert config["paths"]["scenarios_relpath"]
    assert config["paths"]["results_relpath"]
    assert config["paths"]["state_file_relpath"]
    assert "environment" in config["settings"]
    assert "agent" in config["settings"]
    assert "scenario_files" in config["settings"]
    assert "scenario_files" not in config["settings"]["environment"]
