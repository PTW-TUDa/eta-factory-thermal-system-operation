"""Causal startup preflight and explicitly opted-in, bounded local physical replay smoke."""

from __future__ import annotations

import argparse
import json
import platform
import sys
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_heating_networks.data import scenario_replay as builder
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (
    ReplayDataset,
    ReplayScenarioManager,
    load_replay_dataset,
    require,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_evaluate import (
    prepare_replay,
    replay_overwrite,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    audit_startup,
    load_startup_context,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT

SMOKE_SECONDS = 1800
STEP_SECONDS = 180
STEP_BUDGET = 10
OUTPUT_ROOT = HEATING_NETWORKS_ROOT / "results/replay_physical_smoke"


def smoke_overwrite(dataset: ReplayDataset, manager: ReplayScenarioManager) -> dict:
    """Validate the frozen week contract, then construct a separate bounded configuration only."""
    require(dataset.scenario in ("S1", "S2") and dataset.variant == "ORIGINAL", "Smoke requires S1/S2 ORIGINAL")
    overwrite = replay_overwrite(dataset, manager)
    settings = overwrite["settings"]
    settings.update(
        episode_duration=SMOKE_SECONDS,
        scenario_time_end=(manager.start_time + timedelta(seconds=SMOKE_SECONDS)).isoformat(),
    )
    settings["environment"].update(episode_duration=SMOKE_SECONDS, sampling_time=STEP_SECONDS, sim_steps_per_sample=1)
    return overwrite


def persistence_startup_audit(dataset: ReplayDataset) -> list[dict]:
    """Probe the real provider against the explicitly approved prefix, never an empty ledger."""
    return audit_startup(dataset, load_startup_context(dataset))


@contextmanager
def prepare_smoke(dataset: ReplayDataset, log_path: Path):
    with prepare_replay(dataset, log_path) as prepared:
        overwrite = smoke_overwrite(dataset, prepared.manager)
        overwrite["paths"] = {
            "state_file_relpath": str(prepared.experiment.config.paths.state_file_relpath),
            "results_relpath": str(OUTPUT_ROOT.relative_to(HEATING_NETWORKS_ROOT)),
        }
        experiment = EtaCtrl(
            root_path=HEATING_NETWORKS_ROOT,
            config_name="config",
            config_relpath="experiments/mbc",
            config_overwrite=overwrite,
        )
        yield experiment, prepared


def inspect_smoke(scenario: str, *, bundle_dir: Path | None = None) -> dict:
    """Verify configuration/provenance only. Never initialize an FMU or claim a physical result."""
    require(scenario in ("S1", "S2"), "Smoke requires S1 or S2")
    dataset = load_replay_dataset(scenario, "ORIGINAL", directory=bundle_dir)
    fmu = HEATING_NETWORKS_ROOT / "environment/eta_heating_networks.fmu"
    with ZipFile(fmu) as archive:
        model = ET.fromstring(archive.read("modelDescription.xml"))
        binaries = [name for name in archive.namelist() if name.startswith("binaries/")]
    with prepare_smoke(dataset, OUTPUT_ROOT / "configuration_only_bidding_log.csv") as (experiment, prepared):
        config = experiment.config
        env_class = config.setup.environment_class
        require(
            env_class.__module__
            == "eta_factory_thermal_system_operation.eta_heating_networks.environment.eta_heating_networks_sim"
            and env_class.__name__ == "HeatingNetworks",
            "Only the existing local simulation environment is allowed",
        )
        settings = config.settings
        require(
            settings.episode_duration == settings.environment["episode_duration"] == SMOKE_SECONDS
            and settings.sampling_time == settings.environment["sampling_time"] == STEP_SECONDS
            and settings.episode_duration / settings.sampling_time == STEP_BUDGET
            and settings.sim_steps_per_sample == 1
            and settings.n_environments == settings.n_episodes_play == 1
            and settings.seed == 123
            and not settings.use_random_time_slice,
            "Smoke configuration exceeded the approved budget or changed deterministic initialization",
        )
        environment_settings = {
            key: value for key, value in settings.environment.items() if key not in {"scenario_manager", "state_config"}
        }
        identity = prepared.summary()
    context = load_startup_context(dataset)
    audit = audit_startup(dataset, context)
    require(len(audit) == 24 and all(row["status"] == "AVAILABLE" for row in audit), "Causal startup audit failed")
    initial_inputs = [
        row | {"source_value": float(dataset.minute_data[row["source_column"]].iloc[0])}
        for row in builder.scenario_input_mapping()
        if row["fmu_variable"]
    ]
    return {
        "status": "READY",
        "blockers": [],
        "startup_context": context.provenance,
        "forecast_semantics": "causal persistence; approved prefix plus completed/revealed replay minutes",
        "scenario": scenario,
        "variant": "ORIGINAL",
        "source_day_utc": dataset.manifest["scenarios"][scenario]["source_days_utc"][0],
        "data_path": str(dataset.path),
        "data_sha256": identity["data_sha256"],
        "bundle_provenance_sha256": identity["provenance_sha256"],
        "frozen_references": dataset.manifest["physical_initialization"],
        "fmu_sha256": builder.sha256(fmu),
        "fmu_version": model.get("fmiVersion"),
        "fmu_binaries": binaries,
        "runtime": {"python": platform.python_version(), "eta_ctrl": version("eta-ctrl"), "fmpy": version("fmpy")},
        "configured_environment": f"{env_class.__module__}.{env_class.__name__}",
        "execution_policy": "local simulation only; no live environment or plant interface instantiated",
        "requested_duration_s": SMOKE_SECONDS,
        "sampling_time_s": STEP_SECONDS,
        "step_budget": STEP_BUDGET,
        "warmup_s": 0,
        "seed": settings.seed,
        "boiler_dispatch_mode": settings.agent["boiler_dispatch_mode"],
        "configured_initialization_and_environment": environment_settings,
        "initial_archived_physical_inputs": initial_inputs,
        "initial_archived_input_units": "Unscaled source units; existing StateConfig scaling remains unchanged.",
        "candidate_persistence_startup": audit,
        "simulation_executed": False,
        "completed_controller_steps": 0,
        "simulated_duration_s": 0,
        "physical_diagnostics": None,
        "physical_diagnostics_note": "FMU not instantiated: no solver, temperatures, actions or transients observed.",
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, choices=("S1", "S2"))
    parser.add_argument("--variant", choices=("ORIGINAL",), default="ORIGINAL")
    parser.add_argument("--bundle-dir", type=Path)
    parser.add_argument(
        "--run-local-fmu", action="store_true", help="Request local execution; unresolved gates still block it"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        report = inspect_smoke(args.scenario, bundle_dir=args.bundle_dir)
    except (ValueError, OSError) as error:
        report = {
            "status": "BLOCKED",
            "scenario": args.scenario,
            "variant": "ORIGINAL",
            "blockers": [f"Preflight validation failed: {type(error).__name__}: {error}"],
            "simulation_executed": False,
            "completed_controller_steps": 0,
            "simulated_duration_s": 0,
        }
    report["physical_execution_requested"] = args.run_local_fmu
    report["dry_run"] = not args.run_local_fmu
    if args.run_local_fmu:
        # Both scenarios must pass before either physical initialization is permitted.
        if report["status"] == "READY":
            other = "S2" if args.scenario == "S1" else "S1"
            try:
                require(inspect_smoke(other, bundle_dir=args.bundle_dir)["status"] == "READY", "Other preflight failed")
            except (ValueError, OSError) as error:
                report.update(status="BLOCKED", blockers=[f"{other} preflight failed: {error}"])
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        directory = OUTPUT_ROOT / f"{args.scenario}_ORIGINAL_{stamp}_{uuid4().hex[:8]}"
        report["report_path"] = str(directory / "preflight.json")
        payload = json.dumps(report, indent=2)
        directory.mkdir(parents=True, exist_ok=False)
        with Path(report["report_path"]).open("x", encoding="utf-8") as stream:
            stream.write(payload)
        if report["status"] == "READY":
            from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke_runtime import (  # noqa: PLC0415
                run_local_smoke,
            )

            report = run_local_smoke(args.scenario, directory, report, bundle_dir=args.bundle_dir)
    print(json.dumps(report, indent=2))  # noqa: T201
    return {"BLOCKED": 2, "FAIL": 1}.get(report["status"], 0) if args.run_local_fmu else 0


if __name__ == "__main__":
    sys.exit(main())
