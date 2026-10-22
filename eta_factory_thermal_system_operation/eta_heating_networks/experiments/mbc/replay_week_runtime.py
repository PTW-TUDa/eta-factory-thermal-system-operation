"""Weekly raw-step orchestration of the existing HeatingNetworks FMU and MBC, never live."""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
import warnings
from contextlib import chdir, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.environment.eta_heating_networks_sim import (
    HeatingNetworks,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_boundary import source_record
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (
    load_replay_dataset,
    require,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_execution import (
    corrected_units,
    report_contract_id,
    report_contract_options,
    track_effective_inputs,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    CONSUMERS,
    ReplayObservationHistory,
    bind_startup_history,
    load_startup_context,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract import (
    bind_market_contract,
    delivery_fits,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke_runtime import (
    plain_state,
    validate_state,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_terminal import (
    finalize_replay_market,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week import (
    HORIZON_S,
    STEP_S,
    STEPS,
    execution_guard,
    inspect_week,
    new_directory,
    prepare_week,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week_quality import quality_report
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.contracts import DemandForecastRequest


def memory_usage() -> dict:
    try:
        import psutil  # noqa: PLC0415

        info = psutil.Process().memory_info()
        return {"rss_bytes": info.rss, "process_lifetime_peak_bytes": getattr(info, "peak_wset", None)}
    except (ImportError, OSError):
        return {"rss_bytes": None, "process_lifetime_peak_bytes": None}


def advance_week(env, controller, history, report: dict, progress) -> None:
    require(
        env.episode_duration == HORIZON_S
        and env.n_episode_steps == STEPS
        and env.sampling_time == STEP_S
        and env.sim_steps_per_sample == 1
        and env.render_mode is None,
        "Weekly physical step budget changed",
    )
    report.update(initialization_attempted=True, actions=[], forecasts=[], applied_inputs=[], lifecycle=[])
    observation, _ = env.reset(seed=123)
    report["fmu_instantiated"] = True
    report["initial_observed_states"] = plain_state(env.state)
    report["effective_initial_fmu_parameters"] = {key: float(value) for key, value in env.model_parameters.items()}
    report["action_names"] = list(env.state_config.actions)
    instance = id(env.simulator)
    validate_state(env)
    report["lifecycle"].append({"time_s": 0, "n_steps": 0, "simulator_identity": instance})
    progress(0)
    for step in range(STEPS):
        elapsed = step * STEP_S
        require(
            env.n_steps == step
            and env.simulator.time == elapsed
            and controller.time == elapsed
            and history.revealed_until_s == elapsed
            and id(env.simulator) == instance,
            "Weekly clock drift or unexpected reset",
        )
        # Probe only products actually due and admitted. Never request a phantom 900-s tail on non-market ticks.
        for duration, leads in controller.products.items():
            for lead in leads:
                if elapsed % duration or not delivery_fits(elapsed, duration, lead):
                    continue
                for name in CONSUMERS:
                    consumer = controller.traders[name]
                    require(consumer.demand_forecast_provider_id == "persistence", "Noncausal provider selected")
                    forecast = consumer.demand_forecast_provider.predict(
                        DemandForecastRequest(name, CONSUMERS[name], elapsed, duration, lead)
                    )
                    require(forecast.information_cutoff_s < elapsed, "Unrevealed future demand in forecast")
        action = controller.control_rules(observation)
        require(
            np.isfinite(action).all()
            and action.shape == env.action_space.shape
            and (action >= env.action_space.low).all()
            and (action <= env.action_space.high).all(),
            "Invalid weekly action",
        )
        for name in CONSUMERS:
            for forecast in controller.traders[name].latest_forecasts.values():
                require(
                    forecast["forecast_provider_id"] == "persistence" and forecast["forecast_status"] == "ok",
                    "B0/Oracle or unavailable-meter fallback is forbidden",
                )
                if forecast["forecast_issued_at_s"] == elapsed:
                    report["forecasts"].append({"agent": name} | forecast)
        report["actions"].append({"time_s": elapsed, "values": action.tolist()})
        report["applied_inputs"].append(source_record(env.scenario_manager.dataset, elapsed))
        observation, _, terminated, truncated, info = env.step(action)
        report["simulated_duration_s"] = float(env.simulator.time)
        report["completed_controller_steps"] = step + 1 if env.simulator.time == elapsed + STEP_S else step
        require(not terminated, f"Physical environment terminated: {info}")
        require(
            env.n_steps == step + 1
            and env.simulator.time == elapsed + STEP_S
            and truncated == (step == STEPS - 1)
            and id(env.simulator) == instance,
            "Unexpected physical step completion/truncation",
        )
        validate_state(env)
        history.reveal_completed(elapsed + STEP_S)
        report["lifecycle"].append(
            {"time_s": elapsed + STEP_S, "n_steps": env.n_steps, "simulator_identity": id(env.simulator)}
        )
        if (step + 1) % (STEPS // 4) == 0:
            progress(step + 1)


def complete_week(env, controller, history, directory: Path, report: dict) -> None:
    require(
        env.n_steps == STEPS and env.simulator.time == HORIZON_S and history.revealed_until_s == HORIZON_S,
        "Cannot settle an incomplete physical week",
    )
    episode = env._get_and_save_state_log()
    settlement = finalize_replay_market(controller, episode, directory)
    report["settlement"] = {key: value for key, value in settlement.items() if key != "markets"}
    require(settlement["status"] == "SETTLED", "Weekly terminal accounting blocked")
    contract = controller.market_episode_contract
    require(
        len(contract.decisions) == STEPS
        and len(contract.offers) == 1176
        and sum(row["eligible"] for row in contract.offers) == 1173,
        "Product contract drift",
    )
    contract.save(directory)
    market = pd.read_csv(controller._bidding_log_path)
    rows = market.loc[market.settlement_status.eq("completed")]
    require(not rows.duplicated(["market_id", "settlement_end_s"]).any(), "Duplicate weekly settlement")
    for network in ("HNHT", "HNLT"):
        require(
            rows.loc[rows.market_id.eq(network), "settlement_end_s"].tolist() == list(range(900, HORIZON_S + 1, 900)),
            "Missing market settlement period",
        )
    env.render()  # Existing evaluator, KPI formulas and plotters, after the final priced rows are saved.
    actions = pd.DataFrame([row["values"] for row in report["actions"]], columns=report["action_names"])
    quality = quality_report(episode, actions, controller.config, market)
    with (directory / "thermal_quality.json").open("x", encoding="utf-8") as stream:
        json.dump(quality, stream, indent=2, allow_nan=False)
    report.update(
        status="COMPLETE",
        thermal_quality="NOT ASSESSED",
        physical_diagnostics={
            "episode": "week_000-01_episode.csv",
            "market": "bidding_log.csv",
            "quality": "thermal_quality.json",
            "terminal": "terminal_market_audit.json",
        },
        termination_reason="3360 transitions and exactly-once financial closure; no terminal control decision",
    )


def _save_partial(env, model, history, report, directory, attempt) -> None:
    if env is not None:
        report["simulation_executed"] = hasattr(env, "simulator")
        if env.state_log:
            attempt("episode export", env._get_and_save_state_log)
        if hasattr(env, "simulator"):
            report["simulated_duration_s"] = float(env.simulator.time)
            with chdir(directory):
                attempt("FMU close", env.close)
    if model is not None:
        attempt("market log close", model.close_bidding_log)
        attempt(
            "boiler diagnostics",
            lambda: pd.DataFrame(model.boiler_dispatch_records).to_csv(directory / "boiler_dispatch.csv", index=False),
        )
        if hasattr(model, "market_episode_contract") and not (directory / "market_terminal_contract.json").exists():
            attempt("partial contract", lambda: model.market_episode_contract.save(directory))
    for field, values in (
        ("history_access", history.reads),
        ("forecasts", report.get("forecasts", [])),
        ("applied_inputs", report.get("applied_inputs", [])),
        ("lifecycle", report.get("lifecycle", [])),
        (
            "actions",
            [
                {"time_s": row["time_s"]} | dict(zip(report["action_names"], row["values"], strict=True))
                for row in report.get("actions", [])
            ],
        ),
    ):
        attempt(
            field,
            lambda field=field, values=values: pd.DataFrame(values).to_csv(directory / f"{field}.csv", index=False),
        )


def run_week(
    preflight: dict,
    *,
    run_local_fmu: bool = False,
    approve_weekly_run: bool = False,
    acknowledge_assumed_schedule: bool = False,
) -> dict:
    execution_guard(
        preflight["scenario"],
        preflight["variant"],
        run_local_fmu=run_local_fmu,
        approve_weekly_run=approve_weekly_run,
        acknowledge_assumed_schedule=acknowledge_assumed_schedule,
    )
    require(not os.environ.get("MBC_BIDDING_LOG_PATH"), "External market-log override forbidden")
    corrected_units(contract_id=report_contract_id(preflight))
    report = inspect_week(preflight["scenario"], preflight["variant"], **report_contract_options(preflight))
    require(report["status"] == "READY", "Weekly preflight blocked")
    dataset = load_replay_dataset(report["scenario"], report["variant"])
    context = load_startup_context(dataset)
    history = ReplayObservationHistory(dataset, context)
    directory = new_directory(dataset.scenario)
    report.update(
        status="INCOMPLETE",
        result_directory=str(directory),
        physical_execution_approved=True,
        fmu_instantiated=False,
        initialization_attempted=False,
        output_errors=[],
    )
    experiment = env = model = None
    captured = []
    started, console = time.perf_counter(), sys.stdout

    def progress(completed):
        usage = memory_usage()
        report.setdefault("resource_samples", []).append({"steps": completed, **usage})
        print(
            f"{completed * 100 // STEPS}% {dataset.scenario}/Persistence: {completed}/3360 steps; "
            f"t={completed * STEP_S}s; wall={time.perf_counter() - started:.1f}s; {directory}",
            file=console,
            flush=True,
        )

    def attempt(label, operation):
        try:
            operation()
        except (Exception, KeyboardInterrupt) as error:
            report["output_errors"].append(f"{label}: {type(error).__name__}: {error}")
            report["status"] = "FAIL"

    def write_json(name, data):
        with (directory / name).open("x", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, allow_nan=False)

    try:
        write_json("preflight.json", report)
        context.powers.to_csv(directory / "startup_context_kw.csv")
        context.mapping.to_csv(directory / "startup_context_mapping.csv", index=False)
        dataset.source_mapping.to_csv(directory / "source_day_mapping.csv", index=False)
        with (
            (directory / "runtime.log").open("x", encoding="utf-8") as stream,
            redirect_stdout(stream),
            redirect_stderr(stream),
            warnings.catch_warnings(record=True) as captured,
            patch("socket.socket.connect", side_effect=RuntimeError("Network forbidden in weekly replay")),
            patch("socket.create_connection", side_effect=RuntimeError("Network forbidden in weekly replay")),
            prepare_week(dataset, directory / "bidding_log.csv", **report_contract_options(report)) as experiment,
        ):
            experiment.prepare_run(series_name=directory.name, run_name="week")
            experiment._prepare_environments(training=False)
            env = experiment.environments.envs[0].unwrapped
            require(type(env) is HeatingNetworks, "Only the existing local HeatingNetworks simulation is permitted")
            experiment.prepare_model()
            model = experiment.model
            bind_startup_history(model, dataset, history)
            bind_market_contract(model, dataset, acknowledge_assumed_schedule=True)
            write_json("effective_agents_config.json", model.config)
            with (
                track_effective_inputs(env, report),
                patch.object(env, "reset", wraps=env.reset) as resets,
                patch.object(env, "_init_simulator", wraps=env._init_simulator) as inits,
            ):
                try:
                    with chdir(directory):
                        advance_week(env, model, history, report, progress)
                finally:
                    report.update(
                        environment_reset_calls=resets.call_count, simulator_initialization_calls=inits.call_count
                    )
            require(resets.call_count == inits.call_count == 1, "Multiple FMU initializations/resets")
            complete_week(env, model, history, directory, report)
            report["python_warnings"] = [str(item.message) for item in captured]
    except (Exception, KeyboardInterrupt) as error:
        report.update(
            status="INCOMPLETE" if isinstance(error, KeyboardInterrupt) else "FAIL",
            termination_reason=f"{type(error).__name__}: {error}",
            exception=traceback.format_exc(),
        )
    finally:
        _save_partial(env, model, history, report, directory, attempt)
        report.update(
            wall_clock_s=time.perf_counter() - started,
            history_revealed_until_s=history.revealed_until_s,
            python_warnings=[str(item.message) for item in captured],
            physical_diagnostics_note=(
                "Local FMU instantiated; inspect actual step counts and completion status"
                if report.get("simulation_executed")
                else "No physical FMU instantiated"
            ),
        )
        attempt("weekly receipt", lambda: write_json("weekly_run.json", report))
    if report["status"] != "COMPLETE":
        print(
            f"Weekly replay {report['status']}: {report.get('termination_reason')}; "
            f"output errors={report['output_errors']}; results={directory}",
            file=console,
        )
    return report
