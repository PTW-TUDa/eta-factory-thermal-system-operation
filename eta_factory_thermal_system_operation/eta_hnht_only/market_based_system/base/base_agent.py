from __future__ import annotations

from typing import Any

import pandas as pd


class BaseAgent:
    def __init__(
        self, agent_name: str, agent_type: str, agent_config: dict[str, Any], experiment_config: dict[str, Any]
    ):
        self.name = agent_name
        self.type = agent_type
        self.agent_config = agent_config
        self.experiment_config = experiment_config
        self.products = dict(zip(experiment_config["products"][0], experiment_config["products"][1], strict=False))
        self.trading_time = min(self.products.keys())
        self.trading_table_longtime: list[dict[str, Any]] = []

    def setup_agent(self) -> None:
        raise NotImplementedError

    def process_msg(self, msg: dict[str, Any]) -> None:
        raise NotImplementedError

    def return_agent_type(self) -> str:
        return self.type

    def return_trading_table_longtime(self) -> pd.DataFrame:
        return pd.DataFrame.from_records(self.trading_table_longtime)
