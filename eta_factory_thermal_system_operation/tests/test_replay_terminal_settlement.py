"""NONPHYSICAL accounting fixtures: real trader/SO methods, never an FMU or training."""

from __future__ import annotations

from copy import deepcopy

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.core import EtaCtrl
from eta_ctrl.envs.sim_env import SimEnv

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import replay_market_contract as market
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import load_replay_dataset
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_terminal import (
    finalize_replay_market,
)
from eta_factory_thermal_system_operation.tests.test_hnht_hnlt_mbc_logging import (
    _observation,
    _snapshot,
    controller_factory as logging_controller_factory,
)
from eta_factory_thermal_system_operation.utils.mbc_utils.base.dynamic_object import DynamicObject


@pytest.fixture(autouse=True)
def forbid_physical_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("NONPHYSICAL settlement test attempted FMU/evaluation execution")

    monkeypatch.setattr(SimEnv, "_init_simulator", forbidden)
    monkeypatch.setattr(SimEnv, "step", forbidden)
    for name in ("play", "prepare_model", "_prepare_environments"):
        monkeypatch.setattr(EtaCtrl, name, forbidden)


@pytest.fixture(scope="module")
def dataset():
    return load_replay_dataset("S1", "ORIGINAL")


@pytest.fixture
def terminal_case(monkeypatch, tmp_path, dataset):
    controller = logging_controller_factory.__wrapped__(monkeypatch, tmp_path)(tmp_path / "bidding.csv")
    contract = market.bind_market_contract(controller, dataset, acknowledge_assumed_schedule=True)
    contract.decisions = list(range(0, 604800, 180))  # Unit fixture, NOT the full-loop integration evidence.
    # Finish earlier periods with the actual accounting callbacks. No bidding or market outcomes are fabricated.
    for second in range(0, 603901, 900):
        observation = _observation(controller, 0) | {"time": second, "scenario_time": second}
        for trader in controller.traders.values():
            trader.get_state(observation, 0)
        for operator in (t for t in controller.traders.values() if t.type == "system_operator"):
            for msg in operator.return_balancing_energy_price():
                controller.traders[msg["reciever_id"]].process_msg(msg)
    for step in range(1, 5):
        observation = _observation(controller, 0) | {"time": 603900 + step * 180, "scenario_time": 603900 + step * 180}
        observation["fHeatFlowRate_StaticHeating"] = -12.0
        for trader in controller.traders.values():
            trader.get_state(observation, step)
    # Matched accepted trade: final physical consumer withdrawal 3 kWh versus BUY 2.5 kWh at 0.2 EUR/kWh.
    for name, direction in (("StaticHeatingSystem", "buy"), ("CHP1System", "sell")):
        controller.traders[name].process_msg(
            {
                "type": "trade_msg",
                "trade_type": direction,
                "sender_id": "HNHT",
                "product_lead_time": 0,
                "product_type": 900,
                "quantity": 2.5,
                "price": 0.2,
            }
        )
    controller.time, controller.control_step = 604800, 0
    final = _observation(controller, 0)
    final["fHeatFlowRate_StaticHeating"] = -12.0
    episode = pd.DataFrame([final] * 3361)
    yield controller, episode, tmp_path
    controller.close_bidding_log()


def test_exact_terminal_energy_prices_money_and_idempotence(terminal_case, monkeypatch):
    controller, episode, directory = terminal_case
    before = _snapshot(controller)
    price_reads = deepcopy(controller.market_episode_contract.price_reads)
    for obj in (*controller.traders.values(), *controller.markets.values()):
        for name in ("trade", "clear", "set_actions"):
            if hasattr(obj, name):
                monkeypatch.setattr(obj, name, lambda *a, **k: pytest.fail("New terminal market/control event"))
    result = finalize_replay_market(controller, episode, directory)
    assert result["status"] == "SETTLED"
    assert result["financial_status"] == "COMPLETE_EXISTING_ACCOUNTING"
    assert result["already_settled"] is False
    assert result["extra_physical_step"] is False
    assert controller.market_episode_contract.price_reads == price_reads
    hot = result["markets"]["HNHT"]
    record = hot["terminal_records"]["StaticHeatingSystem"]
    # Independent expected-value fixture: -12 kW * 900 s / 3600 = -3 kWh.
    assert record["real_energy_neg"] == pytest.approx(3.0)
    assert record["cleared_energy_neg"] == pytest.approx(2.5)
    assert record["balancing_energy_HNHT"] == pytest.approx(0.5)
    assert record["cost_balancing_energy_HNHT"] == pytest.approx(0.3)
    assert record["balancing_energy_HNHT"] * record["cost_balancing_energy_HNHT"] == pytest.approx(0.15)
    assert record["cleared_energy_neg"] * record["price_neg"] == pytest.approx(0.5)
    assert hot["terminal_cleared_buy_kwh"] == hot["terminal_cleared_sell_kwh"] == 2.5
    assert all(row["completed_900s_periods"] == 672 for row in result["markets"].values())
    for name, trader in controller.traders.items():
        assert trader.trading_table_longtime[:-1] == before[name]["trading_table_longtime"]
    settled = _snapshot(controller)
    log_hash = (directory / "bidding.csv").read_bytes()
    receipt_hash = (directory / "terminal_market_audit.json").read_bytes()
    assert finalize_replay_market(controller, episode, directory) == result
    assert _snapshot(controller) == settled
    assert (directory / "bidding.csv").read_bytes() == log_hash
    assert (directory / "terminal_market_audit.json").read_bytes() == receipt_hash
    log = pd.read_csv(directory / "bidding.csv")
    assert len(log) == 2
    assert set(log.record_type) == {"terminal_settlement"}
    assert set(log.settlement_status) == {"completed"}
    assert set(log.settlement_end_s) == {604800}
    expected_hot = deepcopy(hot)
    result["markets"]["HNHT"]["terminal_records"]["StaticHeatingSystem"]["real_energy_neg"] = -999
    assert controller.traders["StaticHeatingSystem"].trading_table_longtime[-1]["real_energy_neg"] == pytest.approx(3)
    assert finalize_replay_market(controller, episode, directory)["markets"]["HNHT"] == expected_hot


def test_existing_so_price_rule_not_last_rate_or_new_auction(terminal_case):
    controller, episode, directory = terminal_case
    operator = controller.traders["BufferStorage_HNHT"]
    # The outgoing delivery book is NOT the incoming book used by the existing SO rule.
    operator.trading_table[0].update(price_neg=0.17, price_pos=0.24)
    outgoing = operator.return_balancing_energy_price()[0]
    assert outgoing["price_pos"] == pytest.approx(0.47)
    assert outgoing["price_neg"] == pytest.approx(0.54)
    result = finalize_replay_market(controller, episode, directory)
    assert result["terminal_balancing_price"]["HNHT"] == {"price_pos": 0.3, "price_neg": 0.3}
    assert operator.trading_table[0]["price_neg"] == operator.trading_table[0]["price_pos"] == 0


def test_already_settled_interval_is_detected_without_rebilling(terminal_case, monkeypatch):
    controller, episode, directory = terminal_case
    final = episode.iloc[-1].to_dict() | {"time": 604800, "scenario_time": 604800}
    for trader in controller.traders.values():
        trader.get_state(final, 0)
    for operator in (t for t in controller.traders.values() if t.type == "system_operator"):
        for msg in operator.return_balancing_energy_price():
            controller.traders[msg["reciever_id"]].process_msg(msg)
    before = _snapshot(controller)
    for trader in controller.traders.values():
        monkeypatch.setattr(trader, "process_msg", lambda *a, **k: pytest.fail("Duplicate settlement message"))
    result = finalize_replay_market(controller, episode, directory)
    assert result["status"] == "SETTLED"
    assert result["already_settled"] is True
    assert _snapshot(controller) == before


@pytest.mark.parametrize("defect", ["missing_messages", "nan_rate", "missing_input", "earlier_gap", "unbilled_roll"])
def test_invalid_settlement_fails_closed_without_ledger_changes(terminal_case, monkeypatch, defect):
    controller, episode, directory = terminal_case
    operator = controller.traders["BufferStorage_HNHT"]
    if defect == "missing_messages":
        monkeypatch.setattr(type(operator), "return_balancing_energy_price", lambda self: [])
    elif defect == "nan_rate":
        operator.trading_table[1]["price_neg"] = np.nan
    elif defect == "missing_input":
        del operator.trading_table[1]["price_neg"]
    elif defect == "earlier_gap":
        del controller.traders["StaticHeatingSystem"].trading_table_longtime[-1]["balancing_energy_HNHT"]
    else:
        final = episode.iloc[-1].to_dict() | {"time": 604800, "scenario_time": 604800}
        for trader in controller.traders.values():
            trader.get_state(final, 0)
    before = _snapshot(controller)
    result = finalize_replay_market(controller, episode, directory)
    assert result["status"] == "BLOCKED_EXISTING_SETTLEMENT_RULE"
    assert result["financial_status"] == "BLOCKED"
    assert result["terminal_balancing_price"] is None
    assert _snapshot(controller) == before
    assert not (directory / "bidding.csv").exists()
    assert finalize_replay_market(controller, episode, directory) == result


@pytest.mark.parametrize(
    "defect", ["early_endpoint", "missing_row", "terminated", "missing_decision", "missing_observation"]
)
def test_interrupted_or_incomplete_run_cannot_settle(terminal_case, defect):
    controller, episode, directory = terminal_case
    if defect == "early_endpoint":
        controller.time = 604620
    elif defect == "missing_row":
        episode = episode.iloc[:-1]
    elif defect == "terminated":
        episode.loc[3360, "terminate_step"] = 1
    elif defect == "missing_decision":
        controller.market_episode_contract.decisions.pop()
    else:
        controller.traders["StaticHeatingSystem"].observations.pop()
    before = _snapshot(controller)
    with pytest.raises(ValueError, match=r"missing|Missing|Incomplete"):
        finalize_replay_market(controller, episode, directory)
    assert _snapshot(controller) == before
    assert not (directory / "terminal_market_audit.json").exists()


def test_policy_is_owner_approved_but_not_historically_verified(dataset):
    contract = market.ReplayMarketContract(dataset, acknowledge_assumed_schedule=True)
    policy = contract.policy
    assert policy["price_information_policy"] == "assumed_exogenous_known_ahead_tariff_v1"
    assert policy["schema_version"] == 2
    assert set(policy["information_classes"]) == {"A", "B", "C", "D", "E"}
    assert policy["historical_publication_availability"] == "NOT_VERIFIED"
    assert policy["forecast_provider_independent"] is True
    assert policy["physical_execution_enabled"] is False


@pytest.mark.parametrize("provider_id", ["persistence", "ridge_regression", "nonlinear_future_provider"])
def test_tariff_binding_does_not_select_or_replace_forecast_provider(dataset, monkeypatch, tmp_path, provider_id):
    controller = logging_controller_factory.__wrapped__(monkeypatch, tmp_path)()
    consumer = controller.traders["StaticHeatingSystem"]
    provider = object()  # Binding identity test only: no model is loaded or trained.
    consumer.demand_forecast_provider = provider
    consumer.demand_forecast_provider_id = provider_id
    contract = market.bind_market_contract(controller, dataset, acknowledge_assumed_schedule=True)
    assert consumer.demand_forecast_provider is provider
    assert consumer.demand_forecast_provider_id == provider_id
    contract.before_decision(0)
    assert contract.allow_offer(0, 900, 0)
    expected = DynamicObject(str(dataset.path), "unused", market.PRICE_COLUMNS[0]).get_values(0, 900)
    pd.testing.assert_frame_equal(
        contract.price_reader(market.PRICE_COLUMNS[0], "test").get_values(0, 900), expected[["value"]]
    )


def test_existing_completed_terminal_log_is_not_duplicated(terminal_case):
    controller, episode, directory = terminal_case
    result = finalize_replay_market(controller, episode, directory)
    snapshot = _snapshot(controller)
    contents = (directory / "bidding.csv").read_bytes()
    # Fresh runtime guard, existing actual terminal ledgers and CSV. Never rebill storage costs.
    del controller.market_episode_contract.terminal_receipt
    controller.market_episode_contract.finalized = False
    receipt_directory = directory / "recheck"
    receipt_directory.mkdir()
    recovered = finalize_replay_market(controller, episode, receipt_directory)
    assert recovered["status"] == "SETTLED"
    assert recovered["already_settled"] is True
    assert recovered["markets"] == result["markets"]
    assert (directory / "bidding.csv").read_bytes() == contents
    assert _snapshot(controller) == snapshot


def test_duplicate_finalization_cannot_relabel_changed_physical_evidence(terminal_case):
    controller, episode, directory = terminal_case
    finalize_replay_market(controller, episode, directory)
    snapshot = _snapshot(controller)
    changed = episode.copy(deep=True)
    changed.loc[3360, "fHeatFlowRate_StaticHeating"] = -100
    with pytest.raises(ValueError, match="Conflicting already-settled physical evidence"):
        finalize_replay_market(controller, changed, directory)
    assert _snapshot(controller) == snapshot
