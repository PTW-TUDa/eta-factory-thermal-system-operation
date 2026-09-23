from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.storage import StorageAgent
from eta_factory_thermal_system_operation.tests.helpers import make_observation


def _make_storage(experiment_config: dict) -> StorageAgent:
    cfg = {
        "base_config": {
            "connections_markets": ["HNHT"],
            "connections_traders": [],
            "env_inputs": {
                "fUpperTemperature": "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature",
                "fLowerTemperature": "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature",
            },
            "env_outputs": {
                "bSetStatusOn": "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm",
                "bLoading": "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm",
            },
        },
        "model_config": {
            "capacity_model": "storage",
            "pricing_model": "storage_pricing",
            "model_parameters": {
                "is_heat_storage": True,
                "orientation_storage_mode": False,
                "soc_range": [0, 1],
                "buy_product_allocation": [[0], [0.5, 0.5, 0.5]],
                "market_limit_ratio": 1.0,
                "sell_product_allocation": [[1], [0, 0, 0]],
                "min_acceptance_ratio": 0,
                "temperature_limits": [60.0, 70.0],
                "heat_capacity": 29260,
            },
        },
    }
    agent = StorageAgent("VSIStorageSystem", "storage", cfg, experiment_config)
    agent.setup_agent()
    return agent


def test_storage_uses_control_step_reference(experiment_config):
    agent = _make_storage(experiment_config)
    vsi_upper = "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature"
    vsi_lower = "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature"
    obs0 = make_observation(time=0, **{vsi_upper: 340.0, vsi_lower: 335.0})
    obs1 = make_observation(time=30, **{vsi_upper: 341.0, vsi_lower: 336.0})
    obs2 = make_observation(time=60, **{vsi_upper: 342.0, vsi_lower: 337.0})
    agent.get_state(obs0, 0)
    agent.get_state(obs1, 1)
    agent.get_state(obs2, 2)
    expected = 29260 / 3600 * 2.0
    assert abs(agent.trading_table[0]["real_energy_neg"] - expected) < 0.01


def test_storage_loading_direction_heat_storage(experiment_config):
    agent = _make_storage(experiment_config)
    agent.trading_table[0]["cleared_energy_pos"] = 5.0
    action = agent.set_actions()
    loading_key = "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"
    assert action[loading_key] == 0.0
