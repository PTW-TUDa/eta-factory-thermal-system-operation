from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
from stable_baselines3.common.base_class import BaseAlgorithm

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.action_maps import (
    DRLAgentDiscreteActionMap,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.iql.policy import IQLPolicy

IQL_ROOT = HNHT_ROOT / "experiments" / "rl" / "iql"


def test_iql_joint_action_interface_covers_all_component_actions() -> None:
    decoded = np.stack([DRLAgentDiscreteActionMap.decode_action(action) for action in range(81)])
    assert decoded.shape == (81, 4)
    assert len({tuple(action) for action in decoded}) == 81
    for action_id, components in enumerate(decoded):
        assert DRLAgentDiscreteActionMap.encode_action(components) == action_id


def test_iql_config_uses_project_owned_policy_and_state_variables() -> None:
    config = json.loads((IQL_ROOT / "config.json").read_text(encoding="utf-8"))
    assert config["setup"]["agent_import"].endswith(".utils.rl_utils.iql.policy.IQLPolicy")
    assert issubclass(IQLPolicy, BaseAlgorithm)
    assert "qrdqn" not in json.dumps(config).lower()
    assert config["paths"]["state_file_relpath"] == ("experiments/rl/iql/data_sources/simulation/state_variables.csv")


def test_iql_collection_and_evaluation_state_interfaces_are_explicit() -> None:
    collection = _read_state_roles(
        IQL_ROOT / "data_sources" / "simulation" / "state_variables_automatic_transition_recording.csv"
    )
    evaluation = _read_state_roles(IQL_ROOT / "data_sources" / "simulation" / "state_variables.csv")

    assert len(collection["actions"]) == 0
    assert len(collection["observations"]) == 22
    assert len(evaluation["actions"]) == 8
    assert len(evaluation["observations"]) == 19
    assert {
        "HNHT_CHP1System_selectSetPoint_fSetPoint",
        "HNHT_CHP2System_selectSetPoint_fSetPoint",
        "HNHT_CondensingBoilerSystem_selectSetPoint_fSetPoint",
    } <= collection["observations"]
    assert evaluation["observations"] <= collection["observations"]

    collection_external_ids = _read_external_ids(
        IQL_ROOT / "data_sources" / "simulation" / "state_variables_automatic_transition_recording.csv"
    )
    assert collection_external_ids["HNHT_CHP1System_selectSetPoint_fSetPoint"] == (
        "HNHT.CHP1System.selectSetPoint.fSetPoint"
    )
    assert collection_external_ids["HNHT_CHP2System_selectSetPoint_fSetPoint"] == (
        "HNHT.CHP2System.selectSetPoint.fSetPoint"
    )
    assert collection_external_ids["HNHT_CondensingBoilerSystem_selectSetPoint_fSetPoint"] == (
        "HNHT.CondensingBoilerSystem.selectSetPoint.fSetPoint"
    )


def _read_state_roles(path: Path) -> dict[str, set[str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, delimiter=";"))
    return {
        "actions": {row["name"] for row in rows if row["is_agent_action"].lower() == "true"},
        "observations": {row["name"] for row in rows if row["is_agent_observation"].lower() == "true"},
    }


def _read_external_ids(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return {row["name"]: row["ext_id"] for row in csv.DictReader(file, delimiter=";")}
