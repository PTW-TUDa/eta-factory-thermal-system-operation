from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime

import numpy as np
import pytest
from eta_ctrl.config import ConfigPaths
from eta_ctrl.core import RunInfo
from eta_ctrl.envs import StateConfig, StateVar
from eta_ctrl.timeseries.scenario_manager import ConfigCsvScenario, CsvScenarioManager

from eta_factory_thermal_system_operation.eta_heating_networks.environment.eta_heating_networks_sim import (
    HeatingNetworks,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.mbc_interface import (
    AUTOMATIC_STATE_VARIABLES_PATH,
    HNHT_HNLT_MBC_INTERFACE,
    SCENARIO_DATA_PATH,
    SIMULATION_FMU_PATH,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT

SAMPLE_TIME_SECONDS = 180
EPISODE_STEPS = 20
AUTOMATIC_CONFIG_PATH = HEATING_NETWORKS_ROOT / "experiments" / "automatic" / "config.json"
OCTM_HEAT_FLOW = "HNLT_OuterCapillaryTubeMats_WMZ235_sensorState_fHeatFlowRate"
OCTM_STATUS = "HNLT_OuterCapillaryTubeMats_controlState_bStatusOn"
HNLT_LOWER_TEMPERATURE = "HNLT_localState_fLowerTemperature"
HNLT_UPPER_TEMPERATURE = "HNLT_localState_fUpperTemperature"

TEST_COMPONENTS = ("OCTM", "VSI", "HVFA", "HEX1", "HP1")
TEST_ACTIONS = tuple(action for component in TEST_COMPONENTS for action in HNHT_HNLT_MBC_INTERFACE[component].actions)
PROBE_NAMES = {action.name: f"probe_{action.name}" for action in TEST_ACTIONS}
INTERNAL_ACTION_SIGNALS = {
    "HNLT_OuterCapillaryTubeMats_control_bSetStatusOnAlgorithm": (
        "HNLT.OuterCapillaryTubeMats.control.control1.bSetStatusOnAlgorithm"
    ),
    "HNLT_OuterCapillaryTubeMats_setSetPoint_fSetPointAlgorithm": (
        "HNLT.OuterCapillaryTubeMats.setSetPoint.setSetPoint1.fSetPointAlgorithm"
    ),
    "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm": (
        "HNHT.VSIStorageSystem.control.control1.bSetStatusOnAlgorithm"
    ),
    "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm": (
        "HNHT.VSIStorageSystem.localSetParameters.localSetParameters1.bLoadingAlgorithm"
    ),
    "HNLT_HVFASystem_control_bSetStatusOnAlgorithm": "HNLT.HVFASystem.control.control1.bSetStatusOnAlgorithm",
    "HNLT_HVFASystem_localSetParameters_bLoadingAlgorithm": (
        "HNLT.HVFASystem.localSetParameters.localSetParameters1.bLoadingAlgorithm"
    ),
    "HNHT_HNLT_HeatExchanger1System_control_bSetStatusOnAlgorithm": (
        "HNHT_HNLT.HeatExchanger1System.control.control1.bSetStatusOnAlgorithm"
    ),
    "HNHT_HNLT_HeatExchanger1System_setSetPoint_fSetPointAlgorithm": (
        "HNHT_HNLT.HeatExchanger1System.setSetPoint.setSetPoint1.fSetPointAlgorithm"
    ),
    "HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm": (
        "HNHT_HNLT.HeatPump1System.control.control1.bSetStatusOnAlgorithm"
    ),
    "HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm": (
        "HNHT_HNLT.HeatPump1System.setSetPoint.setSetPoint1.fSetPointAlgorithm"
    ),
}
INTERNAL_PROBE_NAMES = {name: f"probe_internal_{name}" for name in INTERNAL_ACTION_SIGNALS}


def _runtime_state_config() -> StateConfig:
    automatic = StateConfig.from_file(
        root_path=HEATING_NETWORKS_ROOT,
        filename=str(AUTOMATIC_STATE_VARIABLES_PATH.relative_to(HEATING_NETWORKS_ROOT)),
    )
    runtime_variables = list(automatic.vars.values())
    for action in TEST_ACTIONS:
        runtime_variables.extend(
            (
                StateVar(
                    name=action.name,
                    ext_id=action.ext_id,
                    is_agent_action=True,
                    is_ext_input=True,
                    low_value=0,
                    high_value=400 if "HeatPump1System_setSetPoint" in action.name else 100,
                ),
                StateVar(
                    name=PROBE_NAMES[action.name],
                    ext_id=action.ext_id,
                    is_ext_output=True,
                ),
            )
        )
    runtime_variables.extend(
        StateVar(name=INTERNAL_PROBE_NAMES[name], ext_id=ext_id, is_ext_output=True)
        for name, ext_id in INTERNAL_ACTION_SIGNALS.items()
    )
    return StateConfig(*runtime_variables)


@pytest.fixture(scope="module")
def runtime_environment(tmp_path_factory: pytest.TempPathFactory) -> Iterator[HeatingNetworks]:
    if not SIMULATION_FMU_PATH.exists():
        pytest.skip("HNHT/HNLT FMU is not available")
    if not SCENARIO_DATA_PATH.exists():
        pytest.skip("External HNHT/HNLT scenario CSV is intentionally not versioned")

    config = json.loads(AUTOMATIC_CONFIG_PATH.read_text(encoding="utf-8"))
    settings = config["settings"]
    scenario_manager = CsvScenarioManager(
        scenario_configs=[
            ConfigCsvScenario(
                **scenario_config,
                scenarios_path=SCENARIO_DATA_PATH.parent,
                rename_cols={"eta_without_hnht_electric_power": "eta_without_hnht_hnlt_electric_power"},
            )
            for scenario_config in settings["scenario_files"]
        ],
        start_time=datetime.fromisoformat("2024-11-01 00:00"),
        end_time=datetime.fromisoformat("2024-11-02 00:00"),
        total_time=SAMPLE_TIME_SECONDS * (EPISODE_STEPS + 1),
        resample_time=SAMPLE_TIME_SECONDS,
        use_random_time_slice=False,
    )
    results_path = tmp_path_factory.mktemp("hnht_hnlt_runtime_fmu")
    run_info = RunInfo(
        series="runtime_fmu_actions",
        name="smoke",
        description="Local live=False HNHT/HNLT FMU integration test",
        root_path=results_path.parent,
        paths=ConfigPaths(
            results_relpath=results_path.name,
            scenarios_relpath=SCENARIO_DATA_PATH.parent,
        ),
    )
    run_info.create_results_folders()
    environment_settings = dict(settings["environment"])
    environment_settings["fmu_parameters_path"] = str(
        HEATING_NETWORKS_ROOT.parent.parent / environment_settings["fmu_parameters_path"]
    )
    environment_settings["state_config"] = _runtime_state_config()
    environment = HeatingNetworks(
        env_id=1,
        run_info=run_info,
        verbose=0,
        callback=None,
        seed=123,
        sampling_time=SAMPLE_TIME_SECONDS,
        episode_duration=SAMPLE_TIME_SECONDS * EPISODE_STEPS,
        scenario_manager=scenario_manager,
        **environment_settings,
    )
    environment.reset(seed=123)
    try:
        yield environment
    finally:
        environment.close()


def _action_vector(**overrides: float) -> np.ndarray:
    values = {
        "HNLT_OuterCapillaryTubeMats_control_bSetStatusOnAlgorithm": 1.0,
        "HNLT_OuterCapillaryTubeMats_setSetPoint_fSetPointAlgorithm": 15.0,
        "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm": 1.0,
        "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm": 1.0,
        "HNLT_HVFASystem_control_bSetStatusOnAlgorithm": 1.0,
        "HNLT_HVFASystem_localSetParameters_bLoadingAlgorithm": 1.0,
        "HNHT_HNLT_HeatExchanger1System_control_bSetStatusOnAlgorithm": 1.0,
        "HNHT_HNLT_HeatExchanger1System_setSetPoint_fSetPointAlgorithm": 44.0,
        "HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm": 1.0,
        "HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm": 338.15,
    }
    values.update(overrides)
    return np.asarray([values[action.name] for action in TEST_ACTIONS], dtype=np.float64)


def _probe(environment: HeatingNetworks, action_name: str) -> float:
    return float(environment.state[PROBE_NAMES[action_name]].item())


def _internal_probe(environment: HeatingNetworks, action_name: str) -> float:
    return float(environment.state[INTERNAL_PROBE_NAMES[action_name]].item())


def test_tunable_algorithm_parameters_remain_set_after_fmu_steps(runtime_environment: HeatingNetworks) -> None:
    environment = runtime_environment
    first_action = _action_vector()
    _, _, terminated, truncated, _ = environment.step(first_action)

    assert not terminated
    assert not truncated
    for action, expected in zip(TEST_ACTIONS, first_action, strict=True):
        assert _probe(environment, action.name) == pytest.approx(expected)

    second_action = _action_vector(
        HNLT_OuterCapillaryTubeMats_setSetPoint_fSetPointAlgorithm=17.0,
        HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm=0.0,
        HNLT_HVFASystem_localSetParameters_bLoadingAlgorithm=0.0,
    )
    _, _, terminated, truncated, _ = environment.step(second_action)

    assert not terminated
    assert not truncated
    for action, expected in zip(TEST_ACTIONS, second_action, strict=True):
        assert _probe(environment, action.name) == pytest.approx(expected)


def test_contract_actions_propagate_to_internal_control_signals(runtime_environment: HeatingNetworks) -> None:
    environment = runtime_environment
    environment.reset(seed=123)
    action = _action_vector()
    environment.step(action)
    propagated = np.asarray([_internal_probe(environment, item.name) for item in TEST_ACTIONS])

    np.testing.assert_allclose(propagated, action)


def test_octm_heat_flow_sign_during_active_cooling(runtime_environment: HeatingNetworks) -> None:
    environment = runtime_environment
    for storage_layer in ("upper", "mid", "lower"):
        setattr(environment, f"hnlt_buffer_storage_{storage_layer}_init_range", (52.0, 52.0))
    environment.reset(seed=124)
    observations: list[dict[str, float]] = []

    for _ in range(18):
        _, _, terminated, truncated, _ = environment.step(_action_vector())
        assert not terminated
        assert not truncated
        observations.append(
            {
                "status": float(environment.state[OCTM_STATUS].item()),
                "algorithm_permission": float(
                    environment.state["Strategy_localState_bAlgorithmPermission_HNLT"].item()
                ),
                "setpoint": _probe(
                    environment,
                    "HNLT_OuterCapillaryTubeMats_setSetPoint_fSetPointAlgorithm",
                ),
                "heat_flow": float(environment.state[OCTM_HEAT_FLOW].item()),
                "hnlt_lower_temperature": float(environment.state[HNLT_LOWER_TEMPERATURE].item()),
                "hnlt_upper_temperature": float(environment.state[HNLT_UPPER_TEMPERATURE].item()),
            }
        )

    active = [sample for sample in observations if sample["status"] > 0.5 and abs(sample["heat_flow"]) > 0.1]
    assert active, f"OCTM did not reach an active heat-transfer state: {observations}"
    assert any(sample["algorithm_permission"] > 0.5 for sample in active), active
    assert all(sample["heat_flow"] > 0 for sample in active), active
