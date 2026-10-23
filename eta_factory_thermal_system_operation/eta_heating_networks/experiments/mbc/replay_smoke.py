"""Causal startup preflight and explicitly opted-in, bounded local physical replay smoke."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_heating_networks.data import scenario_replay as builder
from eta_factory_thermal_system_operation.eta_heating_networks.environment.fmu_contracts import CONTRACTS, LEGACY_ID
from eta_factory_thermal_system_operation.eta_heating_networks.environment.legacy_unit_adapter import LEGACY_PATH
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
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_execution import (
    corrected_units,
    execution_provenance,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    audit_startup,
    load_startup_context,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract import load_policy
from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT

SMOKE_SECONDS = 1800
STEP_SECONDS = 180
STEP_BUDGET = 10
BOUNDARY_SECONDS = 88200
BOUNDARY_TIME_S = 86400
OUTPUT_ROOT = HEATING_NETWORKS_ROOT / "results/replay_physical_smoke"


def validation_budget(first_day_boundary: bool = False) -> tuple[int, int]:
    duration = BOUNDARY_SECONDS if first_day_boundary else SMOKE_SECONDS
    return duration, duration // STEP_SECONDS


def smoke_overwrite(
    dataset: ReplayDataset,
    manager: ReplayScenarioManager,
    *,
    first_day_boundary: bool = False,
    fmu_contract: str = LEGACY_ID,
    fmu_path: Path | None = None,
) -> dict:
    """Validate the frozen week contract, then construct a separate bounded configuration only."""
    require(dataset.scenario in ("S1", "S2", "S3") and dataset.variant == "ORIGINAL", "Smoke requires ORIGINAL")
    require(not first_day_boundary or dataset.scenario == "S1", "First-day boundary validation requires S1")
    duration, _ = validation_budget(first_day_boundary)
    overwrite = replay_overwrite(dataset, manager, fmu_contract=fmu_contract, fmu_path=fmu_path)
    settings = overwrite["settings"]
    settings.update(
        episode_duration=duration,
        scenario_time_end=(manager.start_time + timedelta(seconds=duration)).isoformat(),
    )
    settings["environment"].update(episode_duration=duration, sampling_time=STEP_SECONDS, sim_steps_per_sample=1)
    return overwrite


def persistence_startup_audit(dataset: ReplayDataset) -> list[dict]:
    """Probe the real provider against the explicitly approved prefix, never an empty ledger."""
    return audit_startup(dataset, load_startup_context(dataset))


@contextmanager
def prepare_smoke(
    dataset: ReplayDataset,
    log_path: Path,
    *,
    first_day_boundary: bool = False,
    fmu_contract: str = LEGACY_ID,
    fmu_path: Path | None = None,
):
    with prepare_replay(dataset, log_path, fmu_contract=fmu_contract, fmu_path=fmu_path) as prepared:
        overwrite = smoke_overwrite(
            dataset,
            prepared.manager,
            first_day_boundary=first_day_boundary,
            fmu_contract=fmu_contract,
            fmu_path=fmu_path,
        )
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


def inspect_smoke(
    scenario: str,
    *,
    bundle_dir: Path | None = None,
    first_day_boundary: bool = False,
    fmu_contract: str = LEGACY_ID,
    fmu_path: Path | None = None,
) -> dict:
    """Verify configuration/provenance only. Never initialize an FMU or claim a physical result."""
    require(scenario in ("S1", "S2", "S3"), "Smoke requires S1, S2 or S3")
    require(not first_day_boundary or scenario == "S1", "First-day boundary validation requires S1")
    duration, steps = validation_budget(first_day_boundary)
    units = corrected_units(fmu_path if fmu_path is not None else LEGACY_PATH, contract_id=fmu_contract)
    dataset = load_replay_dataset(scenario, "ORIGINAL", directory=bundle_dir)
    with prepare_smoke(
        dataset,
        OUTPUT_ROOT / "configuration_only_bidding_log.csv",
        first_day_boundary=first_day_boundary,
        fmu_contract=fmu_contract,
        fmu_path=fmu_path,
    ) as (experiment, prepared):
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
            settings.episode_duration == settings.environment["episode_duration"] == duration
            and settings.sampling_time == settings.environment["sampling_time"] == STEP_SECONDS
            and settings.episode_duration / settings.sampling_time == steps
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
        provenance = execution_provenance(
            dataset,
            duration,
            units,
            state_path=HEATING_NETWORKS_ROOT / config.paths.state_file_relpath,
            agents_path=Path(os.environ["MBC_AGENTS_CONFIG_PATH"]),
        )
    context = load_startup_context(dataset)
    audit = audit_startup(dataset, context)
    require(len(audit) == 24 and all(row["status"] == "AVAILABLE" for row in audit), "Causal startup audit failed")
    initial_inputs = [
        row | {"source_value": float(dataset.minute_data[row["source_column"]].iloc[0])}
        for row in builder.scenario_input_mapping()
        if row["fmu_variable"]
    ]
    report = {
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
        "fmu_sha256": units["fmu_sha256"],
        "fmu_version": units["fmi_version"],
        "fmu_binaries": units["fmu_binaries"],
        "runtime": {"python": platform.python_version(), "eta_ctrl": version("eta-ctrl"), "fmpy": version("fmpy")},
        "configured_environment": f"{env_class.__module__}.{env_class.__name__}",
        "execution_policy": "local simulation only; no live environment or plant interface instantiated",
        "validation_kind": "first_day_boundary" if first_day_boundary else "initialization_smoke",
        "requested_duration_s": duration,
        "sampling_time_s": STEP_SECONDS,
        "step_budget": steps,
        "boundary_execution_approval_required": first_day_boundary,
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
        "execution_provenance": provenance,
        "market_policy": load_policy(),
        "economic_horizon_s": 604800,
        "market_endpoint_policy": "Intermediate week checkpoint; no premature week-end settlement",
    }
    if first_day_boundary:
        from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_boundary import (  # noqa: PLC0415
            boundary_preflight,
        )

        report["boundary_preflight"] = boundary_preflight(dataset, context)
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, choices=("S1", "S2", "S3"))
    parser.add_argument("--variant", choices=("ORIGINAL",), default="ORIGINAL")
    parser.add_argument("--bundle-dir", type=Path)
    parser.add_argument("--fmu-contract", choices=CONTRACTS, default=LEGACY_ID)
    parser.add_argument("--fmu-path", type=Path, help="Explicit hash-verified FMU file; legacy remains path-restricted")
    parser.add_argument("--verbose-json", action="store_true", help="Print complete diagnostics instead of a summary")
    parser.add_argument(
        "--run-local-fmu", action="store_true", help="Request local execution; unresolved gates still block it"
    )
    parser.add_argument(
        "--first-day-boundary", action="store_true", help="S1 only: prepare continuous 88200-s validation"
    )
    parser.add_argument(
        "--approve-boundary-run", action="store_true", help="Separate explicit opt-in after user approval"
    )
    parser.add_argument(
        "--acknowledge-assumed-price-schedule",
        action="store_true",
        help="Execution requires the approved exogenous known-ahead tariff assumption",
    )
    args = parser.parse_args(argv)
    if args.first_day_boundary and args.scenario != "S1":
        parser.error("--first-day-boundary requires --scenario S1")
    if args.first_day_boundary and args.run_local_fmu and not args.approve_boundary_run:
        parser.error("The longer physical run requires separate user approval and --approve-boundary-run")
    if args.approve_boundary_run and not (args.first_day_boundary and args.run_local_fmu):
        parser.error("--approve-boundary-run requires --first-day-boundary and --run-local-fmu")
    return args


def console_summary(report: dict) -> str:
    """Format only; keep full diagnostics and all execution gates unchanged."""
    path = report.get("report_path")
    lines = [
        f"Status: {report['status']}" + (" (dry run)" if report.get("dry_run") else ""),
        f"Scenario: {report.get('scenario', 'unknown')} / {report.get('variant', 'ORIGINAL')}",
        f"Physical FMU executed: {report.get('simulation_executed', False)}",
        f"Completed steps: {report.get('completed_controller_steps', 0)}",
        f"Simulated duration: {report.get('simulated_duration_s', 0)} s",
        f"Wall-clock duration: {report.get('wall_clock_s', 'not measured')} s",
        f"Environment resets: {report.get('environment_reset_calls', 'not executed')}",
        f"FMU initializations: {report.get('simulator_initialization_calls', 'not executed')}",
        f"Result directory: {Path(path).parent if path else 'none (dry run)'}",
    ]
    if report.get("dry_run") and "step_budget" in report:
        lines.append(f"Prepared budget: {report['step_budget']} steps / {report['requested_duration_s']} s")
    for key in ("blockers", "python_warnings"):
        for message in report.get(key, []):
            lines.append(f"{key}: {message}")
    for key in ("termination_reason", "cleanup_exception"):
        if key in report:
            lines.append(f"{key}: {report[key]}")
    if path:
        lines.append("Full diagnostics: preflight.json; physical_smoke.json when execution was attempted")
    else:
        lines.append("Full dry-run diagnostics: --verbose-json (no files created)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        report = inspect_smoke(
            args.scenario,
            bundle_dir=args.bundle_dir,
            first_day_boundary=args.first_day_boundary,
            fmu_contract=args.fmu_contract,
            fmu_path=args.fmu_path,
        )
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
    report["boundary_execution_approved"] = args.approve_boundary_run
    if args.run_local_fmu:
        if not args.acknowledge_assumed_price_schedule:
            report.update(status="BLOCKED", blockers=["Explicit acknowledgement of assumed price schedule required"])
        # Both scenarios must pass before either physical initialization is permitted.
        if report["status"] == "READY" and args.scenario in ("S1", "S2") and not args.first_day_boundary:
            other = "S2" if args.scenario == "S1" else "S1"
            try:
                require(
                    inspect_smoke(
                        other, bundle_dir=args.bundle_dir, fmu_contract=args.fmu_contract, fmu_path=args.fmu_path
                    )["status"]
                    == "READY",
                    "Other preflight failed",
                )
            except (ValueError, OSError) as error:
                report.update(status="BLOCKED", blockers=[f"{other} preflight failed: {error}"])
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        label = f"{args.scenario}_ORIGINAL" + ("_FIRST_DAY_BOUNDARY" if args.first_day_boundary else "")
        directory = OUTPUT_ROOT / f"{label}_{stamp}_{uuid4().hex[:8]}"
        report["report_path"] = str(directory / "preflight.json")
        payload = json.dumps(report, indent=2)
        directory.mkdir(parents=True, exist_ok=False)
        with Path(report["report_path"]).open("x", encoding="utf-8") as stream:
            stream.write(payload)
        if report["status"] == "READY":
            from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke_runtime import (  # noqa: PLC0415
                run_local_smoke,
            )

            report = run_local_smoke(
                args.scenario,
                directory,
                report,
                bundle_dir=args.bundle_dir,
                first_day_boundary=args.first_day_boundary,
                boundary_execution_approved=args.approve_boundary_run,
                acknowledge_assumed_schedule=args.acknowledge_assumed_price_schedule,
            )
    print(json.dumps(report, indent=2) if args.verbose_json else console_summary(report))  # noqa: T201
    return {"BLOCKED": 2, "FAIL": 1}.get(report["status"], 0) if args.run_local_fmu else 0


if __name__ == "__main__":
    sys.exit(main())
