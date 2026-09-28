from __future__ import annotations

import argparse
import json
import logging
import os
import pathlib
import sys

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24
ROOT_PATH = HNHT_ROOT
CONFIG_RELPATH = "experiments/mbc"
CONFIG_NAME = "config"
MBC_AGENTS_CONFIG_FILENAME = "eta_hnht_only_mbc_agents.json"
MBC_EXPECT_MODE = "sim"
SERIES_NAME = "sim_mbc_control"
RUN_NAME = "experiment_1"
FORECAST_PROVIDERS = (
    "legacy_scenario_window",
    "oracle_mean",
    "persistence",
    "ridge_regression",
)
CLEARING_ORDERS = ("forward_first", "near_term_first")
PRICE_REGIMES = ("scenario", "constant")
DEFAULT_EP0_PRICES = {
    "electricity_eur_per_kwh": 0.28711,
    "fuel_eur_per_kwh": 0.08,
    "feed_in_eur_per_kwh": 0.19115,
    "self_consumption_eur_per_kwh": 0.04,
}
PRODUCT_PORTFOLIOS = {
    "short_only": ((900, (0,)),),
    "spot_nested": ((900, (0,)), (3600, (0,))),
    "one_step_forward": ((900, (0,)), (3600, (0, 3600))),
    "current": ((900, (0,)), (3600, (0, 3600, 7200))),
}


def _apply_mbc_controller_env(agents_config_path: pathlib.Path) -> None:
    os.environ["MBC_AGENTS_CONFIG_PATH"] = str(agents_config_path)
    os.environ["MBC_EXPECT_MODE"] = MBC_EXPECT_MODE


def _ensure_package_on_sys_path(root_path: pathlib.Path) -> None:
    if str(root_path) not in sys.path:
        sys.path.insert(0, str(root_path))


def _ensure_default_bidding_log_path(root_path: pathlib.Path, series_name: str, run_name: str) -> None:
    if os.environ.get("MBC_BIDDING_LOG_PATH"):
        return
    bidding_dir = root_path / "results" / series_name
    bidding_dir.mkdir(parents=True, exist_ok=True)
    path = bidding_dir / f"{run_name}_bidding_log.csv"
    os.environ["MBC_BIDDING_LOG_PATH"] = str(path)
    logger.info("Bidding log: %s", path)


def _scenario_csv_path(root_path: pathlib.Path, config_name: str) -> pathlib.Path:
    config_path = root_path / CONFIG_RELPATH / f"{config_name}.json"
    with config_path.open(encoding="utf-8") as f:
        cfg = json.load(f)
    rel = cfg["paths"]["scenarios_relpath"]
    name = cfg["settings"]["scenario_files"][0]["path"]
    return (root_path / rel / name).resolve()


def _assert_scenario_csv_present(root_path: pathlib.Path, config_name: str) -> None:
    scenario_csv = _scenario_csv_path(root_path, config_name)
    if scenario_csv.is_file():
        return
    raise FileNotFoundError(
        f"Scenario data file not found: {scenario_csv}\n"
        "Obtain ETAFactory_HNHT_ScenarioData.csv (see README.md, section "
        "'Get Historical Scenario Data') and place it under "
        "eta_hnht_only/data/."
    )


def _variant_agents_config(
    root_path: pathlib.Path,
    provider: str | None,
    series_name: str,
    product_portfolio: str | None = None,
    clearing_order: str | None = None,
    price_regime: str | None = None,
    constant_prices: dict[str, float] | None = None,
) -> pathlib.Path:
    base_path = root_path / "controller" / MBC_AGENTS_CONFIG_FILENAME
    if provider is None and product_portfolio is None and clearing_order is None and price_regime is None:
        return base_path

    with base_path.open(encoding="utf-8") as handle:
        config = json.load(handle)
    if provider is not None:
        static_heating = next(agent for agent in config["agents"] if agent["name"] == "StaticHeatingSystem")
        static_heating["config"]["model_config"]["model_parameters"]["forecast_provider"] = provider
    if product_portfolio is not None:
        _apply_product_portfolio(config, product_portfolio)
    if clearing_order is not None:
        config["environment_specific"]["clearing_order"] = clearing_order
    if price_regime is not None:
        config["environment_specific"]["price_regime"] = price_regime
        if price_regime == "constant":
            config["environment_specific"]["constant_prices"] = constant_prices or DEFAULT_EP0_PRICES
    variant_path = root_path / "results" / series_name / "agents_config.json"
    variant_path.parent.mkdir(parents=True, exist_ok=True)
    variant_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return variant_path


def _apply_product_portfolio(config: dict[str, object], portfolio_name: str) -> None:
    selected = PRODUCT_PORTFOLIOS[portfolio_name]
    environment = config["environment_specific"]
    original_durations, original_lead_times = environment["products"]
    original_products = dict(zip(original_durations, original_lead_times, strict=False))

    for duration, leads in selected:
        if duration not in original_products or any(lead not in original_products[duration] for lead in leads):
            raise ValueError(f"portfolio {portfolio_name!r} is not a subset of the base product configuration")

    for agent in config["agents"]:
        if agent["type"] == "market":
            continue
        parameters = agent["config"]["model_config"]["model_parameters"]
        allocation_keys = (
            ("buy_product_allocation", "sell_product_allocation")
            if agent["type"] in {"storage", "system_operator"}
            else ("product_allocation",)
        )
        for key in allocation_keys:
            original_rows = parameters[key]
            allocation = {
                duration: dict(zip(original_products[duration], row, strict=False))
                for duration, row in zip(original_durations, original_rows, strict=False)
            }
            parameters[key] = [[allocation[duration][lead] for lead in leads] for duration, leads in selected]

    environment["products"] = [
        [duration for duration, _ in selected],
        [list(leads) for _, leads in selected],
    ]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forecast-provider", choices=FORECAST_PROVIDERS)
    parser.add_argument("--product-portfolio", choices=tuple(PRODUCT_PORTFOLIOS))
    parser.add_argument("--clearing-order", choices=CLEARING_ORDERS)
    parser.add_argument("--price-regime", choices=PRICE_REGIMES)
    parser.add_argument(
        "--constant-electricity-price",
        type=float,
        default=DEFAULT_EP0_PRICES["electricity_eur_per_kwh"],
    )
    parser.add_argument("--constant-fuel-price", type=float, default=DEFAULT_EP0_PRICES["fuel_eur_per_kwh"])
    parser.add_argument("--constant-feed-in-price", type=float, default=DEFAULT_EP0_PRICES["feed_in_eur_per_kwh"])
    parser.add_argument(
        "--constant-self-consumption-remuneration",
        type=float,
        default=DEFAULT_EP0_PRICES["self_consumption_eur_per_kwh"],
    )
    parser.add_argument("--scenario-start", default="2025-09-26 00:00")
    parser.add_argument("--scenario-end", default="2025-12-01 00:00")
    parser.add_argument("--duration-days", type=int, default=14)
    parser.add_argument("--series-name", default=SERIES_NAME)
    parser.add_argument("--run-name", default=RUN_NAME)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.duration_days <= 0:
        raise ValueError("duration-days must be positive")
    constant_prices = {
        "electricity_eur_per_kwh": args.constant_electricity_price,
        "fuel_eur_per_kwh": args.constant_fuel_price,
        "feed_in_eur_per_kwh": args.constant_feed_in_price,
        "self_consumption_eur_per_kwh": args.constant_self_consumption_remuneration,
    }
    agents_config_path = _variant_agents_config(
        ROOT_PATH,
        args.forecast_provider,
        args.series_name,
        args.product_portfolio,
        args.clearing_order,
        args.price_regime,
        constant_prices,
    )
    _apply_mbc_controller_env(agents_config_path)
    _ensure_package_on_sys_path(ROOT_PATH)
    _ensure_default_bidding_log_path(ROOT_PATH, args.series_name, args.run_name)
    _assert_scenario_csv_present(ROOT_PATH, CONFIG_NAME)

    config_overwrite = {
        "settings": {
            "scenario_time_begin": args.scenario_start,
            "scenario_time_end": args.scenario_end,
            "use_random_time_slice": False,
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * args.duration_days,
            "sampling_time": 60 * 3,  # 3 min
            "plot_interval": 1,
            "environment": {
                "consider_algorithm_permission": False,
                "buffer_storage_upper_init_range": [60, 60],
                "buffer_storage_mid_init_range": [50, 50],
                "buffer_storage_lower_init_range": [45, 45],
                "vsi_storage_upper_init_range": [65, 65],
                "vsi_storage_mid_init_range": [55, 55],
                "vsi_storage_lower_init_range": [53.5, 53.5],
            },
        },
    }
    if args.price_regime == "constant":
        config_overwrite["environment_specific"] = {"constant_energy_prices": constant_prices}

    evaluation = HNHTEvaluationRunner()
    experiment = EtaCtrl(
        root_path=ROOT_PATH,
        config_name=CONFIG_NAME,
        config_overwrite=evaluation.config_overwrite(config_overwrite),
        config_relpath=CONFIG_RELPATH,
    )
    evaluation.evaluate(experiment, series_name=args.series_name, run_name=args.run_name)


if __name__ == "__main__":
    main()
