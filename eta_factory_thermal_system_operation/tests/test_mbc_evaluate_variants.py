from __future__ import annotations

import json
import shutil
from pathlib import Path

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.evaluate import (
    MBC_AGENTS_CONFIG_FILENAME,
    _variant_agents_config,
)


def test_variant_config_projects_products_and_allocations(tmp_path):
    source_root = Path(__file__).resolve().parents[1] / "eta_hnht_only"
    root = tmp_path / "eta_hnht_only"
    controller_dir = root / "controller"
    controller_dir.mkdir(parents=True)
    shutil.copyfile(
        source_root / "controller" / MBC_AGENTS_CONFIG_FILENAME,
        controller_dir / MBC_AGENTS_CONFIG_FILENAME,
    )

    path = _variant_agents_config(
        root,
        provider="persistence",
        series_name="overlap-test",
        product_portfolio="spot_nested",
        clearing_order="near_term_first",
        price_regime="constant",
        constant_prices={
            "electricity_eur_per_kwh": 0.25,
            "fuel_eur_per_kwh": 0.08,
            "feed_in_eur_per_kwh": 0.12,
            "self_consumption_eur_per_kwh": 0.04,
        },
    )
    config = json.loads(path.read_text(encoding="utf-8"))

    assert config["environment_specific"]["products"] == [[900, 3600], [[0], [0]]]
    assert config["environment_specific"]["clearing_order"] == "near_term_first"
    assert config["environment_specific"]["price_regime"] == "constant"
    assert config["environment_specific"]["constant_prices"]["electricity_eur_per_kwh"] == 0.25
    for agent in config["agents"]:
        if agent["type"] == "market":
            continue
        parameters = agent["config"]["model_config"]["model_parameters"]
        keys = (
            ("buy_product_allocation", "sell_product_allocation")
            if agent["type"] in {"storage", "system_operator"}
            else ("product_allocation",)
        )
        for key in keys:
            assert [len(row) for row in parameters[key]] == [1, 1]
