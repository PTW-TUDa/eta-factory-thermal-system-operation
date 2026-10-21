"""Real controller/market/accounting tests with nonphysical observations; no FMU or ML."""

from __future__ import annotations

import copy
import json

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.core import EtaCtrl
from eta_ctrl.envs.sim_env import SimEnv

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import replay_market_contract as market
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import load_replay_dataset
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_history import (
    CONSUMERS,
    ReplayObservationHistory,
    bind_startup_history,
    load_startup_context,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_terminal import (
    finalize_replay_market,
)
from eta_factory_thermal_system_operation.tests.test_hnht_hnlt_mbc_logging import (
    _observation,
    _snapshot,
    controller_factory as logging_controller_factory,
)
from eta_factory_thermal_system_operation.tests.test_replay_startup_context import first_consumer_bids
from eta_factory_thermal_system_operation.utils.mbc_utils.base.dynamic_object import DynamicObject
from eta_factory_thermal_system_operation.utils.mbc_utils.components.converter import ConverterAgent


@pytest.fixture(autouse=True)
def no_physical_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Market-contract tests must never instantiate or step an FMU")

    monkeypatch.setattr(SimEnv, "_init_simulator", forbidden)
    for name in ("play", "prepare_model", "_prepare_environments"):
        monkeypatch.setattr(EtaCtrl, name, forbidden)


@pytest.fixture(scope="module")
def dataset():
    return load_replay_dataset("S1", "ORIGINAL")


@pytest.fixture
def controller_factory(monkeypatch, tmp_path):
    return logging_controller_factory.__wrapped__(monkeypatch, tmp_path)


@pytest.fixture(scope="module")
def context(dataset):
    return load_startup_context(dataset)


def test_unknown_or_claimed_published_availability_fails_closed(dataset, monkeypatch):
    with pytest.raises(ValueError, match="explicitly acknowledge"):
        market.ReplayMarketContract(dataset)
    policy = market.load_policy()
    policy["price_information_policy"] = "historically_verified_day_ahead"
    monkeypatch.setattr(market.json, "loads", lambda _: policy)
    with pytest.raises(ValueError, match="Unsupported replay"):
        market.load_policy()


def test_cli_without_assumption_creates_no_audit_or_experiment(dataset, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(market, "load_replay_dataset", lambda *args, **kwargs: dataset)
    monkeypatch.setattr(market, "HEATING_NETWORKS_ROOT", tmp_path)
    assert market.main(["--scenario", "S1", "--save-report"]) == 2
    assert "Unknown historical price availability" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())


def test_price_schedule_requires_an_eligible_offer_not_only_acknowledgement(dataset):
    contract = market.ReplayMarketContract(dataset, acknowledge_assumed_schedule=True)
    contract.before_decision(3600)
    with pytest.raises(ValueError, match="no eligible product"):
        contract.price_reader(market.PRICE_COLUMNS[0], "test").get_values(3600, 7200)
    with pytest.raises(ValueError, match="rewound replay market clock"):
        contract.before_decision(0)


@pytest.mark.parametrize(("duration", "lead"), market.PRODUCTS)
@pytest.mark.parametrize(("end_offset", "expected"), [(-180, True), (0, True), (1, False), (180, False)])
def test_complete_delivery_half_open_interval(duration, lead, end_offset, expected):
    issue = market.HORIZON_S - duration - lead + end_offset
    assert market.delivery_fits(issue, duration, lead) is expected


@pytest.mark.parametrize(
    ("duration", "lead", "last", "first"),
    [(900, 0, 603900, 604800), (3600, 0, 601200, 604800), (3600, 3600, 597600, 601200), (3600, 7200, 594000, 597600)],
)
def test_last_and_first_issues_on_actual_schedule(dataset, duration, lead, last, first):
    contract = market.ReplayMarketContract(dataset, acknowledge_assumed_schedule=True)
    contract.before_decision(last)
    assert contract.allow_offer(last, duration, lead)
    assert contract.offers[-1]["delivery_end_s"] == 604800
    if first < 604800:
        contract.before_decision(first)
        assert not contract.allow_offer(first, duration, lead)
        assert contract.offers[-1]["reason"] == "delivery_exceeds_horizon"
    else:
        with pytest.raises(ValueError, match="No post-terminal"):
            contract.before_decision(first)


def test_180_second_steps_are_not_all_product_issue_times(dataset):
    contract = market.ReplayMarketContract(dataset, acknowledge_assumed_schedule=True)
    contract.before_decision(604620)
    assert not contract.allow_offer(604620, 900, 0)
    assert contract.offers[-1]["reason"] == "off_schedule"


def test_hour_166_original_failure_and_filtered_price_success(dataset):
    source = DynamicObject(str(dataset.path), "unused", market.PRICE_COLUMNS[0])
    assert source.get_values(604800, 608400).empty
    converter = ConverterAgent.__new__(ConverterAgent)
    converter._constant_prices = None
    converter._electricity_price_forecast = source
    with pytest.raises(ValueError, match="no values"):
        converter._electricity_price({}, 604800, 608400)
    contract = market.ReplayMarketContract(dataset, acknowledge_assumed_schedule=True)
    reader = contract.price_reader(market.PRICE_COLUMNS[0], "CHP1System")
    for instant in (594000, 597600, 601200, 603900, 604620):
        contract.before_decision(instant)
        for duration, lead in market.PRODUCTS:
            if contract.allow_offer(instant, duration, lead):
                values = reader.get_values(instant + lead, instant + lead + duration)
                assert len(values) == duration // 60
                assert values.index.max() <= 604740
    with pytest.raises(ValueError, match="finite replay schedule"):
        reader.get_values(604800, 608400)


def test_prices_preserve_parser_values_units_signs_and_cannot_read_loads(dataset):
    contract = market.ReplayMarketContract(dataset, acknowledge_assumed_schedule=True)
    contract.before_decision(0)
    assert contract.allow_offer(0, 3600, 7200)
    for signal in market.PRICE_COLUMNS:
        original = DynamicObject(str(dataset.path), "unused", signal).get_values(7200, 10800)["value"]
        observed = contract.price_reader(signal, "test").get_values(7200, 10800)
        assert observed.columns.tolist() == ["value"]
        np.testing.assert_array_equal(observed.value, original)
        assert contract.price_reads[-1]["unit"] == "EUR/kWh"
        assert contract.price_reads[-1]["publication_time"] is None
    negative = pd.Series(-0.07, index=range(0, 604800, 60))
    reader = market.ReplayPriceWindow(negative, market.PRICE_COLUMNS[0], contract, "negative_unit_fixture")
    assert reader.get_values(7200, 10800).value.mean() == pytest.approx(-0.07)
    with pytest.raises(ValueError, match="not an approved external tariff"):
        contract.price_reader("static_heating_thermal_load", "forbidden")
    assert set(contract._prices) == set(market.PRICE_COLUMNS)


def test_future_demand_cannot_leak_through_prices_into_consumer_bids(dataset, context):
    future = copy.deepcopy(dataset)
    future.minute_data.loc[:, list(CONSUMERS.values())] = -99999.0
    before, consumers_before, _ = first_consumer_bids(dataset, context)
    after, consumers_after, _ = first_consumer_bids(future, context)
    schedules = []
    for data in (dataset, future):
        contract = market.ReplayMarketContract(data, acknowledge_assumed_schedule=True)
        contract.before_decision(0)
        contract.allow_offer(0, 3600, 7200)
        schedules.append(contract.price_reader(market.PRICE_COLUMNS[0], "test").get_values(7200, 10800))
    pd.testing.assert_frame_equal(*schedules)
    for name in CONSUMERS:
        assert consumers_before[name].latest_forecasts == consumers_after[name].latest_forecasts
        assert [(r["quantity"], r["price"], r["order_type"]) for r in before[name]] == [
            (r["quantity"], r["price"], r["order_type"]) for r in after[name]
        ]


@pytest.mark.parametrize("defect", ["missing", "nonfinite"])
def test_price_holes_fail_closed_instead_of_fallback(dataset, defect):
    contract = market.ReplayMarketContract(dataset, acknowledge_assumed_schedule=True)
    values = contract._prices[market.PRICE_COLUMNS[0]].copy(deep=True)
    if defect == "missing":
        values = values.drop(index=604740)
    else:
        values.loc[604740] = np.nan
    with pytest.raises(ValueError, match="Incomplete/nonfinite"):
        market.ReplayPriceWindow(values, market.PRICE_COLUMNS[0], contract, "invalid_unit_fixture")


@pytest.mark.parametrize("scenario", ["S1", "S2", "S3"])
@pytest.mark.parametrize("variant", ["ORIGINAL", "CORRECTED_AMBIENT"])
def test_complete_offline_schedule_is_identical_across_scenarios_and_variants(scenario, variant):
    data = load_replay_dataset(scenario, variant)
    report, contract = market.offline_audit(data, acknowledge_assumed_schedule=True)
    assert report["scheduled_control_transitions"] == 3360
    assert contract.decisions == list(range(0, 604800, 180))
    assert report["eligible_products"] == 1173
    assert report["rejected_new_products"] == 3
    assert report["price_windows_verified"] == 3519
    assert max(row["end_s"] for row in contract.price_reads) == 604800
    assert contract.metadata["source_days_utc"] == data.manifest["scenarios"][scenario]["source_days_utc"]
    assert len(contract.metadata["source_days_utc"]) == 7
    assert contract.metadata["policy"] == market.load_policy()
    assert contract.metadata["forecast_variant_specific_rules"] is False
    assert report["simulation_executed"] is False
    assert report["benchmark_status"] == "BLOCKED"


def test_default_controller_and_eligible_replay_actions_are_unchanged(controller_factory, dataset):
    original, adapted = controller_factory(), controller_factory()
    before = _snapshot(adapted)
    contract = market.bind_market_contract(adapted, dataset, acknowledge_assumed_schedule=True)
    assert _snapshot(adapted) == before
    # Make the comparison independent of price-regime choice: both receive the same archived readers.
    for name, trader in original.traders.items():
        for attribute in ("_electricity_price_forecast", "_fuel_price_forecast", "_feed_in_tariff_forecast"):
            if hasattr(trader, attribute):
                setattr(trader, attribute, getattr(adapted.traders[name], attribute))
    for _ in range(10):
        observation = _observation(original, 0)
        # Original has no hook; establish reader authorization explicitly for this comparison only.
        contract.before_decision(original.time)
        if original.time % 900 == 0:
            for duration, lead in market.PRODUCTS:
                if original.time % duration == 0:
                    contract.allow_offer(original.time, duration, lead)
        expected = original.control_rules(observation)
        actual = adapted.control_rules(observation)
        np.testing.assert_array_equal(expected, actual)
        assert _snapshot(original) == _snapshot(adapted)
    assert not hasattr(original, "market_episode_contract")


def test_actual_controller_full_week_clock_market_and_final_energy_without_fmu(
    controller_factory, dataset, context, tmp_path
):
    controller = controller_factory(tmp_path / "bidding.csv")
    history = ReplayObservationHistory(dataset, context)
    bind_startup_history(controller, dataset, history)
    provider_ids = {name: id(controller.traders[name].demand_forecast_provider) for name in CONSUMERS}
    contract = market.bind_market_contract(controller, dataset, acknowledge_assumed_schedule=True)
    assert {name: id(controller.traders[name].demand_forecast_provider) for name in CONSUMERS} == provider_ids
    states = []
    for step in range(3360):
        assert controller.time == history.revealed_until_s == step * 180
        observation = _observation(controller, 0)  # Fixed nonphysical probe, not simulated thermal response.
        states.append(observation)
        assert np.isfinite(controller.control_rules(observation)).all()
        history.reveal_completed((step + 1) * 180)
    states.append(_observation(controller, 0))
    assert contract.decisions == list(range(0, 604800, 180))
    assert all(contract.decisions.count(day * 86400) == 1 for day in range(1, 7))
    assert len(contract.offers) == 1176
    assert sum(not row["eligible"] for row in contract.offers) == 3
    assert max(row["end_s"] for row in contract.price_reads) == 604800
    assert history.revealed_until_s == 604800
    before = _snapshot(controller)
    result = finalize_replay_market(controller, pd.DataFrame(states), tmp_path)
    assert result["status"] == "SETTLED"
    assert result["outstanding_post_terminal_commitments"] == []
    assert result["terminal_balancing_price"] == {
        network: {"price_pos": 0.3, "price_neg": 0.3} for network in ("HNHT", "HNLT")
    }
    assert all(row["completed_900s_periods"] == 672 for row in result["markets"].values())
    for name, trader in controller.traders.items():
        assert len(trader.trading_table_longtime) == len(before[name]["trading_table_longtime"]) + 1
        assert trader.trading_table_longtime[-2]["time"] == 603900
        assert trader.trading_table_longtime[-1]["time"] == 604800
    completed = _snapshot(controller)
    assert finalize_replay_market(controller, pd.DataFrame(states), tmp_path) == result
    assert _snapshot(controller) == completed
    contract.save(tmp_path)
    metadata = json.loads((tmp_path / "market_terminal_contract.json").read_text())
    assert metadata["policy"] == market.load_policy()
    assert metadata["publication_timestamps_present"] is False
    with pytest.raises(ValueError, match="Finalized or rewound"):
        controller.control_rules(states[-1])
    assert controller.time == 604800
    assert _snapshot(controller) == completed
    controller.close_bidding_log()
    log = pd.read_csv(tmp_path / "bidding.csv")
    assert len(log) == 2 * 1173 + 2
    settled = log.loc[log.settlement_end_s.notna()]
    assert not settled.duplicated(["market_id", "settlement_end_s"]).any()
    for network in ("HNHT", "HNLT"):
        assert settled.loc[settled.market_id.eq(network), "settlement_end_s"].tolist() == list(range(900, 604801, 900))
    for name in CONSUMERS:
        assert set(log[f"forecast_status_{name}"].dropna()) == {"ok"}
        assert set(log[f"forecast_provider_id_{name}"].dropna()) == {"persistence"}
        assert log[f"actual_target_kw_{name}"].isna().all()
    assert (log.total_cleared_buy_qty - log.total_cleared_sell_qty).abs().max() < 1e-9


@pytest.mark.parametrize("outstanding", [False, True])
def test_terminal_accounting_preserves_accepted_commitments_and_blocks_incomplete_accounting(
    controller_factory, dataset, tmp_path, outstanding
):
    controller = controller_factory(tmp_path / "terminal_bidding.csv")
    contract = market.bind_market_contract(controller, dataset, acknowledge_assumed_schedule=True)
    # Unit-level terminal setup; the separate integration test actually advances all 3360 controller ticks.
    contract.decisions = list(range(0, 604800, 180))
    for step in range(5):
        obs = _observation(controller, 0) | {"time": 603900 + step * 180, "scenario_time": 603900 + step * 180}
        for trader in controller.traders.values():
            trader.get_state(obs, step)
    consumer = controller.traders["StaticHeatingSystem"]
    consumer.process_msg(
        {
            "type": "trade_msg",
            "trade_type": "buy",
            "sender_id": "HNHT",
            "product_lead_time": 0,
            "product_type": 3600 if outstanding else 900,
            "quantity": 2.5,
            "price": 0.2,
        }
    )
    controller.time, controller.control_step = 604800, 0
    episode = pd.DataFrame([_observation(controller, 0)] * 3361)
    before = _snapshot(controller)
    with pytest.raises(ValueError, match="Final physical state/complete episode missing"):
        finalize_replay_market(controller, episode.iloc[:-1], tmp_path)
    assert not (tmp_path / "terminal_market_audit.json").exists()
    assert _snapshot(controller) == before
    report = finalize_replay_market(controller, episode, tmp_path)
    assert _snapshot(controller) == before
    assert report["accepted_commitments_cancelled"] is False
    if outstanding:
        assert report["status"] == "BLOCKED_OUTSTANDING_ACCEPTED_COMMITMENTS"
        assert not (tmp_path / "terminal_energy.csv").exists()
    else:
        assert report["status"] == "BLOCKED_EXISTING_SETTLEMENT_RULE"
        assert report["financial_status"] == "BLOCKED"
        assert "Unbalanced accepted terminal trades" in report["blocker"]
    assert finalize_replay_market(controller, episode, tmp_path) == report
    assert _snapshot(controller) == before
    controller.close_bidding_log()
