from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT

AUTOMATIC_STATE_VARIABLES_PATH = HEATING_NETWORKS_ROOT / "experiments" / "automatic" / "state_variables.csv"
HNHT_ONLY_MBC_STATE_VARIABLES_PATH = (
    HEATING_NETWORKS_ROOT.parent / "eta_hnht_only" / "experiments" / "mbc" / "state_variables.csv"
)
SIMULATION_FMU_PATH = HEATING_NETWORKS_ROOT / "environment" / "eta_heating_networks.fmu"
SCENARIO_DATA_PATH = HEATING_NETWORKS_ROOT / "data" / "ETAFactory_HNHT_HNLT_ScenarioData.csv"


class AgentType(StrEnum):
    CONVERTER = "converter"
    CONSUMER = "consumer"
    STORAGE = "storage"
    SYSTEM_OPERATOR = "system_operator"
    HEAT_EXCHANGER = "heat_exchanger"
    HEAT_PUMP = "heat_pump"


class Market(StrEnum):
    HNHT = "HNHT"
    HNLT = "HNLT"
    HNHT_HNLT = "HNHT+HNLT"


class VariableRole(StrEnum):
    ACTION = "action"
    STATE = "state"
    SCENARIO = "scenario"


class Unit(StrEnum):
    BINARY = "1"
    CELSIUS = "degC"
    KELVIN = "K"
    KILOWATT = "kW"


@dataclass(frozen=True, slots=True)
class VariableContract:
    name: str
    ext_id: str
    role: VariableRole
    scalar_type: str
    unit: Unit
    sign: str
    scenario_id: str | None = None


@dataclass(frozen=True, slots=True)
class ComponentContract:
    agent_type: AgentType
    market: Market
    states: tuple[VariableContract, ...]
    actions: tuple[VariableContract, ...]
    market_sign: str


def _state(name: str, ext_id: str, unit: Unit, sign: str, scalar_type: str = "Real") -> VariableContract:
    return VariableContract(name, ext_id, VariableRole.STATE, scalar_type, unit, sign)


def _action(name: str, ext_id: str, unit: Unit) -> VariableContract:
    sign = "1=on" if "bSetStatusOn" in name else "1=loading" if "bLoading" in name else "setpoint"
    # Dymola exports these semantically binary controls as tunable Real parameters.
    return VariableContract(name, ext_id, VariableRole.ACTION, "Real", unit, sign)


def _scenario(name: str, ext_id: str, scenario_id: str, sign: str) -> VariableContract:
    return VariableContract(name, ext_id, VariableRole.SCENARIO, "Real", Unit.KILOWATT, sign, scenario_id)


HNHT_LOWER = _state(
    "HNHT_localState_fLowerTemperature", "HNHT.localState.fLowerTemperature", Unit.CELSIUS, "temperature"
)
HNHT_UPPER = _state(
    "HNHT_localState_fUpperTemperature", "HNHT.localState.fUpperTemperature", Unit.CELSIUS, "temperature"
)
HNLT_LOWER = _state(
    "HNLT_localState_fLowerTemperature", "HNLT.localState.fLowerTemperature", Unit.CELSIUS, "temperature"
)
HNLT_UPPER = _state(
    "HNLT_localState_fUpperTemperature", "HNLT.localState.fUpperTemperature", Unit.CELSIUS, "temperature"
)

SCENARIO_SIGNALS = {
    "StaticHeating": _scenario(
        "fHeatFlowRate_StaticHeating",
        "fHeatFlowRate_StaticHeating",
        "static_heating_thermal_load",
        "negative=heat withdrawal/buy",
    ),
    "CentralMachineHeating": _scenario(
        "fHeatFlowRate_CentralMachineHeating_HNHT",
        "fHeatFlowRate_CentralMachineHeatingHNHT",
        "hnht_central_machine_heating_thermal_load",
        "negative=heat withdrawal/buy",
    ),
    "CentralMachineSupply": _scenario(
        "fHeatFlowRate_CentralMachineSupply_HNLT",
        "fHeatFlowRate_CentralMachineSupplyHNLT",
        "hnlt_central_machine_supply_thermal_load",
        "positive=heat injection/sell",
    ),
    "Compressor": _scenario(
        "fHeatFlowRate_Compressor",
        "fHeatFlowRate_Compressor",
        "compressor_thermal_load",
        "positive=heat injection/sell; negative=withdrawal/buy",
    ),
    "UnderfloorHeating": _scenario(
        "fHeatFlowRate_UnderfloorHeating",
        "fHeatFlowRate_UnderfloorHeating",
        "underfloor_heating_thermal_load",
        "negative=heat withdrawal/buy",
    ),
    "InnerCapillaryTubeMats": _scenario(
        "fHeatFlowRate_InnerCapillaryTubeMats",
        "fHeatFlowRate_InnerCapillaryTubeMats",
        "inner_capillary_tube_mats_thermal_load",
        "negative=heat withdrawal/buy",
    ),
}

HNHT_HNLT_MBC_INTERFACE = {
    "CHP1": ComponentContract(
        AgentType.CONVERTER,
        Market.HNHT,
        (
            HNHT_LOWER,
            _state(
                "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate",
                "HNHT.CHP1System.WMZ32x.sensorState.fHeatFlowRate",
                Unit.KILOWATT,
                "positive=heat injection/sell",
            ),
            _state("HNHT_CHP1System_P_el", "HNHT.CHP1System.P_el", Unit.KILOWATT, "negative=generation"),
            _state("HNHT_CHP1System_P_gas", "HNHT.CHP1System.P_gas", Unit.KILOWATT, "positive=consumption"),
            _state("HNHT_CHP1System_CHP_bStatusOn", "HNHT.CHP1System.CHP.bStatusOn", Unit.BINARY, "1=on", "Boolean"),
        ),
        (
            _action(
                "HNHT_CHP1System_control_bSetStatusOnAlgorithm",
                "HNHT.CHP1System.control.bSetStatusOnAlgorithm",
                Unit.BINARY,
            ),
            _action(
                "HNHT_CHP1System_setSetPoint_fSetPointAlgorithm",
                "HNHT.CHP1System.setSetPoint.fSetPointAlgorithm",
                Unit.CELSIUS,
            ),
        ),
        "heat injection=sell",
    ),
    "CHP2": ComponentContract(
        AgentType.CONVERTER,
        Market.HNHT,
        (
            HNHT_LOWER,
            _state(
                "HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate",
                "HNHT.CHP2System.WMZ32x.sensorState.fHeatFlowRate",
                Unit.KILOWATT,
                "positive=heat injection/sell",
            ),
            _state("HNHT_CHP2System_P_el", "HNHT.CHP2System.P_el", Unit.KILOWATT, "negative=generation"),
            _state("HNHT_CHP2System_P_gas", "HNHT.CHP2System.P_gas", Unit.KILOWATT, "positive=consumption"),
            _state("HNHT_CHP2System_CHP_bStatusOn", "HNHT.CHP2System.CHP.bStatusOn", Unit.BINARY, "1=on", "Boolean"),
        ),
        (
            _action(
                "HNHT_CHP2System_control_bSetStatusOnAlgorithm",
                "HNHT.CHP2System.control.bSetStatusOnAlgorithm",
                Unit.BINARY,
            ),
            _action(
                "HNHT_CHP2System_setSetPoint_fSetPointAlgorithm",
                "HNHT.CHP2System.setSetPoint.fSetPointAlgorithm",
                Unit.CELSIUS,
            ),
        ),
        "heat injection=sell",
    ),
    "CB": ComponentContract(
        AgentType.CONVERTER,
        Market.HNHT,
        (
            HNHT_LOWER,
            _state(
                "HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate",
                "HNHT.CondensingBoilerSystem.WMZ331.sensorState.fHeatFlowRate",
                Unit.KILOWATT,
                "positive=heat injection/sell",
            ),
            _state(
                "HNHT_CondensingBoilerSystem_P_gas",
                "HNHT.CondensingBoilerSystem.P_gas",
                Unit.KILOWATT,
                "positive=consumption",
            ),
            _state(
                "HNHT_CondensingBoilerSystem_controlState_bStatusOn",
                "HNHT.CondensingBoilerSystem.controlState.bStatusOn",
                Unit.BINARY,
                "1=on",
                "Boolean",
            ),
        ),
        (
            _action(
                "HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm",
                "HNHT.CondensingBoilerSystem.control.bSetStatusOnAlgorithm",
                Unit.BINARY,
            ),
            _action(
                "HNHT_CondensingBoilerSystem_setSetPoint_fSetPointAlgorithm",
                "HNHT.CondensingBoilerSystem.setSetPoint.fSetPointAlgorithm",
                Unit.CELSIUS,
            ),
        ),
        "heat injection=sell",
    ),
    "VSI": ComponentContract(
        AgentType.STORAGE,
        Market.HNHT,
        (
            _state(
                "HNHT_VSIStorageSystem_VSIStorage_localState_fLowerTemperature",
                "HNHT.VSIStorageSystem.VSIStorage.localState.fLowerTemperature",
                Unit.CELSIUS,
                "temperature",
            ),
            _state(
                "HNHT_VSIStorageSystem_VSIStorage_localState_fUpperTemperature",
                "HNHT.VSIStorageSystem.VSIStorage.localState.fUpperTemperature",
                Unit.CELSIUS,
                "temperature",
            ),
            _state(
                "HNHT_VSIStorageSystem_WMZ305_sensorState_fHeatFlowRate",
                "HNHT.VSIStorageSystem.WMZ305.sensorState.fHeatFlowRate",
                Unit.KILOWATT,
                "mode-dependent",
            ),
            _state(
                "HNHT_VSIStorageSystem_controlState_bStatusOn",
                "HNHT.VSIStorageSystem.controlState.bStatusOn",
                Unit.BINARY,
                "1=on",
                "Boolean",
            ),
        ),
        (
            _action(
                "HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm",
                "HNHT.VSIStorageSystem.control.bSetStatusOnAlgorithm",
                Unit.BINARY,
            ),
            _action(
                "HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm",
                "HNHT.VSIStorageSystem.localSetParameters.bLoadingAlgorithm",
                Unit.BINARY,
            ),
        ),
        "loading=buy; unloading=sell",
    ),
    "HNHTBuffer": ComponentContract(
        AgentType.SYSTEM_OPERATOR,
        Market.HNHT,
        (HNHT_LOWER, HNHT_UPPER),
        (),
        "temperature deficit=buy; surplus=sell",
    ),
    "HEX1": ComponentContract(
        AgentType.HEAT_EXCHANGER,
        Market.HNHT_HNLT,
        (
            HNHT_LOWER,
            HNHT_UPPER,
            HNLT_LOWER,
            HNLT_UPPER,
            _state(
                "HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate",
                "HNHT_HNLT.HeatExchanger1System.WMZ215.sensorState.fHeatFlowRate",
                Unit.KILOWATT,
                "HNLT-side transferred heat",
            ),
            _state(
                "HNHT_HNLT_HeatExchanger1System_controlState_bStatusOn",
                "HNHT_HNLT.HeatExchanger1System.controlState.bStatusOn",
                Unit.BINARY,
                "1=on",
                "Boolean",
            ),
        ),
        (
            _action(
                "HNHT_HNLT_HeatExchanger1System_control_bSetStatusOnAlgorithm",
                "HNHT_HNLT.HeatExchanger1System.control.bSetStatusOnAlgorithm",
                Unit.BINARY,
            ),
            _action(
                "HNHT_HNLT_HeatExchanger1System_setSetPoint_fSetPointAlgorithm",
                "HNHT_HNLT.HeatExchanger1System.setSetPoint.fSetPointAlgorithm",
                Unit.CELSIUS,
            ),
        ),
        "buy HNHT heat; sell HNLT heat",
    ),
    "HP1": ComponentContract(
        AgentType.HEAT_PUMP,
        Market.HNHT_HNLT,
        (
            HNHT_LOWER,
            HNHT_UPPER,
            HNLT_LOWER,
            HNLT_UPPER,
            _state(
                "HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate",
                "HNHT_HNLT.HeatPump1System.WMZ342.sensorState.fHeatFlowRate",
                Unit.KILOWATT,
                "HNHT-side heat injection",
            ),
            _state(
                "HNHT_HNLT_HeatPump1System_P_el",
                "HNHT_HNLT.HeatPump1System.P_el",
                Unit.KILOWATT,
                "positive=consumption",
            ),
            _state(
                "HNHT_HNLT_HeatPump1System_controlState_bStatusOn",
                "HNHT_HNLT.HeatPump1System.controlState.bStatusOn",
                Unit.BINARY,
                "1=on",
                "Boolean",
            ),
        ),
        (
            _action(
                "HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm",
                "HNHT_HNLT.HeatPump1System.control.bSetStatusOnAlgorithm",
                Unit.BINARY,
            ),
            _action(
                "HNHT_HNLT_HeatPump1System_setSetPoint_fSetPointAlgorithm",
                "HNHT_HNLT.HeatPump1System.setSetPoint.fSetPointAlgorithm",
                Unit.KELVIN,
            ),
        ),
        "buy HNLT heat; sell HNHT heat; electricity is exogenous",
    ),
    "HNLTBuffer": ComponentContract(
        AgentType.SYSTEM_OPERATOR,
        Market.HNLT,
        (HNLT_LOWER, HNLT_UPPER),
        (),
        "temperature deficit=buy; surplus=sell",
    ),
    "HVFA": ComponentContract(
        AgentType.STORAGE,
        Market.HNLT,
        (
            _state(
                "HNLT_HVFASystem_localStorageState_fLowerTemperature",
                "HNLT.HVFASystem.localStorageState.fLowerTemperature",
                Unit.CELSIUS,
                "temperature",
            ),
            _state(
                "HNLT_HVFASystem_localStorageState_fUpperTemperature",
                "HNLT.HVFASystem.localStorageState.fUpperTemperature",
                Unit.CELSIUS,
                "temperature",
            ),
            _state(
                "HNLT_HVFASystem_WMZx05_sensorState_fHeatFlowRate",
                "HNLT.HVFASystem.WMZx05.sensorState.fHeatFlowRate",
                Unit.KILOWATT,
                "network-side heat flow",
            ),
            _state(
                "HNLT_HVFASystem_WMZ7x0_sensorState_fHeatFlowRate",
                "HNLT.HVFASystem.WMZ7x0.sensorState.fHeatFlowRate",
                Unit.KILOWATT,
                "storage-side heat flow",
            ),
            _state(
                "HNLT_HVFASystem_controlState_bStatusOn",
                "HNLT.HVFASystem.controlState.bStatusOn",
                Unit.BINARY,
                "1=on",
                "Boolean",
            ),
        ),
        (
            _action(
                "HNLT_HVFASystem_control_bSetStatusOnAlgorithm",
                "HNLT.HVFASystem.control.bSetStatusOnAlgorithm",
                Unit.BINARY,
            ),
            _action(
                "HNLT_HVFASystem_localSetParameters_bLoadingAlgorithm",
                "HNLT.HVFASystem.localSetParameters.bLoadingAlgorithm",
                Unit.BINARY,
            ),
        ),
        "loading=buy; unloading=sell",
    ),
    "OCTM": ComponentContract(
        AgentType.CONVERTER,
        Market.HNLT,
        (
            HNLT_LOWER,
            HNLT_UPPER,
            _state("T_ambient", "T_ambient", Unit.CELSIUS, "ambient temperature"),
            _state(
                "HNLT_OuterCapillaryTubeMats_WMZ235_sensorState_fHeatFlowRate",
                "HNLT.OuterCapillaryTubeMats.WMZ235.sensorState.fHeatFlowRate",
                Unit.KILOWATT,
                "heat removed from HNLT; meter sign requires dynamic confirmation",
            ),
            _state(
                "HNLT_OuterCapillaryTubeMats_controlState_bStatusOn",
                "HNLT.OuterCapillaryTubeMats.controlState.bStatusOn",
                Unit.BINARY,
                "1=on",
                "Boolean",
            ),
        ),
        (
            _action(
                "HNLT_OuterCapillaryTubeMats_control_bSetStatusOnAlgorithm",
                "HNLT.OuterCapillaryTubeMats.control.bSetStatusOnAlgorithm",
                Unit.BINARY,
            ),
            _action(
                "HNLT_OuterCapillaryTubeMats_setSetPoint_fSetPointAlgorithm",
                "HNLT.OuterCapillaryTubeMats.setSetPoint.fSetPointAlgorithm",
                Unit.CELSIUS,
            ),
        ),
        "heat withdrawal=buy",
    ),
    **{
        name: ComponentContract(
            AgentType.CONSUMER,
            Market.HNHT if name in {"StaticHeating", "CentralMachineHeating"} else Market.HNLT,
            (signal,),
            (),
            signal.sign,
        )
        for name, signal in SCENARIO_SIGNALS.items()
    },
}


def iter_variables() -> tuple[VariableContract, ...]:
    """Return every unique variable in deterministic contract order."""

    variables: dict[tuple[str, VariableRole], VariableContract] = {}
    for component in HNHT_HNLT_MBC_INTERFACE.values():
        for variable in (*component.states, *component.actions):
            variables.setdefault((variable.ext_id, variable.role), variable)
    return tuple(variables.values())
