"""Intermediate market checkpoints on real MBC methods and explicitly NONPHYSICAL state stubs."""

from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from eta_ctrl.simulators import FMUSimulator
from fmpy.fmi2 import FMU2Slave

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import (
    replay_checkpoint as checkpoint,
    replay_smoke_runtime as runtime,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import load_replay_dataset
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    load_startup_context,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke_runtime import (
    advance_bounded,
    save_completed_episode,
)
from eta_factory_thermal_system_operation.tests.test_hnht_hnlt_mbc_logging import _snapshot
from eta_factory_thermal_system_operation.tests.test_replay_week import offline_case as week_case


@pytest.fixture(autouse=True)
def forbid_native(monkeypatch):
    def forbidden(*a, **k):
        pytest.fail("Market checkpoint tests must never instantiate/step a physical FMU")

    for cls, names in ((FMUSimulator, ("__init__", "step")), (FMU2Slave, ("__init__", "instantiate", "doStep"))):
        for name in names:
            monkeypatch.setattr(cls, name, forbidden)


@pytest.fixture(scope="module")
def dataset():
    return load_replay_dataset("S1", "ORIGINAL")


@pytest.fixture(scope="module")
def context(dataset):
    return load_startup_context(dataset)


@pytest.fixture
def case(monkeypatch, tmp_path, dataset, context):
    yield from week_case.__wrapped__(monkeypatch, tmp_path, dataset, context)


def run_prefix(env, controller, history, *, boundary):
    duration = 88200 if boundary else 1800
    env.episode_duration, env.n_episode_steps = duration, duration // 180
    original = env.step

    def step(action):
        observation, reward, terminated, _truncated, info = original(action)
        return observation, reward, terminated, env.n_steps == env.n_episode_steps, info

    env.step = step
    report = {}
    advance_bounded(env, controller, history, report, first_day_boundary=boundary)
    return report


@pytest.mark.parametrize("boundary", [False, True])
def test_prefix_keeps_priced_completed_intervals_and_pending_week_commitments(case, boundary, monkeypatch):
    env, controller, history, directory = case
    trace = run_prefix(env, controller, history, boundary=boundary)
    before = _snapshot(controller)
    contract = controller.market_episode_contract
    prices_before = list(contract.price_reads)
    controller._bidding_log_file.flush()
    log_before = Path(controller._bidding_log_path).read_bytes()
    # A partial stop must never invoke the old zero-price terminal reconstruction.
    monkeypatch.setattr(
        controller, "log_terminal_interval", lambda *a: pytest.fail("Premature terminal reconstruction")
    )
    report = {}
    save_completed_episode(env, controller, directory, report, env.n_episode_steps)
    saved = json.loads((directory / "market_checkpoint.json").read_text())
    assert saved["status"] == "PARTIAL_WEEK_CHECKPOINT"
    assert saved["economic_horizon_s"] == 604800
    assert not saved["week_finalized"]
    assert not saved["terminal_settlement_performed"]
    assert not contract.finalized
    expected = 97 if boundary else 1
    assert set(saved["markets"]) == {"HNHT", "HNLT"}
    for market in saved["markets"].values():
        assert market["completed_settlement_periods"] == expected
        assert market["physically_completed_periods"] == expected + 1
        assert market["awaiting_normal_settlement_interval_s"] == [env.episode_duration - 900, env.episode_duration]
    assert saved["last_accounted_observation_s"] == env.episode_duration - 180
    assert (
        saved["traders"]["StaticHeatingSystem"]["pending_book"]
        == controller.traders["StaticHeatingSystem"].trading_table
    )
    assert _snapshot(controller) == before
    assert contract.price_reads == prices_before
    assert Path(controller._bidding_log_path).read_bytes() == log_before
    assert not (directory / "terminal_market_audit.json").exists()
    assert (directory / "price_access.csv").is_file()
    assert (directory / "product_eligibility.csv").is_file()
    if boundary:
        assert any(o["issue_s"] == 86400 and o["delivery_end_s"] == 97200 and o["eligible"] for o in contract.offers)
        assert any(row["end_s"] > 88200 for row in contract.price_reads)
        assert len({row["simulator_identity"] for row in trace["lifecycle"]}) == 1
    assert env.resets == env.initializations == 1
    assert history.revealed_until_s == env.episode_duration


def test_checkpoint_rejects_duplicate_destination_without_rebilling(case):
    env, controller, history, directory = case
    run_prefix(env, controller, history, boundary=False)
    first = checkpoint.save_market_checkpoint(controller, directory, 1800)
    contents = (directory / "market_checkpoint.json").read_bytes()
    before = _snapshot(controller)
    with pytest.raises(ValueError, match="destination already exists"):
        checkpoint.save_market_checkpoint(controller, directory, 1800)
    assert first["markets"]["HNHT"]["completed_settlement_periods"] == 1
    assert (directory / "market_checkpoint.json").read_bytes() == contents
    assert _snapshot(controller) == before


@pytest.mark.parametrize("defect", ["unpriced", "duplicate_log", "incomplete_decisions", "finalized"])
def test_checkpoint_fails_closed_on_accounting_gaps(case, defect):
    env, controller, history, directory = case
    run_prefix(env, controller, history, boundary=False)
    if defect == "unpriced":
        controller.traders["StaticHeatingSystem"].trading_table_longtime[-1].pop("cost_balancing_energy_HNHT")
    elif defect == "duplicate_log":
        controller._bidding_log_file.flush()
        path = controller._bidding_log_path
        log = pd.read_csv(path)
        pd.concat([log, log.loc[log.settlement_status.eq("completed")]]).to_csv(path, index=False)
    elif defect == "incomplete_decisions":
        controller.market_episode_contract.decisions.pop()
    else:
        controller.market_episode_contract.finalized = True
    before = _snapshot(controller)
    with pytest.raises(ValueError, match=r"Unpriced|duplicate|Incomplete"):
        checkpoint.save_market_checkpoint(controller, directory, 1800)
    assert _snapshot(controller) == before
    assert not (directory / "market_checkpoint.json").exists()


def test_real_smoke_orchestration_binds_week_policy_and_saves_provenance_on_nonphysical_stub(case, monkeypatch):
    env, controller, _history, directory = case
    env.episode_duration, env.n_episode_steps = 1800, 10
    original = env.step

    def step(action):
        observation, reward, terminated, _, info = original(action)
        return observation, reward, terminated, env.n_steps == 10, info

    monkeypatch.setattr(env, "step", step)
    monkeypatch.setenv("MAS_LEGACY_UFH_ICTM_X1000", "1")
    monkeypatch.delenv("MBC_BIDDING_LOG_PATH", raising=False)
    # Fixture was prebound for other tests; the real runtime must bind its own fresh context/contract here.
    del controller.market_episode_contract

    class Experiment:
        model = controller
        _model = controller
        environments = SimpleNamespace(envs=[SimpleNamespace(unwrapped=env)])

        def prepare_run(self, **kwargs):
            return None

        def _prepare_environments(self, **kwargs):
            return None

        def prepare_model(self):
            return None

    @contextmanager
    def prepare(*args, **kwargs):
        yield Experiment(), None

    monkeypatch.setattr(runtime, "prepare_smoke", prepare)
    monkeypatch.setattr(runtime, "HeatingNetworks", type(env))  # Explicit nonphysical orchestration fixture.
    destination = directory / "NONPHYSICAL_ORCHESTRATION"
    destination.mkdir()
    report = runtime.run_local_smoke("S1", destination, {"status": "READY"}, acknowledge_assumed_schedule=True)
    assert report["status"] == "PASS"
    assert report["completed_controller_steps"] == 10
    p = report["execution_provenance"]
    assert p["git"]["commit"]
    assert p["units"]["flag_value"] == "1"
    assert p["units"]["runtime_assembly_calls"] == 0  # No native input path exists in this fixture.
    assert len(p["effective_agents_config_sha256"]) == 64
    assert report["market_checkpoint"]["markets"]["HNHT"]["completed_settlement_periods"] == 1
    assert controller.market_episode_contract.metadata["assumption_acknowledged"] is True
    assert not controller.market_episode_contract.finalized
    assert not (destination / "terminal_market_audit.json").exists()
    assert (destination / "physical_smoke.json").is_file()  # Temporary stub receipt, NOT physical evidence.
