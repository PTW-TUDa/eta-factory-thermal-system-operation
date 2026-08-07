"""
Plot MBC bidding log (order book and clearing) for debugging.
Run the simulation with MBC_BIDDING_LOG_PATH set to a CSV path, then run this script
on that CSV to visualize clearing prices, buy/sell volumes, and per-agent cleared quantities.

Example:
    set MBC_BIDDING_LOG_PATH=results/eta_hnht_only_sim_mbc/experiment_1_bidding_log.csv
    python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.evaluate
    python -m eta_factory_thermal_system_operation.eta_hnht_only.evaluation.plot_bidding_log
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Axis labels (thermal quantities and prices match scenario / quantity_models convention)
XLABEL_TIME = "Experiment time in s"
YLABEL_CLEARING_PRICE = "Clearing price in EUR/kWh"
YLABEL_QUANTITY = "Quantity in kWh"
YLABEL_CLEARED_SHARE = "Cleared share in %"


def _filter_bidding_df(
    df: pd.DataFrame,
    product_type: int | None,
    lead_time: int | None,
) -> pd.DataFrame:
    if "product_type" in df.columns and product_type is not None:
        df = df.copy()
        df["product_type"] = pd.to_numeric(df["product_type"], errors="coerce")
        df = df[df["product_type"] == product_type]
    if "lead_time" in df.columns and lead_time is not None:
        df = df.copy()
        df["lead_time"] = pd.to_numeric(df["lead_time"], errors="coerce")
        df = df[df["lead_time"] == lead_time]
    return df


def _prepare_bidding_data(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, np.ndarray, list[str], list[str], list[str], list[str]]:
    for col in ["time", "total_buy_qty", "total_sell_qty", "clearing_price", "total_cleared_qty"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["time"] = df["time"].ffill().fillna(0)
    x = df["time"].to_numpy()
    cleared_sell_cols = [c for c in df.columns if c.startswith("cleared_sell_")]
    cleared_buy_cols = [c for c in df.columns if c.startswith("cleared_buy_")]
    buy_bid_cols = [c for c in df.columns if c.startswith("buy_bid_")]
    sell_bid_cols = [c for c in df.columns if c.startswith("sell_bid_")]
    for col in cleared_sell_cols + cleared_buy_cols + buy_bid_cols + sell_bid_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df, x, cleared_sell_cols, cleared_buy_cols, buy_bid_cols, sell_bid_cols


def _suptitle_lines(product_type: int | None, lead_time: int | None, agent: str | None = None) -> list[str]:
    parts: list[str] = []
    if agent is not None:
        parts.append(f"agent={agent}")
    if product_type is not None:
        parts.append(f"product_type={product_type}s")
    if lead_time is not None:
        parts.append(f"lead_time={lead_time}s")
    return parts


def _sanitize_agent_filename(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\s]', "_", name).strip("_") or "agent"


def _plot_clearing_price(ax: plt.Axes, x: np.ndarray, df: pd.DataFrame) -> None:
    ax.plot(x, df["clearing_price"], label="clearing price", color="black")
    ax.set_ylabel(YLABEL_CLEARING_PRICE)
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3)


def _plot_volumes(ax: plt.Axes, x: np.ndarray, df: pd.DataFrame) -> None:
    ax.plot(x, df["total_buy_qty"], label="total buy qty", color="green", alpha=0.8)
    ax.plot(x, df["total_sell_qty"], label="total sell qty", color="red", alpha=0.8)
    ax.plot(x, df["total_cleared_qty"], label="total cleared qty", color="blue", linestyle="--")
    ax.set_ylabel(YLABEL_QUANTITY)
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3)


def _plot_stacked(ax: plt.Axes, x: np.ndarray, df: pd.DataFrame, cols: list[str], prefix: str) -> None:
    if cols:
        stack = df[cols].to_numpy().T
        labels = [c.replace(prefix, "") for c in cols]
        ax.stackplot(x, stack, labels=labels, alpha=0.8)
    ax.set_ylabel(YLABEL_QUANTITY)
    if cols:
        ax.legend(loc="upper right")
    else:
        ax.text(0.5, 0.5, f"No {prefix}* columns", transform=ax.transAxes, ha="center")
    ax.grid(True, alpha=0.3)


def _plot_four_row_global(
    x: np.ndarray,
    df: pd.DataFrame,
    cleared_sell_cols: list[str],
    buy_bid_cols: list[str],
    suptitle_parts: list[str],
) -> plt.Figure:
    fig, axes = plt.subplots(4, 1, figsize=(12, 10), sharex=True)
    _plot_clearing_price(axes[0], x, df)
    _plot_volumes(axes[1], x, df)
    _plot_stacked(axes[2], x, df, cleared_sell_cols, "cleared_sell_")
    _plot_stacked(axes[3], x, df, buy_bid_cols, "buy_bid_")
    axes[3].set_xlabel(XLABEL_TIME)
    if suptitle_parts:
        fig.suptitle(" / ".join(suptitle_parts), y=1.02)
    fig.tight_layout()
    return fig


def _plot_four_row_agent(
    x: np.ndarray,
    df: pd.DataFrame,
    agent: str,
    suptitle_parts: list[str],
) -> plt.Figure:
    fig, axes = plt.subplots(4, 1, figsize=(12, 10), sharex=True)
    _plot_clearing_price(axes[0], x, df)
    _plot_volumes(axes[1], x, df)

    col_sell = f"cleared_sell_{agent}"
    col_buy = f"cleared_buy_{agent}"
    ax2 = axes[2]
    if col_sell in df.columns:
        ax2.plot(x, df[col_sell], label="cleared sell", color="C0")
    if col_buy in df.columns:
        ax2.plot(x, df[col_buy], label="cleared buy", color="C1")
    ax2.set_ylabel(YLABEL_QUANTITY)
    ax2.legend(loc="upper left")
    ax2.grid(True, alpha=0.3)

    total_cleared = df["total_cleared_qty"].to_numpy(dtype=np.float64)
    cs = df[col_sell].to_numpy(dtype=np.float64) if col_sell in df.columns else np.zeros_like(x)
    cb = df[col_buy].to_numpy(dtype=np.float64) if col_buy in df.columns else np.zeros_like(x)
    with np.errstate(divide="ignore", invalid="ignore"):
        share_pct = np.where(total_cleared > 0, 100.0 * (cs + cb) / total_cleared, np.nan)
    ax2r = ax2.twinx()
    ax2r.plot(x, share_pct, color="purple", linestyle=":", linewidth=1.5, label="cleared share")
    ax2r.set_ylabel(YLABEL_CLEARED_SHARE)
    ax2r.legend(loc="upper right")

    bb = f"buy_bid_{agent}"
    sb = f"sell_bid_{agent}"
    ax3 = axes[3]
    if bb in df.columns:
        ax3.plot(x, df[bb], label="buy bid", color="green", alpha=0.85)
    if sb in df.columns:
        ax3.plot(x, df[sb], label="sell bid", color="darkred", alpha=0.85)
    ax3.set_ylabel(YLABEL_QUANTITY)
    ax3.set_xlabel(XLABEL_TIME)
    ax3.legend(loc="upper right")
    ax3.grid(True, alpha=0.3)

    if suptitle_parts:
        fig.suptitle(" / ".join(suptitle_parts), y=1.02)
    fig.tight_layout()
    return fig


def _agent_names(cleared_sell_cols: list[str]) -> list[str]:
    return [c.replace("cleared_sell_", "", 1) for c in cleared_sell_cols]


def plot_bidding_log(
    csv_path: Path,
    output_path: Path,
    product_type: int | None = None,
    lead_time: int | None = None,
    *,
    per_agent: bool = True,
    agent: str | None = None,
) -> None:
    """Render global 4-row figure to ``output_path``; optionally one 4-row figure per agent.

    Per-agent files: ``{output_path.stem}_agent_{sanitized}.png`` in the same directory.
    """
    df = pd.read_csv(csv_path)
    if df.empty:
        raise ValueError(f"Bidding log is empty: {csv_path}")
    df = _filter_bidding_df(df, product_type, lead_time)
    if df.empty:
        raise ValueError(
            f"No rows after filter product_type={product_type!r} lead_time={lead_time!r}. "
            "Try without filters or check that 3600s is traded (every 4th trading step)."
        )
    df, x, cleared_sell_cols, _cleared_buy_cols, buy_bid_cols, _sell_bid_cols = _prepare_bidding_data(df)

    suptitle_global = _suptitle_lines(product_type, lead_time)
    fig = _plot_four_row_global(x, df, cleared_sell_cols, buy_bid_cols, suptitle_global)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)

    if not per_agent:
        return

    agents = _agent_names(cleared_sell_cols)
    if agent is not None:
        agents = [a for a in agents if a == agent]
        if not agents:
            logger.warning("No agent named %r in bidding log columns; skipping per-agent figures.", agent)

    stem = output_path.stem
    out_dir = output_path.parent
    for ag in agents:
        suptitle_agent = _suptitle_lines(product_type, lead_time, agent=ag)
        fig_a = _plot_four_row_agent(x, df, ag, suptitle_agent)
        safe = _sanitize_agent_filename(ag)
        agent_path = out_dir / f"{stem}_agent_{safe}.png"
        fig_a.savefig(agent_path, dpi=150)
        plt.close(fig_a)
        logger.info("MBC bidding plot (agent %s): %s", ag, agent_path)


def resolve_mbc_bidding_log_csv(series_results_path: Path | str, config_run: Any) -> Path | None:
    """Locate MBC bidding CSV: ``MBC_BIDDING_LOG_PATH``, then next to series results."""
    run_name = getattr(config_run, "run_name", None) or "experiment_1"
    candidates: list[Path] = []
    env_path = os.environ.get("MBC_BIDDING_LOG_PATH")
    if env_path:
        candidates.append(Path(env_path))
    sr = Path(series_results_path)
    candidates.append(sr / f"{run_name}_bidding_log.csv")
    if sr.parent != sr:
        candidates.append(sr.parent / f"{run_name}_bidding_log.csv")
    for p in candidates:
        try:
            if p.is_file() and p.stat().st_size > 0:
                return p.resolve()
        except OSError:
            continue
    return None


def _config_run_uses_mbc_controller(config_run: Any, series_results_path: Path | str) -> bool:
    """True when the experiment uses MBCController (same runs that write bidding logs)."""
    setup = getattr(config_run, "setup", None)
    if isinstance(setup, dict):
        ai = str(setup.get("agent_import", ""))
        if "mbc_controller" in ai.lower():
            return True
    run_name = getattr(config_run, "name", None) or getattr(config_run, "run_name", None) or "experiment_1"
    info_path = Path(series_results_path) / f"{run_name}_info.json"
    try:
        if info_path.is_file():
            with info_path.open(encoding="utf-8") as f:
                info = json.load(f)
            setup = info.get("setup") or {}
            ai = str(setup.get("agent_import", ""))
            return "mbc_controller" in ai.lower()
    except (OSError, json.JSONDecodeError, TypeError):
        pass
    return False


def maybe_render_mbc_bidding_plots_after_episode(
    *,
    series_results_path: Path | str,
    config_run: Any,
    file_name_prefix: str,
) -> None:
    """After episode evaluation plots, write MBC bidding figures if MBC ran and a bidding log CSV exists."""
    if not _config_run_uses_mbc_controller(config_run, series_results_path):
        return
    csv_path = resolve_mbc_bidding_log_csv(series_results_path, config_run)
    if csv_path is None:
        logger.info("MBC bidding log CSV not found; skipping bidding plots.")
        return
    out_dir = Path(series_results_path)
    base_png = out_dir / f"{file_name_prefix}_mbc_bidding_plot.png"
    try:
        plot_bidding_log(csv_path, base_png)
        logger.info("MBC bidding plot: %s", base_png)
    except (OSError, ValueError) as e:
        logger.warning("Could not render MBC bidding plot from %s: %s", csv_path, e)
    out_3600 = out_dir / f"{file_name_prefix}_mbc_bidding_plot_3600s.png"
    try:
        plot_bidding_log(csv_path, out_3600, product_type=3600, lead_time=0)
        logger.info("MBC bidding plot (3600s): %s", out_3600)
    except ValueError as e:
        logger.info("Skipping 3600s bidding subplot: %s", e)


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot MBC bidding log (clearing prices, volumes, per-agent).")
    parser.add_argument(
        "csv_path",
        nargs="?",
        type=Path,
        default=None,
        help="Path to bidding log CSV (default: results/eta_hnht_only_sim_mbc/experiment_1_bidding_log.csv)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output figure path (default: same dir as CSV, name with _bidding_plot.png)",
    )
    parser.add_argument(
        "--product-type",
        type=int,
        default=None,
        metavar="SECONDS",
        help="Plot only this product type (e.g. 3600 for 1h product; use with --lead-time to inspect CHP clearing).",
    )
    parser.add_argument(
        "--lead-time",
        type=int,
        default=None,
        metavar="SECONDS",
        help="Plot only this lead time (e.g. 0 for immediate; 3600s product is cleared every 4th trading step).",
    )
    parser.add_argument(
        "--no-per-agent",
        action="store_true",
        help="Only write the global 4-row figure, not per-agent PNGs.",
    )
    parser.add_argument(
        "--agent",
        type=str,
        default=None,
        metavar="NAME",
        help="Only write the per-agent figure for this trader name (global figure is always written).",
    )
    args = parser.parse_args()
    if args.csv_path is None:
        root = Path(__file__).resolve().parents[1]
        args.csv_path = root / "results" / "eta_hnht_only_sim_mbc" / "experiment_1_bidding_log.csv"
    if not args.csv_path.exists():
        raise SystemExit(f"Bidding log not found: {args.csv_path}. Run sim with MBC_BIDDING_LOG_PATH set.")
    out_path = args.output
    if out_path is None:
        suffix = "_bidding_plot.png"
        if args.product_type is not None:
            suffix = f"_{args.product_type}s_bidding_plot.png"
        out_path = args.csv_path.with_suffix("").with_name(args.csv_path.stem + suffix)
    plot_bidding_log(
        args.csv_path,
        out_path,
        product_type=args.product_type,
        lead_time=args.lead_time,
        per_agent=not args.no_per_agent,
        agent=args.agent,
    )
    logger.info("Saved: %s", out_path)


if __name__ == "__main__":
    main()
