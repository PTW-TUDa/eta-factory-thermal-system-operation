"""Prepare a validated replay evaluator, without starting an FMU or controller experiment."""

from __future__ import annotations

import argparse
import copy
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_heating_networks.data import scenario_replay as builder
from eta_factory_thermal_system_operation.eta_heating_networks.environment.fmu_contracts import (
    CONTRACTS,
    LEGACY_ID,
    verify_fmu_contract,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.evaluate import forecast_environment
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (
    ReplayDataset,
    ReplayScenarioManager,
    load_replay_dataset,
    require,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import (
    HEATING_NETWORKS_ROOT,
    MBC_AGENTS_CONFIG_PATH,
)

REPLAY_CONTRACT = Path(__file__).with_name("replay_contract.json")


def replay_agents(dataset: ReplayDataset) -> dict:
    """Bind every existing consumer/price source to this payload; do not change provider or market parameters."""
    config = json.loads(MBC_AGENTS_CONFIG_PATH.read_text(encoding="utf-8"))
    result = copy.deepcopy(config)
    env = result["environment_specific"]
    require(env["sampling_time"] == 180, "MBC controller clock changed")
    env["scenario_data_dir"] = str(dataset.directory)
    for key in ("cost_electricity_csv", "cost_fuel_csv"):
        require(key in env, f"Missing MBC price source: {key}")
        env[key] = dataset.path.name
    for agent in result["agents"]:
        if agent["type"] == "consumer":
            params = agent["config"]["model_config"]["model_parameters"]
            require(params["forecast_provider"] == "legacy_scenario_window", "Causal replay provider not implemented")
            require(params["demand_signal"] in dataset.minute_data, "Missing consumer demand input")
            params["demand"] = dataset.path.name
    for key in ("electricity_price_signal", "fuel_price_signal", "feed_in_tariff_signal"):
        require(env[key] in dataset.minute_data, f"Missing price input: {env[key]}")
    return result


def replay_overwrite(
    dataset: ReplayDataset,
    manager: ReplayScenarioManager,
    *,
    fmu_contract: str = LEGACY_ID,
    fmu_path: Path | None = None,
) -> dict:
    contract = json.loads(REPLAY_CONTRACT.read_text(encoding="utf-8"))
    expected = {
        "schema_version": 1,
        "scenario_design_id": dataset.manifest["scenario_design_id"],
        "duration_s": 604800,
        "sampling_time_s": 180,
        "sim_steps_per_sample": 1,
        "n_environments": 1,
        "n_episodes": 1,
        "boiler_dispatch_mode": "quantity_temperature",
        "warmup_s": 0,
        "forecast_provider": "current",
        "forecast_semantics": "FUTURE_INFORMED_B0_NOT_CAUSAL",
        "terminal_policy": "observation_only_hold_last_applied_control_tick",
        "execution_enabled": False,
    }
    require(contract == expected, "Unsupported replay experiment contract")
    baseline = json.loads((HEATING_NETWORKS_ROOT / "experiments/mbc/config.json").read_text())
    physical = dataset.manifest["physical_initialization"]
    require(fmu_contract in CONTRACTS, f"Unknown FMU contract: {fmu_contract}")
    model_path = (
        Path(fmu_path).resolve()
        if fmu_path is not None
        else HEATING_NETWORKS_ROOT / "environment/eta_heating_networks.fmu"
    )
    model_hash = physical["fmu_sha256"]
    if fmu_contract != LEGACY_ID or fmu_path is not None:
        # The historical manifest stays immutable; only this explicit model-version overlay may differ.
        model_hash = verify_fmu_contract(model_path, fmu_contract)["fmu_sha256"]
    fingerprints = {
        HEATING_NETWORKS_ROOT / "experiments/mbc/config.json": physical["experiment_config_sha256"],
        HEATING_NETWORKS_ROOT / "environment/fmu_parameters/fmu_params_baseline.json": physical[
            "fmu_parameters_sha256"
        ],
        model_path: model_hash,
        HEATING_NETWORKS_ROOT / "heating_network_utils/boiler_dispatch.py": physical["boiler_dispatch_source_sha256"],
    }
    require(
        all(builder.sha256(path) == expected_hash for path, expected_hash in fingerprints.items()),
        "Frozen physical/configuration reference changed",
    )
    require(
        baseline["settings"]["sampling_time"] == 180 and baseline["settings"]["seed"] == 123,
        "Physical baseline clock/seed changed",
    )
    return {
        "settings": {
            "scenario_time_begin": manager.start_time.isoformat(),
            "scenario_time_end": manager.end_time.isoformat(),
            "episode_duration": 604800,
            "sampling_time": 180,
            "sim_steps_per_sample": 1,
            "scenario_files": None,
            "n_environments": 1,
            "n_episodes_play": 1,
            "use_random_time_slice": False,
            "environment": {"scenario_manager": manager},
            "agent": {"boiler_dispatch_mode": "quantity_temperature", "boiler_diagnostics": True},
        }
    }


@dataclass
class PreparedReplay:
    experiment: Any
    dataset: ReplayDataset
    manager: ReplayScenarioManager

    def summary(self) -> dict:
        return {
            "scenario": self.dataset.scenario,
            "variant": self.dataset.variant,
            "manifest_identity": self.dataset.manifest["scenario_design_id"],
            "data_path": str(self.dataset.path),
            "data_sha256": builder.sha256(self.dataset.path),
            "provenance_path": str(self.dataset.directory / "provenance.json"),
            "provenance_sha256": builder.sha256(self.dataset.directory / "provenance.json"),
            "canonical_minute_samples": 10080,
            "scenario_fmu_inputs": 23,
            "controller_sampling_s": 180,
            "controller_steps": 3360,
            "nominal_horizon_s": 604800,
            "last_archived_observation_s": 604740,
            "last_controller_decision_s": 604620,
            "last_applied_input_s": 604620,
            "terminal_observation_time_s": 604800,
            "terminal_observation_source_s": 604620,
            "terminal_observation_is_measurement": False,
            "unique_physical_input_ticks": 3360,
            "expected_logged_states": 3361,
            "boiler_dispatch_mode": "quantity_temperature",
            "warmup_s": 0,
            "forecast_semantics": "FUTURE_INFORMED_B0_NOT_CAUSAL",
            "causal_forecast_adapter": "NOT IMPLEMENTED",
            "physical_validity": "NOT YET VALIDATED",
            "execution_enabled": False,
            "simulation_executed": False,
            "remaining_execution_gates": [
                "physical smoke approval",
                "forecast product-tail policy",
                "causal replay adapter",
            ],
        }


@contextmanager
def prepare_replay(
    dataset: ReplayDataset, log_path: Path, *, fmu_contract: str = LEGACY_ID, fmu_path: Path | None = None
) -> Iterator[PreparedReplay]:
    manager = ReplayScenarioManager(dataset)
    agents = replay_agents(dataset)
    overwrite = replay_overwrite(dataset, manager, fmu_contract=fmu_contract, fmu_path=fmu_path)
    require(not log_path.exists(), "Replay bidding-log destination already exists")
    with forecast_environment(
        agents,
        "current",
        log_path,
        boiler_diagnostics=True,
        scenario_data_dir=dataset.directory,
        force_agents_config=True,
    ) as state_path:
        overwrite["paths"] = {"state_file_relpath": str(state_path)}
        experiment = EtaCtrl(
            root_path=HEATING_NETWORKS_ROOT,
            config_name="config",
            config_relpath="experiments/mbc",
            config_overwrite=overwrite,
        )
        # Configuration construction only. Environments/models are instantiated by .play(), not by this context.
        yield PreparedReplay(experiment, dataset, manager)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, choices=("S1", "S2", "S3"))
    parser.add_argument("--variant", required=True, choices=("ORIGINAL", "CORRECTED_AMBIENT"))
    parser.add_argument("--manifest", type=Path, default=builder.DEFAULT_MANIFEST)
    parser.add_argument("--design-id", default="MAS-PAPER-REVISION-A-2026-10-19-v1")
    parser.add_argument("--bundle-dir", type=Path)
    args = parser.parse_args()
    dataset = load_replay_dataset(
        args.scenario, args.variant, directory=args.bundle_dir, manifest_path=args.manifest, design_id=args.design_id
    )
    log_path = (
        HEATING_NETWORKS_ROOT / "results" / "replay_preparation" / f"{args.scenario}_{args.variant}_bidding_log.csv"
    )
    with prepare_replay(dataset, log_path) as prepared:
        print(json.dumps(prepared.summary(), indent=2))  # noqa: T201


if __name__ == "__main__":
    main()
