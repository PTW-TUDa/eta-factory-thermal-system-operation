"""Corrected-replay guards and execution receipts, without native FMU access."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from eta_factory_thermal_system_operation.eta_heating_networks.data import scenario_replay as builder
from eta_factory_thermal_system_operation.eta_heating_networks.environment.fmu_contracts import (
    LEGACY_ID,
    selected_contract,
    validate_assembled_inputs,
    validate_initial_parameters,
    verify_fmu_contract,
)
from eta_factory_thermal_system_operation.eta_heating_networks.environment.legacy_unit_adapter import (
    LEGACY_PATH,
    MODE,
    THERMAL_INPUTS,
    adapter_enabled,
    verify_legacy_fmu,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import require
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    MBCComponentActionAdapter,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT

ROOT = HEATING_NETWORKS_ROOT.parent.parent


def corrected_units(path: Path = LEGACY_PATH, *, contract_id: str = LEGACY_ID) -> dict:
    """Default to the historical corrected legacy path; opt in explicitly to a new model."""
    if contract_id == LEGACY_ID:
        require(adapter_enabled(), f"Corrected replay requires {MODE}=1; uncorrected execution forbidden")
        try:
            verify_legacy_fmu(path)
        except RuntimeError as error:
            raise ValueError(str(error)) from error
    model = verify_fmu_contract(path, contract_id)
    require(MBCComponentActionAdapter.HP1_SETPOINT_C == 65.0, "Replay requires HP1 numeric ON=65.0")
    return {
        **model,
        "flag_name": MODE,
        "flag_value": os.environ.get(MODE, "0"),
        "identity_verified": True,
        "fmu_path": str(Path(path).resolve()),
        "other_input_factor": 1.0,
        "hp1": {
            **model["hp1"],
            "contract_id": (
                "verified-legacy-hp1-celsius-numeric-v1"
                if contract_id == LEGACY_ID
                else "mr82-hp1-celsius-numeric-runtime-pending-v1"
            ),
            "on": MBCComponentActionAdapter.HP1_SETPOINT_C,
            "off": 0.0,
            "effective_unit": "degC numeric",
            "public_metadata_unit": "K; descriptive metadata only, not a conversion",
        },
        "runtime_assembly_calls": 0,
        "first_effective_fmi_inputs": None,
    }


def report_contract_id(report: dict) -> str:
    """Old receipts have no model-contract field and retain their strict legacy meaning."""
    return report.get("execution_provenance", {}).get("units", {}).get("model_contract_id", LEGACY_ID)


def report_contract_options(report: dict, *, include_fmu_path: bool = False) -> dict:
    contract_id = report_contract_id(report)
    options = {} if contract_id == LEGACY_ID else {"fmu_contract": contract_id}
    if include_fmu_path:
        path = report.get("execution_provenance", {}).get("units", {}).get("fmu_path")
        if path is not None and Path(path).resolve() != LEGACY_PATH.resolve():
            options["fmu_path"] = Path(path)
    return options


def select_smoke_fmu(env, report: dict) -> None:
    """Bind the verified model before the existing runner's first reset, never replace a simulator."""
    require(not hasattr(env, "simulator"), "FMU selection must precede simulator initialization")
    path = Path(report.get("execution_provenance", {}).get("units", {}).get("fmu_path", LEGACY_PATH)).resolve()
    corrected_units(path, contract_id=report_contract_id(report))
    env.path_fmu = path


def git_identity(*, executor: Path) -> dict:
    def read(*args):
        return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout

    status = read("status", "--porcelain=v1").decode().strip()
    patch_digest = hashlib.sha256(read("diff", "--binary", "HEAD", "--")).hexdigest()
    # Temporary generated StateConfig/agent files are hashed separately, never mistaken for source WIP.
    untracked = {
        name: builder.sha256(ROOT / name)
        for name in read("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")
        if name and not any(p.startswith(".eftso-coupled-forecast-") for p in Path(name).parts)
    }
    changes = {"tracked_patch_sha256": patch_digest, "untracked_sha256": untracked}
    return {
        "commit": read("rev-parse", "HEAD").decode().strip(),
        "branch": read("branch", "--show-current").decode().strip(),
        "dirty": bool(status),
        "status_porcelain": status,
        **changes,
        "source_change_fingerprint": hashlib.sha256(json.dumps(changes, sort_keys=True).encode()).hexdigest(),
        "full_source_fingerprint_available": False,
        "fingerprint_scope": "Binary tracked diff and nonignored untracked hashes; excludes dependencies/ignored files",
        "executor_sha256": builder.sha256(executor),
    }


def execution_provenance(dataset, duration: int, units: dict, *, state_path: Path, agents_path: Path) -> dict:
    config = HEATING_NETWORKS_ROOT / "experiments/mbc/config.json"
    return {
        "git": git_identity(executor=Path(__file__).with_name("replay_smoke_runtime.py")),
        "execution_mode": "local_simulation_only; preflight, no execution yet",
        "preflight_process_id": os.getpid(),
        "physical_stop_s": duration,
        "economic_horizon_s": 604800,
        "scenario": dataset.scenario,
        "variant": dataset.variant,
        "source_sha256": dataset.manifest["source"]["sha256"],
        "dataset_sha256": builder.sha256(dataset.path),
        "bundle_provenance_sha256": builder.sha256(dataset.directory / "provenance.json"),
        "experiment_config_sha256": builder.sha256(config),
        "effective_state_config_sha256": builder.sha256(state_path),
        "prepared_agents_config_sha256": builder.sha256(agents_path),
        "provider": "persistence",
        "startup_context_id": "REVISION-A-PERSISTENCE-STARTUP-v1",
        "startup_protocol_sha256": builder.sha256(Path(__file__).with_name("replay_startup_context.json")),
        "market_policy_id": "REVISION-A-MARKET-TERMINAL-v2",
        "market_policy_schema_version": 2,
        "market_policy_sha256": builder.sha256(Path(__file__).with_name("replay_market_contract.json")),
        "units": units,
    }


@contextmanager
def track_effective_inputs(env, report: dict):
    """Observe the existing assembly; never modify inputs or bypass its identity guard."""
    contract_id = report_contract_id(report)
    expected_path = Path(report.get("execution_provenance", {}).get("units", {}).get("fmu_path", LEGACY_PATH)).resolve()

    def check_model():
        require(
            Path(env.path_fmu).resolve() == expected_path,
            f"FMU contract rejected unexpected simulator FMU path: {env.path_fmu}",
        )
        return corrected_units(env.path_fmu, contract_id=contract_id)

    units = check_model()
    report["execution_provenance"]["units"] = units
    report["execution_provenance"]["execution_mode"] = "local_simulation_only; initialization requested"
    units["assembly_process_id"] = os.getpid()
    original = env.get_external_inputs
    initialize = env._init_simulator

    def checked_initialize(init_values=None):
        # Rehash immediately before BOTH native construction and reset, not just at preflight/context entry.
        check_model()
        validate_initial_parameters(init_values or {}, contract_id)
        return initialize() if init_values is None else initialize(init_values)

    def assembled():
        if contract_id == LEGACY_ID:
            require(adapter_enabled(), f"{MODE}=1 must remain active throughout corrected replay")
        selected_contract(contract_id)
        values = original()
        validate_assembled_inputs(values)
        units["runtime_assembly_calls"] += 1
        if units["first_effective_fmi_inputs"] is None:
            units["first_effective_fmi_inputs"] = {name: float(values[name]) for name in THERMAL_INPUTS}
            units["first_hp1_fmi_setpoint"] = values.get("HNHT_HNLT.HeatPump1System.setSetPoint.fSetPointAlgorithm")
        return values

    with (
        patch.object(env, "get_external_inputs", side_effect=assembled),
        patch.object(env, "_init_simulator", side_effect=checked_initialize),
    ):
        yield


def validate_smoke_request(preflight: dict, directory: Path, *, acknowledge_assumed_schedule: bool) -> None:
    require(preflight["status"] == "READY", "Physical execution requires a passed preflight")
    model_path = preflight.get("execution_provenance", {}).get("units", {}).get("fmu_path", LEGACY_PATH)
    corrected_units(Path(model_path), contract_id=report_contract_id(preflight))  # Never trust a fabricated READY.
    require(acknowledge_assumed_schedule, "Explicit acknowledgement of assumed price schedule required")
    require(not os.environ.get("MBC_BIDDING_LOG_PATH"), "Remove external bidding-log override before a smoke run")
    require(
        directory.is_dir() and not any(path.name != "preflight.json" for path in directory.iterdir()),
        "Smoke result directory is not new; historical results must never be overwritten",
    )
