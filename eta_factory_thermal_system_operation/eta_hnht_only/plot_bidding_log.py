"""
Plot MAS bidding log (order book and clearing) for debugging.
Run the simulation with MAS_BIDDING_LOG_PATH set to a CSV path, then run this script
on that CSV to visualize clearing prices, buy/sell volumes, and per-agent cleared quantities.

Example:
    set MAS_BIDDING_LOG_PATH=results/eta_hnht_only_sim_mas/experiment_1_bidding_log.csv
    python -m eta_factory_thermal_system_operation.eta_hnht_only.mas_mode_sim
    python -m eta_factory_thermal_system_operation.eta_hnht_only.plot_bidding_log
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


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


def _prepare_bidding_data(df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, list[str], list[str], list[str]]:
    for col in ["time", "total_buy_qty", "total_sell_qty", "clearing_price", "total_cleared_qty"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["time"] = df["time"].ffill().fillna(0)
    x = df["time"].to_numpy()
    cleared_sell_cols = [c for c in df.columns if c.startswith("cleared_sell_")]
    buy_bid_cols = [c for c in df.columns if c.startswith("buy_bid_")]
    sell_bid_cols = [c for c in df.columns if c.startswith("sell_bid_")]
    for col in cleared_sell_cols + buy_bid_cols + sell_bid_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df, x, cleared_sell_cols, buy_bid_cols, sell_bid_cols


def _plot_clearing_price(ax: plt.Axes, x: np.ndarray, df: pd.DataFrame) -> None:
    ax.plot(x, df["clearing_price"], label="clearing price", color="black")
    ax.set_ylabel("Clearing price")
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3)


def _plot_volumes(ax: plt.Axes, x: np.ndarray, df: pd.DataFrame) -> None:
    ax.plot(x, df["total_buy_qty"], label="total buy qty", color="green", alpha=0.8)
    ax.plot(x, df["total_sell_qty"], label="total sell qty", color="red", alpha=0.8)
    ax.plot(x, df["total_cleared_qty"], label="total cleared qty", color="blue", linestyle="--")
    ax.set_ylabel("Quantity")
    ax.legend(loc="upper right")
    ax.grid(True, alpha=0.3)


def _plot_stacked(ax: plt.Axes, x: np.ndarray, df: pd.DataFrame, cols: list[str], prefix: str, ylabel: str) -> None:
    if cols:
        stack = df[cols].to_numpy().T
        labels = [c.replace(prefix, "") for c in cols]
        ax.stackplot(x, stack, labels=labels, alpha=0.8)
    ax.set_ylabel(ylabel)
    if cols:
        ax.legend(loc="upper right")
    else:
        ax.text(0.5, 0.5, f"No {prefix}* columns", transform=ax.transAxes, ha="center")
    ax.grid(True, alpha=0.3)


def plot_bidding_log(
    csv_path: Path,
    output_path: Path,
    product_type: int | None = None,
    lead_time: int | None = None,
) -> None:
    df = pd.read_csv(csv_path)
    if df.empty:
        raise ValueError(f"Bidding log is empty: {csv_path}")
    df = _filter_bidding_df(df, product_type, lead_time)
    if df.empty:
        raise ValueError(
            f"No rows after filter product_type={product_type!r} lead_time={lead_time!r}. "
            "Try without filters or check that 3600s is traded (every 4th trading step)."
        )
    df, x, cleared_sell_cols, buy_bid_cols, _ = _prepare_bidding_data(df)

    fig, axes = plt.subplots(4, 1, figsize=(12, 10), sharex=True)
    _plot_clearing_price(axes[0], x, df)
    _plot_volumes(axes[1], x, df)
    _plot_stacked(axes[2], x, df, cleared_sell_cols, "cleared_sell_", "Cleared (sellers)")
    _plot_stacked(axes[3], x, df, buy_bid_cols, "buy_bid_", "Buy bids by agent")
    axes[3].set_xlabel("time (s)")

    parts = []
    if product_type is not None:
        parts.append(f"product_type={product_type}s")
    if lead_time is not None:
        parts.append(f"lead_time={lead_time}s")
    if parts:
        fig.suptitle(" / ".join(parts), y=1.02)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot MAS bidding log (clearing prices, volumes, per-agent).")
    parser.add_argument(
        "csv_path",
        nargs="?",
        type=Path,
        default=None,
        help="Path to bidding log CSV (default: results/eta_hnht_only_sim_mas/experiment_1_bidding_log.csv)",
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
    args = parser.parse_args()
    if args.csv_path is None:
        root = Path(__file__).resolve().parents[1]
        args.csv_path = root / "results" / "eta_hnht_only_sim_mas" / "experiment_1_bidding_log.csv"
    if not args.csv_path.exists():
        raise SystemExit(f"Bidding log not found: {args.csv_path}. Run sim with MAS_BIDDING_LOG_PATH set.")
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
    )
    logger.info("Saved: %s", out_path)


if __name__ == "__main__":
    main()
