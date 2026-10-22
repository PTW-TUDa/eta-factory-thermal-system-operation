"""Guarded Revision A weekly replay: dry preflight by default, never live."""

from __future__ import annotations

import argparse
import io
import json
import platform
import subprocess
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_heating_networks.data import scenario_replay as builder
from eta_factory_thermal_system_operation.eta_heating_networks.environment.fmu_contracts import CONTRACTS, LEGACY_ID
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (
    load_replay_dataset,
    require,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_evaluate import (
    prepare_replay,
    replay_overwrite,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_execution import (
    git_identity as execution_git_identity,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract import (
    METRIC_PATH,
    POLICY_PATH,
    ReplayMarketContract,
    product_cutoffs,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke import inspect_smoke
from eta_factory_thermal_system_operation.eta_heating_networks.paths import (
    HEATING_NETWORKS_ROOT,
    MBC_AGENTS_CONFIG_PATH,
)

OUTPUT_ROOT = HEATING_NETWORKS_ROOT / "results/replay_week"
ROOT = HEATING_NETWORKS_ROOT.parent.parent
HORIZON_S, STEP_S, STEPS = 604800, 180, 3360


def git_identity() -> dict:
    return execution_git_identity(executor=Path(__file__))


@contextmanager
def prepare_week(dataset, log_path: Path, *, fmu_contract: str = LEGACY_ID):
    """Reuse the ordinary replay context; keep its B0 guard and all smoke budgets intact."""
    with prepare_replay(dataset, log_path, fmu_contract=fmu_contract) as prepared:
        overwrite = replay_overwrite(dataset, prepared.manager, fmu_contract=fmu_contract)
        overwrite["settings"]["environment"].update(
            episode_duration=HORIZON_S, sampling_time=STEP_S, sim_steps_per_sample=1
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
        settings = experiment.config.settings
        require(
            settings.episode_duration == settings.environment["episode_duration"] == HORIZON_S
            and settings.sampling_time == settings.environment["sampling_time"] == STEP_S
            and settings.sim_steps_per_sample == settings.environment["sim_steps_per_sample"] == 1
            and settings.n_environments == settings.n_episodes_play == 1
            and settings.seed == 123
            and not settings.use_random_time_slice
            and settings.agent["boiler_dispatch_mode"] == "quantity_temperature",
            "Weekly deterministic physical configuration changed",
        )
        require(
            experiment.config.setup.environment_class.__module__.endswith("environment.eta_heating_networks_sim")
            and experiment.config.setup.environment_class.__name__ == "HeatingNetworks"
            and experiment.config.setup.agent_class.__module__.endswith(
                "eta_heating_networks.controller.mbc_controller"
            ),
            "Weekly replay requires the existing coupled simulation and MBC controller",
        )
        yield experiment


def _inspect_week(scenario: str, variant: str, fmu_contract: str = LEGACY_ID) -> dict:
    require(scenario in ("S1", "S2", "S3") and variant == "ORIGINAL", "Only ORIGINAL weekly preparation supported")
    contract_options = {} if fmu_contract == LEGACY_ID else {"fmu_contract": fmu_contract}
    report = inspect_smoke(scenario, **contract_options)  # Offline identity, config and causal prefix checks.
    dataset = load_replay_dataset(scenario, variant)
    contract = ReplayMarketContract(dataset, acknowledge_assumed_schedule=True)  # Inspect approved assumption only.
    with prepare_week(dataset, OUTPUT_ROOT / "configuration_only_bidding.csv", **contract_options) as experiment:
        require(experiment.config.settings.episode_duration == HORIZON_S, "Weekly preparation failed")
        environment = {
            key: value
            for key, value in experiment.config.settings.environment.items()
            if key not in {"scenario_manager", "state_config"}
        }
    report.update(
        validation_kind="weekly_preflight",
        requested_duration_s=HORIZON_S,
        step_budget=STEPS,
        expected_states=STEPS + 1,
        provider="persistence",
        source_days_utc=contract.metadata["source_days_utc"],
        tariff_policy=contract.policy,
        policy_sha256=builder.sha256(POLICY_PATH),
        metric_inventory_sha256=builder.sha256(METRIC_PATH),
        product_cutoffs=product_cutoffs(),
        controller_config_sha256=builder.sha256(MBC_AGENTS_CONFIG_PATH),
        execution_candidate_approved=scenario == "S1",
        physical_execution_approved=False,
        thermal_quality="NOT ASSESSED",
        git=git_identity(),
        host={"system": platform.system(), "release": platform.release(), "machine": platform.machine()},
        configured_duration_note="Weekly configuration verified; the inherited initialization metadata is unchanged",
        configured_initialization_and_environment=environment,
    )
    report["runtime"].update({name: version(name) for name in ("numpy", "pandas", "stable-baselines3")})
    report["execution_provenance"].update(physical_stop_s=HORIZON_S, git=report["git"])
    report["executor_sources"] = {
        path.name: builder.sha256(path) for path in sorted(Path(__file__).parent.glob("replay_week*.py"))
    }
    report["required_execution_flags"] = [
        "--run-local-fmu",
        "--approve-weekly-run",
        "--acknowledge-assumed-price-schedule",
    ]
    return report


def inspect_week(scenario: str = "S1", variant: str = "ORIGINAL", *, fmu_contract: str = LEGACY_ID) -> dict:
    with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as errors:
        report = _inspect_week(scenario, variant, fmu_contract)
    report["configuration_log"] = output.getvalue() + errors.getvalue()
    return report


def execution_guard(
    scenario: str, variant: str, *, run_local_fmu: bool, approve_weekly_run: bool, acknowledge_assumed_schedule: bool
) -> None:
    require(
        scenario == "S1"
        and variant == "ORIGINAL"
        and run_local_fmu
        and approve_weekly_run
        and acknowledge_assumed_schedule,
        "Physical week requires separately approved S1 ORIGINAL and all three explicit execution flags",
    )


def new_directory(scenario: str) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    directory = OUTPUT_ROOT / f"{scenario}_ORIGINAL_PERSISTENCE_{stamp}_{uuid4().hex[:8]}"
    directory.mkdir(parents=True, exist_ok=False)
    return directory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=("S1", "S2", "S3"), default="S1")
    parser.add_argument("--variant", choices=("ORIGINAL",), default="ORIGINAL")
    parser.add_argument("--provider", choices=("persistence",), default="persistence")
    parser.add_argument("--fmu-contract", choices=CONTRACTS, default=LEGACY_ID)
    parser.add_argument("--run-local-fmu", action="store_true")
    parser.add_argument("--approve-weekly-run", action="store_true")
    parser.add_argument("--acknowledge-assumed-price-schedule", action="store_true")
    parser.add_argument("--verbose-json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.run_local_fmu or args.approve_weekly_run:
            execution_guard(
                args.scenario,
                args.variant,
                run_local_fmu=args.run_local_fmu,
                approve_weekly_run=args.approve_weekly_run,
                acknowledge_assumed_schedule=args.acknowledge_assumed_price_schedule,
            )
        contract_options = {} if args.fmu_contract == LEGACY_ID else {"fmu_contract": args.fmu_contract}
        report = inspect_week(args.scenario, args.variant, **contract_options)
        if args.run_local_fmu:
            from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week_runtime import (  # noqa: PLC0415
                run_week,
            )

            report = run_week(
                report,
                run_local_fmu=True,
                approve_weekly_run=args.approve_weekly_run,
                acknowledge_assumed_schedule=args.acknowledge_assumed_price_schedule,
            )
        else:
            report["dry_run"] = True
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        report = {"status": "BLOCKED", "simulation_executed": False, "error": str(error)}
    if args.verbose_json:
        traces = {"actions", "forecasts", "applied_inputs", "lifecycle"}
        console = {key: value for key, value in report.items() if key not in traces}
        console["trace_rows_in_file"] = {key: len(report[key]) for key in traces if key in report}
        print(json.dumps(console, indent=2))  # noqa: T201
    else:
        wall = f"{report['wall_clock_s']:.1f}s" if "wall_clock_s" in report else "not measured (dry)"
        print(  # noqa: T201
            f"{report['status']}: {args.scenario} ORIGINAL / Persistence; "
            f"physical={report.get('simulation_executed', False)}, "
            f"steps={report.get('completed_controller_steps', 0)}/3360; "
            f"t={report.get('simulated_duration_s', 0)}s; wall={wall}; "
            f"results={report.get('result_directory', 'none (dry run)')}"
        )
        if report.get("error"):
            print(report["error"])  # noqa: T201
        if report.get("simulation_executed"):
            print(  # noqa: T201
                f"Thermal quality: {report.get('thermal_quality', 'NOT ASSESSED')}; "
                f"recorded warnings: {len(report.get('python_warnings', []))}; inspect saved diagnostics."
            )
    return 0 if report["status"] in ("READY", "COMPLETE") else 2


if __name__ == "__main__":
    raise SystemExit(main())
