from __future__ import annotations

import csv
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
import pytest
from eta_ctrl.envs import BaseEnv, StateConfig

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.mbc_interface import (
    AUTOMATIC_STATE_VARIABLES_PATH,
    HNHT_HNLT_MBC_INTERFACE,
    HNHT_ONLY_MBC_STATE_VARIABLES_PATH,
    SCENARIO_DATA_PATH,
    SCENARIO_SIGNALS,
    SIMULATION_FMU_PATH,
    AgentType,
    Unit,
    VariableRole,
    iter_variables,
)

MBC_STATE_VARIABLES_PATH = (
    Path(__file__).resolve().parents[1] / "eta_heating_networks" / "experiments" / "mbc" / "state_variables.csv"
)
ALGORITHM_MODE_COMPONENTS = (
    "HNHT.CHP1System",
    "HNHT.CHP2System",
    "HNHT.CondensingBoilerSystem",
    "HNHT.VSIStorageSystem",
    "HNLT.HVFASystem",
    "HNLT.OuterCapillaryTubeMats",
    "HNHT_HNLT.HeatExchanger1System",
    "HNHT_HNLT.HeatPump1System",
)
HP_DIAGNOSTIC_OBSERVATIONS = {
    "diagnostic_HP_internal_bAlgorithmPermission": "HNHT_HNLT.HeatPump1System.bAlgorithmPermission",
    "diagnostic_HP_internal_top_selectControlMode_bSetStatusOn": (
        "HNHT_HNLT.HeatPump1System.selectControlMode.bSetStatusOn"
    ),
    "diagnostic_HP_internal_systemFlowControl_bSetStatusOn": (
        "HNHT_HNLT.HeatPump1System.systemFlowControl.bSetStatusOn"
    ),
    "diagnostic_HP_internal_systemFlowControl_component1_bSetStatusOn": (
        "HNHT_HNLT.HeatPump1System.systemFlowControl.bSetStatusOn_Components[1]"
    ),
    "diagnostic_HP_internal_systemFlowControl_component2_bSetStatusOn": (
        "HNHT_HNLT.HeatPump1System.systemFlowControl.bSetStatusOn_Components[2]"
    ),
    "diagnostic_HP_internal_systemFlowControl_component3_bSetStatusOn": (
        "HNHT_HNLT.HeatPump1System.systemFlowControl.bSetStatusOn_Components[3]"
    ),
    "diagnostic_HP_internal_heatPump_bSetStatusOnAutomatic": (
        "HNHT_HNLT.HeatPump1System.HeatPump.bSetStatusOnAutomatic"
    ),
    "diagnostic_HP_internal_heatPump_selectControlMode_bSetStatusOn": (
        "HNHT_HNLT.HeatPump1System.HeatPump.selectControlMode.bSetStatusOn"
    ),
    "diagnostic_HP_internal_heatPump_control_bSetStatusOnAlgorithm": (
        "HNHT_HNLT.HeatPump1System.HeatPump.control.bSetStatusOnAlgorithm"
    ),
    "diagnostic_HP_internal_heatPump_bStatusOn": "HNHT_HNLT.HeatPump1System.HeatPump.bStatusOn",
    "diagnostic_HP_internal_pu242_bSetStatusOnAutomatic": ("HNHT_HNLT.HeatPump1System.PU242.bSetStatusOnAutomatic"),
    "diagnostic_HP_internal_pu242_selectControlMode_bSetStatusOn": (
        "HNHT_HNLT.HeatPump1System.PU242.selectControlMode.bSetStatusOn"
    ),
    "diagnostic_HP_internal_pu242_control_bSetStatusOnAlgorithm": (
        "HNHT_HNLT.HeatPump1System.PU242.control.bSetStatusOnAlgorithm"
    ),
    "diagnostic_HP_internal_pu242_bStatusOn": "HNHT_HNLT.HeatPump1System.PU242.bStatusOn",
    "diagnostic_HP_internal_heatPump_selectLocalControlMode_nControlMode": (
        "HNHT_HNLT.HeatPump1System.HeatPump.selectLocalControlMode.nControlMode"
    ),
    "diagnostic_HP_internal_heatPump_localSetParameters_nControlModeAlgorithm": (
        "HNHT_HNLT.HeatPump1System.HeatPump.localSetParameters.nControlModeAlgorithm"
    ),
    "diagnostic_HP_internal_heatPump_selectSetPoint_fSetPoint": (
        "HNHT_HNLT.HeatPump1System.HeatPump.selectSetPoint.fSetPoint"
    ),
    "diagnostic_HP_internal_heatPump_setSetPoint_fSetPointAlgorithm": (
        "HNHT_HNLT.HeatPump1System.HeatPump.setSetPoint.fSetPointAlgorithm"
    ),
}


HP_PHYSICAL_DIAGNOSTIC_OBSERVATIONS = {
    "diagnostic_HP_internal_controlChiller_bSetStatusOn": (
        "HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.bSetStatusOn"
    ),
    "diagnostic_HP_internal_controlChiller_nControlMode": (
        "HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.nControlMode"
    ),
    "diagnostic_HP_internal_controlChiller_fSetPoint": ("HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.fSetPoint"),
    "diagnostic_HP_internal_controlChiller_fSetPointInternal": (
        "HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.fSetPointInternal"
    ),
    "diagnostic_HP_internal_physical_bStatusOn": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.bStatusOn"
    ),
    "diagnostic_HP_internal_physical_fSetPoint": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.fSetPoint"
    ),
    "diagnostic_HP_internal_physical_fOperatingPoint": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.fOperatingPoint"
    ),
    "diagnostic_HP_internal_conditionCheck_fSetPointInternal": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.conditionCheck.fSetPointInternal"
    ),
    "diagnostic_HP_internal_conditionCheck_T1": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.conditionCheck.T1"
    ),
    "diagnostic_HP_internal_conditionCheck_T2": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.conditionCheck.T2"
    ),
    "diagnostic_HP_internal_conditionCheck_T1_min": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.conditionCheck.T1_min"
    ),
    "diagnostic_HP_internal_conditionCheck_T1_max": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.conditionCheck.T1_max"
    ),
    "diagnostic_HP_internal_conditionCheck_T2_min": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.conditionCheck.T2_min"
    ),
    "diagnostic_HP_internal_conditionCheck_T2_max": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.conditionCheck.T2_max"
    ),
    "diagnostic_HP_internal_physical_status_threshold": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.greaterEqualThreshold.threshold"
    ),
    "diagnostic_HP_internal_physical_rise_time": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.firstOrder.T"
    ),
    "diagnostic_HP_internal_controlChiller_temperature_chiller": (
        "HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.fTemperatureExternal_Chiller"
    ),
    "diagnostic_HP_internal_controlChiller_temperature_heatPump": (
        "HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.fTemperatureExternal_HeatPump"
    ),
    "diagnostic_HP_internal_controlChiller_chiller_controlError": (
        "HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.PID_FeedTemperature_Chiller.controlError"
    ),
    "diagnostic_HP_internal_controlChiller_chiller_output": (
        "HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.PID_FeedTemperature_Chiller.y"
    ),
    "diagnostic_HP_internal_controlChiller_heatPump_controlError": (
        "HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.PID_FeedTemperature_HeatPump.controlError"
    ),
    "diagnostic_HP_internal_controlChiller_heatPump_output": (
        "HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.PID_FeedTemperature_HeatPump.y"
    ),
    "diagnostic_HP_internal_controlChiller_selected_output": (
        "HNHT_HNLT.HeatPump1System.HeatPump.controlChiller.switch.u1"
    ),
    "diagnostic_HP_internal_physical_source_mass_flow": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.port_a.m_flow"
    ),
    "diagnostic_HP_internal_physical_sink_mass_flow": (
        "HNHT_HNLT.HeatPump1System.HeatPump.compressionChiller_Physical.port_a1.m_flow"
    ),
}


def _read_state_variables(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as state_file:
        return {row["name"]: row for row in csv.DictReader(state_file, delimiter=";")}


@pytest.fixture(scope="module")
def state_variables() -> dict[str, dict[str, str]]:
    return _read_state_variables(AUTOMATIC_STATE_VARIABLES_PATH)


@pytest.fixture(scope="module")
def fmu_variables() -> dict[str, dict[str, str | None]]:
    with ZipFile(SIMULATION_FMU_PATH) as fmu_archive:
        model_description = fmu_archive.read("modelDescription.xml")
    root = ElementTree.fromstring(model_description)
    variables: dict[str, dict[str, str | None]] = {}
    for variable in root.findall("./ModelVariables/ScalarVariable"):
        scalar = next(iter(variable))
        variables[variable.attrib["name"]] = {
            "causality": variable.attrib.get("causality"),
            "variability": variable.attrib.get("variability"),
            "scalar_type": scalar.tag.rsplit("}", maxsplit=1)[-1],
            "unit": scalar.attrib.get("unit"),
        }
    return variables


def test_hp_diagnostics_are_read_only_fmu_outputs(
    fmu_variables: dict[str, dict[str, str | None]],
) -> None:
    state_variables = _read_state_variables(MBC_STATE_VARIABLES_PATH)

    assert len(HP_DIAGNOSTIC_OBSERVATIONS) == 18
    for name, ext_id in HP_DIAGNOSTIC_OBSERVATIONS.items():
        row = state_variables[name]
        assert row["ext_id"] == ext_id
        assert row["is_agent_action"] == ""
        assert row["is_agent_observation"] == ""
        assert row["is_ext_input"] == ""
        assert row["is_ext_output"].lower() == "true"
        assert ext_id in fmu_variables


@pytest.mark.parametrize(("name", "ext_id"), HP_PHYSICAL_DIAGNOSTIC_OBSERVATIONS.items())
def test_hp_physical_diagnostics_are_read_only_fmu_outputs(
    name: str,
    ext_id: str,
    fmu_variables: dict[str, dict[str, str | None]],
) -> None:
    row = _read_state_variables(MBC_STATE_VARIABLES_PATH)[name]
    assert row["ext_id"] == ext_id
    assert row["is_ext_output"] == "True"
    for flag in ("is_agent_action", "is_agent_observation", "is_ext_input", "from_scenario"):
        assert row[flag] == ""
    assert ext_id in fmu_variables


def test_hp_physical_command_and_status_alias_chain() -> None:
    with ZipFile(SIMULATION_FMU_PATH) as archive:
        root = ElementTree.fromstring(archive.read("modelDescription.xml"))
    references = {
        variable.attrib["name"]: variable.attrib["valueReference"]
        for variable in root.findall("./ModelVariables/ScalarVariable")
    }
    prefix = "HNHT_HNLT.HeatPump1System.HeatPump."
    alias_groups = (
        ("selectControlMode.bSetStatusOn", "controlChiller.bSetStatusOn"),
        (
            "controlChiller.fSetPointInternal",
            "compressionChiller_Physical.fSetPoint",
            "compressionChiller_Physical.firstOrder.u",
        ),
        (
            "compressionChiller_Physical.fOperatingPoint",
            "compressionChiller_Physical.firstOrder.y",
            "compressionChiller_Physical.conditionCheck.fSetPoint",
            "compressionChiller_Physical.greaterEqualThreshold.u",
        ),
        ("bStatusOn", "compressionChiller_Physical.bStatusOn", "compressionChiller_Physical.greaterEqualThreshold.y"),
        ("compressionChiller_Physical.conditionCheck.T1", "compressionChiller_Physical.temperature_cool_in.T"),
        ("compressionChiller_Physical.conditionCheck.T2", "compressionChiller_Physical.temperature_heat_in.T"),
        ("controlChiller.fTemperatureExternal_Chiller", "fromKelvin1.Celsius"),
        ("controlChiller.fTemperatureExternal_HeatPump", "fromKelvin.Celsius"),
    )
    for group in alias_groups:
        assert len({references[prefix + suffix] for suffix in group}) == 1


@pytest.mark.parametrize("component", ALGORITHM_MODE_COMPONENTS)
def test_algorithm_mode_uses_existing_hnht_scenario_activation_pattern(
    component: str,
    fmu_variables: dict[str, dict[str, str | None]],
) -> None:
    ext_id = f"{component}.control.bAlgorithmModeActivated"
    name = ext_id.replace(".", "_")
    row = _read_state_variables(MBC_STATE_VARIABLES_PATH)[name]
    reference = _read_state_variables(HNHT_ONLY_MBC_STATE_VARIABLES_PATH)[
        "HNHT_CHP1System_control_bAlgorithmModeActivated"
    ]

    assert row["ext_id"] == ext_id
    assert {key: value for key, value in row.items() if key not in {"name", "ext_id"}} == {
        key: value for key, value in reference.items() if key not in {"name", "ext_id"}
    }
    assert row["is_agent_action"] == ""
    assert row["is_agent_observation"] == ""
    assert row["is_ext_input"] == "True"
    assert row["from_scenario"] == "True"
    assert row["scenario_id"] == "bsetstatusonalgorithm"
    assert fmu_variables[ext_id] == {
        "causality": "parameter",
        "variability": "tunable",
        "scalar_type": "Real",
        "unit": None,
    }


@pytest.mark.parametrize("scenario_activation", [0.0, 1.0])
def test_state_config_forwards_activation_without_changing_actions_or_permissions(
    scenario_activation: float,
) -> None:
    config = StateConfig.from_file(
        root_path=MBC_STATE_VARIABLES_PATH.parent,
        filename=MBC_STATE_VARIABLES_PATH.name,
    )
    activation_names = {
        f"{component}.control.bAlgorithmModeActivated".replace(".", "_") for component in ALGORITHM_MODE_COMPONENTS
    }
    assert len(config.actions) == 16
    assert activation_names <= set(config.ext_inputs)
    assert activation_names.isdisjoint(config.actions)
    assert activation_names.isdisjoint(config.observations)
    state = {name: np.array([0.0]) for name in config.ext_inputs}
    for name in activation_names:
        assert config.vars[name].from_scenario
        assert config.vars[name].scenario_id == "bsetstatusonalgorithm"
        state[name] = np.array([scenario_activation])

    environment = SimpleNamespace(state_config=config, state=state)
    inputs = BaseEnv.get_external_inputs(environment)

    for component in ALGORITHM_MODE_COMPONENTS:
        assert inputs[f"{component}.control.bAlgorithmModeActivated"] == scenario_activation
        assert inputs[f"{component}.control.bSetStatusOnAlgorithm"] == 0.0
    assert not any("bAlgorithmPermission" in name for name in inputs)


def test_local_scenario_supplies_algorithm_mode_activation() -> None:
    if not SCENARIO_DATA_PATH.exists():
        pytest.skip("External HNHT/HNLT scenario CSV is intentionally not versioned")
    with SCENARIO_DATA_PATH.open(encoding="utf-8-sig", newline="") as scenario_file:
        first_row = next(csv.DictReader(scenario_file, delimiter=";"))
    assert float(first_row["bsetstatusonalgorithm"]) == 1.0


def test_hnht_only_activation_entries_remain_scenario_driven() -> None:
    state_variables = _read_state_variables(HNHT_ONLY_MBC_STATE_VARIABLES_PATH)
    for component in ALGORITHM_MODE_COMPONENTS[:4]:
        name = f"{component}.control.bAlgorithmModeActivated".replace(".", "_")
        row = state_variables[name]
        assert row["is_agent_action"] == ""
        assert row["is_ext_input"] == "True"
        assert row["from_scenario"] == "True"
        assert row["scenario_id"] == "bsetstatusonalgorithm"


def test_contract_covers_planned_hnht_hnlt_agents() -> None:
    assert set(HNHT_HNLT_MBC_INTERFACE) == {
        "CHP1",
        "CHP2",
        "CB",
        "VSI",
        "HNHTBuffer",
        "StaticHeating",
        "CentralMachineHeating",
        "HEX1",
        "HP1",
        "HNLTBuffer",
        "HVFA",
        "OCTM",
        "CentralMachineSupply",
        "Compressor",
        "UnderfloorHeating",
        "InnerCapillaryTubeMats",
    }
    assert HNHT_HNLT_MBC_INTERFACE["OCTM"].agent_type is AgentType.CONVERTER
    assert HNHT_HNLT_MBC_INTERFACE["HEX1"].agent_type is AgentType.HEAT_EXCHANGER
    assert HNHT_HNLT_MBC_INTERFACE["HP1"].agent_type is AgentType.HEAT_PUMP


def test_all_contract_states_are_declared_and_match_fmu_ids(
    state_variables: dict[str, dict[str, str]],
    fmu_variables: dict[str, dict[str, str | None]],
) -> None:
    for variable in iter_variables():
        if variable.role is VariableRole.ACTION:
            continue
        row = state_variables[variable.name]
        assert row["ext_id"] == variable.ext_id
        assert variable.ext_id in fmu_variables
        assert fmu_variables[variable.ext_id]["scalar_type"] == variable.scalar_type


def test_all_algorithm_actions_are_tunable_real_fmu_parameters(
    fmu_variables: dict[str, dict[str, str | None]],
) -> None:
    actions = [variable for variable in iter_variables() if variable.role is VariableRole.ACTION]
    assert actions
    for action in actions:
        metadata = fmu_variables[action.ext_id]
        assert metadata == {
            "causality": "parameter",
            "variability": "tunable",
            "scalar_type": "Real",
            "unit": None,
        }


@pytest.mark.parametrize(
    ("component", "expected_action_suffixes"),
    [
        ("VSI", {"control.bSetStatusOnAlgorithm", "localSetParameters.bLoadingAlgorithm"}),
        ("HVFA", {"control.bSetStatusOnAlgorithm", "localSetParameters.bLoadingAlgorithm"}),
        ("HEX1", {"control.bSetStatusOnAlgorithm", "setSetPoint.fSetPointAlgorithm"}),
        ("HP1", {"control.bSetStatusOnAlgorithm", "setSetPoint.fSetPointAlgorithm"}),
        ("OCTM", {"control.bSetStatusOnAlgorithm", "setSetPoint.fSetPointAlgorithm"}),
    ],
)
def test_specialized_components_expose_required_actions(
    component: str,
    expected_action_suffixes: set[str],
) -> None:
    actions = HNHT_HNLT_MBC_INTERFACE[component].actions
    assert {".".join(action.ext_id.split(".")[-2:]) for action in actions} == expected_action_suffixes


def test_both_system_operators_have_upper_and_lower_buffer_states() -> None:
    for component in ("HNHTBuffer", "HNLTBuffer"):
        state_names = {state.name for state in HNHT_HNLT_MBC_INTERFACE[component].states}
        assert any("fUpperTemperature" in name for name in state_names)
        assert any("fLowerTemperature" in name for name in state_names)


def test_six_consumer_scenario_signals_are_declared(state_variables: dict[str, dict[str, str]]) -> None:
    assert {signal.scenario_id for signal in SCENARIO_SIGNALS.values()} == {
        "static_heating_thermal_load",
        "hnht_central_machine_heating_thermal_load",
        "hnlt_central_machine_supply_thermal_load",
        "compressor_thermal_load",
        "underfloor_heating_thermal_load",
        "inner_capillary_tube_mats_thermal_load",
    }
    for signal in SCENARIO_SIGNALS.values():
        row = state_variables[signal.name]
        assert row["from_scenario"].lower() == "true"
        assert row["scenario_id"] == signal.scenario_id


def test_local_scenario_data_contains_contract_signals() -> None:
    if not SCENARIO_DATA_PATH.exists():
        pytest.skip("External HNHT/HNLT scenario CSV is intentionally not versioned")
    with SCENARIO_DATA_PATH.open(encoding="utf-8-sig", newline="") as scenario_file:
        header = next(csv.reader(scenario_file, delimiter=";"))
    assert {signal.scenario_id for signal in SCENARIO_SIGNALS.values()} <= set(header)


def test_contract_units_and_binary_types_are_explicit() -> None:
    variables = iter_variables()
    assert {variable.unit for variable in variables} <= set(Unit)
    for variable in variables:
        if variable.unit is Unit.BINARY and variable.role is VariableRole.STATE:
            assert variable.scalar_type == "Boolean"
        if variable.role is VariableRole.ACTION:
            assert variable.scalar_type == "Real"
    assert HNHT_HNLT_MBC_INTERFACE["HP1"].actions[1].unit is Unit.KELVIN


def test_existing_hnht_mbc_action_interface_is_preserved() -> None:
    hnht_only_actions = {
        row["ext_id"]
        for row in _read_state_variables(HNHT_ONLY_MBC_STATE_VARIABLES_PATH).values()
        if row["is_agent_action"].lower() == "true"
    }
    contract_hnht_actions = {
        action.ext_id
        for component_name in ("CHP1", "CHP2", "CB", "VSI")
        for action in HNHT_HNLT_MBC_INTERFACE[component_name].actions
    }
    assert contract_hnht_actions <= hnht_only_actions
