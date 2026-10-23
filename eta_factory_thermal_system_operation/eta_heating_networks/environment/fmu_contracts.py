"""Offline identities and unit contracts for paper replay; never loads native FMU code."""

from __future__ import annotations

import hashlib
import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from types import MappingProxyType
from zipfile import BadZipFile, ZipFile

from eta_factory_thermal_system_operation.eta_heating_networks.environment.legacy_unit_adapter import (
    LEGACY_PATH,
    LEGACY_SHA256,
    MODE,
    THERMAL_INPUTS,
    adapter_enabled,
)

LEGACY_ID = "legacy-python-kw-v1"
CORRECTED_ID = "mr82-modelica-kw-v1"
REEXPORTED_ID = "mr82-modelica-kw-v2"
HP1_SETPOINT = "HNHT_HNLT.HeatPump1System.setSetPoint.fSetPointAlgorithm"
GAINS = {
    "fHeatFlowRate_UnderfloorHeating": "HNLT_CN.kW_to_W1",
    "fHeatFlowRate_InnerCapillaryTubeMats": "HNLT_CN.kW_to_W",
}


@dataclass(frozen=True)
class FMUContract:
    contract_id: str
    sha256: str
    python_scaling: bool
    hp1_runtime_verified: bool
    model_name: str = "eta_heating_networks"


CONTRACTS = MappingProxyType(
    {
        LEGACY_ID: FMUContract(LEGACY_ID, LEGACY_SHA256, True, True),
        CORRECTED_ID: FMUContract(
            CORRECTED_ID, "5ac9c33089c77b9a137337f9ddce3dbe421c27f0150f597d7fbf7283d2bdae63", False, False
        ),
        REEXPORTED_ID: FMUContract(
            REEXPORTED_ID,
            "5e04a046fbf0a7a58e14416420d6cdb8f5d9eb8d1066eabe6dece6c13809acf4",
            False,
            False,
            model_name="eta_heating_systems",
        ),
    }
)


def selected_contract(contract_id: str) -> FMUContract:
    try:
        contract = CONTRACTS[contract_id]
    except KeyError as error:
        raise ValueError(f"Unknown FMU contract: {contract_id}") from error
    if adapter_enabled() != contract.python_scaling:
        raise ValueError(f"{contract_id} requires {MODE}={int(contract.python_scaling)}")
    return contract


def inspect_fmu_bytes(content: bytes, contract_id: str) -> dict:
    """Inspect a pinned archive, including a Git blob, without extracting a DLL."""
    contract = selected_contract(contract_id)
    digest = hashlib.sha256(content).hexdigest()
    if digest != contract.sha256:
        raise ValueError(f"FMU contract {contract_id} rejects SHA256={digest}")
    try:
        with ZipFile(BytesIO(content)) as archive:
            root = ET.fromstring(archive.read("modelDescription.xml"))
            binaries = [name for name in archive.namelist() if name.startswith("binaries/")]
    except (BadZipFile, KeyError, ET.ParseError) as error:
        raise ValueError("Invalid FMU modelDescription archive") from error
    if root.get("modelName") != contract.model_name or root.get("fmiVersion") != "2.0":
        raise ValueError("Unsupported FMU model/interface")
    variables = {v.get("name"): v for v in root.findall("./ModelVariables/ScalarVariable")}
    _verify_interface(variables, contract)
    return {
        "model_contract_id": contract_id,
        "fmu_sha256": digest,
        "model_name": root.get("modelName"),
        "fmi_version": root.get("fmiVersion"),
        "fmu_guid": root.get("guid"),
        "generation_tool": root.get("generationTool"),
        "generation_time": root.get("generationDateAndTime"),
        "fmu_binaries": binaries,
        "license_required_by_metadata": "requires license to execute" in root.get("generationTool", ""),
        "license_availability": "NOT VERIFIED",
        "scaling_location": "python" if contract.python_scaling else "modelica",
        "input_factors": dict.fromkeys(THERMAL_INPUTS, 1000.0 if contract.python_scaling else 1.0),
        "expected_internal_factors": dict.fromkeys(THERMAL_INPUTS, 1.0 if contract.python_scaling else 1000.0),
        "source_input_unit": "kW",
        "effective_fmi_input_unit": "W" if contract.python_scaling else "kW",
        "physical_consumer_input_unit": "W",
        "input_sign": "signed; negative=heat withdrawal; positive=heat injection; no sign inversion",
        "fmi_input_unit_metadata": "not declared; effective unit bound by model-contract identity",
        "interface_validation": "offline identity and modelDescription only",
        "corrected_fmu_runtime_verified": False,
        "hp1": {
            "numeric_on": 65.0,
            "numeric_off": 0.0,
            "effective_unit": "degC numeric",
            "fmi_unit_metadata": "not declared",
            "public_metadata_unit": "K; descriptive metadata only, not a conversion",
            "runtime_verified": contract.hp1_runtime_verified,
        },
    }


def _verify_interface(variables: dict, contract: FMUContract) -> None:
    try:
        for name, gain in GAINS.items():
            variable = variables[name]
            if variable.get("causality") != "input" or variable.find("Real") is None:
                raise ValueError(f"Unsupported thermal input: {name}")
            component = "UnderfloorHeating" if name == THERMAL_INPUTS[0] else "InnerCapillaryTubeMats"
            physical = variables[f"HNLT_CN.{component}.Q_flow"]
            if physical.find("Real").get("unit") != "W":
                raise ValueError(f"Physical heat input must be W: {component}")
            if contract.python_scaling:
                if f"{gain}.k" in variables:
                    raise ValueError("Legacy contract contains an unexpected internal gain")
            else:
                if float(variables[f"{gain}.k"].find("Real").get("start")) != 1000.0:
                    raise ValueError(f"Incorrect internal gain: {gain}")
                source = variables[f"HNLT_CN.{name}"]
                if source.get("valueReference") != variables[f"{gain}.u"].get("valueReference"):
                    raise ValueError(f"Gain input alias mismatch: {gain}")
                if physical.get("valueReference") != variables[f"{gain}.y"].get("valueReference"):
                    raise ValueError(f"Gain output alias mismatch: {gain}")
        hp = variables[HP1_SETPOINT]
        if hp.get("causality") != "parameter" or hp.find("Real").get("unit") is not None:
            raise ValueError("Unexpected HP1 algorithm setpoint metadata")
        if float(variables["HNHT_HNLT.HeatPump1System.fSetPointAutomatic"].find("Real").get("start")) != 65.0:
            raise ValueError("Unexpected HP1 automatic numeric setpoint")
    except (KeyError, AttributeError, TypeError) as error:
        raise ValueError("Required FMU contract interface missing or malformed") from error


def verify_fmu_contract(path: Path, contract_id: str = LEGACY_ID) -> dict:
    selected_contract(contract_id)
    path = Path(path).resolve()
    # Only the explicit corrected contract permits a separately stored, pinned model.
    if contract_id == LEGACY_ID and path != LEGACY_PATH.resolve():
        raise ValueError(f"FMU contract rejected unexpected simulator FMU path: {path}")
    result = inspect_fmu_bytes(path.read_bytes(), contract_id)
    return result | {"fmu_path": str(path), "identity_verified": True}


def validate_initial_parameters(parameters: dict, contract_id: str) -> None:
    contract = selected_contract(contract_id)
    for gain in GAINS.values():
        name = f"{gain}.k"
        if name in parameters and (contract.python_scaling or parameters[name] != 1000.0):
            raise ValueError(f"FMU contract forbids internal gain override: {name}")
    if HP1_SETPOINT in parameters and parameters[HP1_SETPOINT] not in (0.0, 65.0):
        raise ValueError("FMU contract requires HP1 numeric setpoint 0.0 or 65.0")


def validate_assembled_inputs(values: dict) -> None:
    for name in THERMAL_INPUTS:
        if name not in values:
            raise ValueError(f"Required FMU input missing: {name}")
        value = values[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"Invalid assembled thermal input: {name}")
