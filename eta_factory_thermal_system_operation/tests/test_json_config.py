from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.consumer import ConsumerAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.converter import ConverterAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.market import MarketAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.storage import StorageAgent
from eta_factory_thermal_system_operation.eta_hnht_only.market_based_system.components.system_operator import (
    SystemOperatorAgent,
)

AGENT_CLASSES = {
    "market": MarketAgent,
    "converter": ConverterAgent,
    "storage": StorageAgent,
    "consumer": ConsumerAgent,
    "system_operator": SystemOperatorAgent,
}


def test_json_config_loads_all_agents(agents_config):
    exp = agents_config["environment_specific"]
    agents = agents_config["agents"]
    assert len(agents) == 9
    for agent_def in agents:
        cls = AGENT_CLASSES[agent_def["type"]]
        obj = cls(agent_def["name"], agent_def["type"], agent_def["config"], exp)
        obj.setup_agent()
        assert obj.return_agent_type() == agent_def["type"]


def test_json_config_has_expected_agent_names(agents_config):
    names = {a["name"] for a in agents_config["agents"]}
    expected = {
        "HNHT",
        "BufferStorage_HNHT",
        "VSIStorageSystem",
        "CHP1System",
        "CHP2System",
        "CondensingBoilerSystem",
        "StaticHeatingSystem",
        "CentralMachineHeatingSystem",
        "HeatExchanger1System",
    }
    assert names == expected


def test_json_config_sampling_time_is_180(agents_config):
    assert agents_config["environment_specific"]["sampling_time"] == 180


def test_json_config_power_controlled(agents_config):
    """Config uses power-controlled mode for temperature-boundary strategy."""
    assert agents_config["environment_specific"]["is_power_controlled"] is True
