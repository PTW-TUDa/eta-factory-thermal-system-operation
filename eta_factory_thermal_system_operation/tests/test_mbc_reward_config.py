from __future__ import annotations

import json
from pathlib import Path

import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.reward_calculation import RewardCalculator

_MBC_CONFIG_DIR = Path(__file__).resolve().parents[1] / "eta_hnht_only" / "experiments" / "mbc"


def _load_json(name: str) -> dict:
    path = _MBC_CONFIG_DIR / name
    with path.open(encoding="utf-8") as f:
        return json.load(f)


@pytest.mark.parametrize(
    "config_name",
    ["config.json", "config_live.json"],
)
def test_mbc_reward_settings_cover_required_keys(config_name: str) -> None:
    data = _load_json(config_name)
    rs = data["settings"]["environment"]["reward_settings"]
    missing = RewardCalculator.REQUIRED_REWARD_SETTINGS_KEYS - rs.keys()
    assert not missing, f"{config_name} missing reward_settings keys: {missing}"
