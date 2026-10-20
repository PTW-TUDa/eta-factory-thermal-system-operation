"""Replay-only final energy audit, reusing the existing copy-based terminal logger."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import require
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract import HORIZON_S


def finalize_replay_market(controller, episode: pd.DataFrame, directory: Path) -> dict:
    """Never settle hypothetical deliveries or introduce a balancing-price assumption."""
    contract = controller.market_episode_contract
    require(not contract.finalized, "Terminal interval has already been audited")
    require(
        controller.time == HORIZON_S
        and controller.control_step == 0
        and len(episode) == 3361
        and not bool(episode.terminate_step.iloc[-1]),
        "Final physical state/complete episode missing; cannot reconstruct terminal energy",
    )
    require(contract.decisions == list(range(0, HORIZON_S, 180)), "Missing, duplicate or extra terminal decisions")
    require(episode.index.tolist() == list(range(3361)), "Missing or unordered completed state-log rows")
    require(np.isfinite(episode.to_numpy(dtype=float)).all(), "Nonfinite or missing terminal episode measurements")
    require(
        all(
            trader.observations and trader.observations[-1]["time"] == HORIZON_S - 180
            for trader in controller.traders.values()
        ),
        "Incomplete last physical accounting interval",
    )
    outstanding = []
    for name, trader in controller.traders.items():
        keys = {"cleared_energy_pos", "cleared_energy_neg"} | {
            f"{p}_{market}"
            for p in trader.products
            for market in trader.agent_config["base_config"]["connections_markets"]
        }
        for offset, record in enumerate(trader.trading_table[1:], 1):
            require(all(math.isfinite(float(record[key])) for key in keys), "Nonfinite pending accepted commitment")
            if any(float(record[key]) != 0 for key in keys):
                outstanding.append(
                    {"agent": name, "delivery_start_s": HORIZON_S + (offset - 1) * 900, "record": dict(record)}
                )
    report = {
        "endpoint_s": HORIZON_S,
        "accepted_commitments_cancelled": False,
        "outstanding_post_terminal_commitments": outstanding,
        "terminal_interval_s": [HORIZON_S - 900, HORIZON_S],
        "terminal_balancing_price": None,
        "financial_status": "CENSORED_FINAL_900S_BALANCING_MONEY",
        "financial_scope": "Earlier completed/priced intervals must remain distinct from final unpriced energy",
        "scientific_approval": "NOT_GRANTED",
        "extra_terminal_bid_or_action": False,
    }
    if outstanding:
        report["status"] = "BLOCKED_OUTSTANDING_ACCEPTED_COMMITMENTS"
    else:
        require(controller._bidding_log_path is not None, "Terminal energy audit requires the existing market log")
        log_path = Path(controller._bidding_log_path)
        existing = pd.read_csv(log_path) if log_path.is_file() else pd.DataFrame()
        already_logged = (
            not existing.empty
            and (existing.time.eq(HORIZON_S) & existing.record_type.eq("terminal_reconstruction")).any()
        )
        if not already_logged:
            controller.log_terminal_interval(episode)
        if controller._bidding_log_file is not None:
            controller._bidding_log_file.flush()
        log = pd.read_csv(controller._bidding_log_path)
        terminal = log.loc[(log.time == HORIZON_S) & log.record_type.eq("terminal_reconstruction")]
        require(
            len(terminal) == 2
            and set(terminal.market_id) == {"HNHT", "HNLT"}
            and terminal.settlement_status.eq("reconstructed_no_price").all(),
            "Missing explicit network-specific terminal energy reconstruction",
        )
        terminal.to_csv(directory / "terminal_energy.csv", index=False, mode="x")
        report["status"] = "ENERGY_COMPLETE_FINANCIAL_PARTIAL"
    with (directory / "terminal_market_audit.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    contract.finalized = True
    return report
