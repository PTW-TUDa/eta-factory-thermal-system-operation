"""Bounded local use of the existing physical environment/controller; never called by a dry run."""

from __future__ import annotations

import json
import os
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
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (
    load_replay_dataset,
    require,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    CONSUMERS,
    ReplayObservationHistory,
    bind_startup_history,
    load_startup_context,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke import (
    SMOKE_SECONDS,
    STEP_BUDGET,
    STEP_SECONDS,
    prepare_smoke,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.forecasting.contracts import DemandForecastRequest


def plain_state(state: dict) -> dict:
    return {key: np.asarray(value).item() for key, value in state.items() if np.asarray(value).size == 1}


def validate_state(env) -> None:
    bad = [name for name, value in plain_state(env.state).items() if not np.isfinite(float(value))]
    require(not bad, f"Nonfinite physical states: {bad}")
    # Derived scalar metrics need not be StateVars. Check every declared finite abort limit explicitly.
    for name, variable in env.state_config.vars.items():
        if np.isfinite(variable.abort_condition_min) or np.isfinite(variable.abort_condition_max):
            require(name in env.state, f"Missing constrained physical state: {name}")
            value = float(np.asarray(env.state[name]).item())
            require(
                variable.abort_condition_min <= value <= variable.abort_condition_max,
                f"Physical abort constraint violated: {name}={value}",
            )


def advance_bounded(env, controller, history: ReplayObservationHistory, report: dict) -> None:
    """Exactly ten raw-environment steps: avoids VecEnv's automatic post-terminal FMU reset."""
    require(
        env.episode_duration == SMOKE_SECONDS
        and env.n_episode_steps == STEP_BUDGET
        and env.sampling_time == STEP_SECONDS
        and env.sim_steps_per_sample == 1,
        "Physical smoke step budget changed",
    )
    report["initialization_attempted"] = True
    observation, _ = env.reset(seed=123)
    report["fmu_instantiated"] = True
    report["effective_initial_fmu_parameters"] = {key: float(value) for key, value in env.model_parameters.items()}
    report["initial_observed_states"] = plain_state(env.state)
    validate_state(env)
    report["forecasts"] = []
    report["actions"] = []
    for step in range(STEP_BUDGET):
        elapsed = step * STEP_SECONDS
        require(env.n_steps == step and env.simulator.time == elapsed, "Physical clock/step drift before decision")
        require(history.revealed_until_s == elapsed and controller.time == elapsed, "Controller/history clock drift")
        # Prove availability before trading, rather than allowing ConsumerAgent's unavailable-meter fallback.
        for name in CONSUMERS:
            consumer = controller.traders[name]
            consumer.demand_forecast_provider.predict(DemandForecastRequest(name, CONSUMERS[name], elapsed, 900, 0))
        action = controller.control_rules(observation)
        require(np.isfinite(action).all(), "Nonfinite controller action")
        require(
            action.shape == env.action_space.shape
            and (action >= env.action_space.low).all()
            and (action <= env.action_space.high).all(),
            "Controller action outside existing physical bounds",
        )
        for name in CONSUMERS:
            for forecast in controller.traders[name].latest_forecasts.values():
                require(
                    forecast["forecast_provider_id"] == "persistence" and forecast["forecast_status"] == "ok",
                    "Unexpected B0/Oracle or unavailable-meter fallback",
                )
                if forecast["forecast_issued_at_s"] == elapsed:
                    report["forecasts"].append({"agent": name} | forecast)
        report.setdefault("first_valid_forecast_and_bid_time_s", elapsed)
        report["actions"].append({"time_s": elapsed, "values": action.tolist()})
        observation, _, terminated, truncated, info = env.step(action)
        report["simulated_duration_s"] = float(env.simulator.time)
        report["completed_controller_steps"] = step + 1 if env.simulator.time == elapsed + STEP_SECONDS else step
        require(not terminated, f"Physical environment terminated early: {info}")
        require(
            env.simulator.time == elapsed + STEP_SECONDS and env.n_steps == step + 1, "Physical transition incomplete"
        )
        validate_state(env)
        require(truncated == (step == STEP_BUDGET - 1), "Unexpected episode truncation")
        history.reveal_completed((step + 1) * STEP_SECONDS)
    report["termination_reason"] = "Requested 1800 seconds completed; no additional control action or FMU reset"


def run_local_smoke(scenario: str, directory: Path, preflight: dict, *, bundle_dir: Path | None = None) -> dict:
    require(preflight["status"] == "READY", "Physical execution requires a passed preflight")
    require(not os.environ.get("MBC_BIDDING_LOG_PATH"), "Remove external bidding-log override before a smoke run")
    report = dict(preflight)
    report.update(status="BLOCKED", fmu_instantiated=False, initialization_attempted=False, forecasts=[], actions=[])
    experiment = env = None
    started = time.perf_counter()
    dataset = load_replay_dataset(scenario, "ORIGINAL", directory=bundle_dir)
    context = load_startup_context(dataset)
    history = ReplayObservationHistory(dataset, context)
    context.mapping.to_csv(directory / "startup_context_mapping.csv", index=False)
    context.powers.to_csv(directory / "startup_context_kw.csv")
    with (  # noqa: SIM117
        (directory / "runtime.log").open("x", encoding="utf-8") as stream,
        redirect_stdout(stream),
        redirect_stderr(stream),
    ):
        with warnings.catch_warnings(record=True) as captured:
            try:
                with (
                    patch("socket.socket.connect", side_effect=RuntimeError("Network forbidden in local FMU smoke")),
                    patch("socket.create_connection", side_effect=RuntimeError("Network forbidden in local FMU smoke")),
                    prepare_smoke(dataset, directory / "bidding_log.csv") as (experiment, _),
                ):
                    experiment.prepare_run(series_name=directory.name, run_name="smoke")
                    experiment._prepare_environments(training=False)
                    env = experiment.environments.envs[0].unwrapped
                    require(
                        type(env) is HeatingNetworks, "Only the exact existing physical simulation class is allowed"
                    )
                    experiment.prepare_model()
                    bind_startup_history(experiment.model, dataset, history)
                    with (directory / "effective_agents_config.json").open("x", encoding="utf-8") as config_stream:
                        json.dump(experiment.model.config, config_stream, indent=2)
                    with chdir(directory):
                        advance_bounded(env, experiment.model, history, report)
                    episode = env._get_and_save_state_log()
                    require(len(episode) == STEP_BUDGET + 1, "Incomplete physical episode state log")
                    experiment.model.log_terminal_interval(episode)
                    pd.DataFrame(experiment.model.boiler_dispatch_records).to_csv(
                        directory / "boiler_dispatch.csv", index=False
                    )
                    pd.DataFrame(history.reads).to_csv(directory / "history_access.csv", index=False)
                    temperatures = [name for name in episode.columns if "temperature" in name.lower()]
                    report["temperature_summary"] = {
                        name: {
                            "initial": float(episode[name].iloc[0]),
                            "min": float(episode[name].min()),
                            "max": float(episode[name].max()),
                            "final": float(episode[name].iloc[-1]),
                        }
                        for name in temperatures
                    }
                    report.update(status="PASS", simulation_executed=True)
                    report["physical_diagnostics"] = {
                        "episode": "smoke_000-01_episode.csv",
                        "nonfinite_state_checks": "passed at initialization and each step",
                        "nonfinite_action_checks": "passed at every decision",
                        "existing_abort_constraints": "passed",
                        "temperature_trajectory": "episode CSV; summary in temperature_summary",
                    }
            except Exception as error:  # Boundary: record actual diagnostic failure, never retry with changed inputs.
                report.update(
                    status="FAIL" if report["initialization_attempted"] else "BLOCKED",
                    termination_reason=f"{type(error).__name__}: {error}",
                    exception=traceback.format_exc(),
                )
                traceback.print_exc()
            finally:
                if env is not None:
                    report.update(
                        fmu_instantiated=hasattr(env, "simulator"), simulation_executed=hasattr(env, "simulator")
                    )
                    if hasattr(env, "simulator"):
                        report["simulated_duration_s"] = float(env.simulator.time)
                    try:
                        if env.state_log:
                            env._get_and_save_state_log()
                        if hasattr(env, "simulator"):
                            with chdir(directory):
                                env.close()
                    except Exception as error:
                        report.update(status="FAIL", cleanup_exception=str(error))
                model = getattr(experiment, "_model", None)
                if model is not None:
                    model.close_bidding_log()
                report["python_warnings"] = [str(item.message) for item in captured]
    report["wall_clock_s"] = time.perf_counter() - started
    report["history_revealed_until_s"] = history.revealed_until_s
    report["physical_diagnostics_note"] = "Actual local FMU execution; see episode CSV and runtime.log"
    # Diagnostic JSON may explicitly contain NaN if initialization failed; never reinterpret it as a valid state.
    with (directory / "physical_smoke.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
    return report
