"""
Run MAS simulation with bidding log enabled, then plot the bidding log.
Set MAS_BIDDING_LOG_PATH and run mas_mode_sim, then plot_bidding_log.
Run from repo root with the environment that has eta_ctrl installed:

    cd path/to/eta-factory-thermal-system-operation
    python -m eta_factory_thermal_system_operation.eta_hnht_only.run_mas_with_bidding_plot

Optional: --order-book-snapshot sets MAS_LOG_ORDER_BOOK=1 (reserved for future order-book diagnostics).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MAS sim and plot bidding log.")
    parser.add_argument(
        "--order-book-snapshot",
        action="store_true",
        help="Set MAS_LOG_ORDER_BOOK=1 to write one-time order-book snapshot at first 3600/0 clear.",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    results_dir = root / "eta_hnht_only" / "results" / "eta_hnht_only_sim_mas"
    results_dir.mkdir(parents=True, exist_ok=True)
    log_path = results_dir / "experiment_1_bidding_log.csv"
    os.environ["MAS_BIDDING_LOG_PATH"] = str(log_path)
    if args.order_book_snapshot:
        os.environ["MAS_LOG_ORDER_BOOK"] = "1"
        snapshot_path = results_dir / "experiment_1_order_book_snapshot.csv"
        os.environ["MAS_ORDER_BOOK_SNAPSHOT_PATH"] = str(snapshot_path)
        logger.info("Order-book snapshot will be written to %s (first 3600/0 clear only)", snapshot_path)

    # Run MAS sim (same process so controller sees env var)
    from eta_factory_thermal_system_operation.eta_hnht_only.mas_mode_sim import main as mas_main  # noqa: PLC0415

    mas_main()

    if not log_path.exists():
        logger.warning("No bidding log produced; skipping plot.")
        sys.exit(0)

    # Plot
    out_path = results_dir / "experiment_1_bidding_plot.png"
    from eta_factory_thermal_system_operation.eta_hnht_only.plot_bidding_log import plot_bidding_log  # noqa: PLC0415

    plot_bidding_log(log_path, out_path)
    logger.info("Bidding plot saved: %s", out_path)
    # 3600s product (CHP-eligible) clearing: same CSV, filter product_type=3600, lead_time=0
    out_3600 = results_dir / "experiment_1_bidding_log_3600s_bidding_plot.png"
    try:
        plot_bidding_log(log_path, out_3600, product_type=3600, lead_time=0)
        logger.info("3600s bidding plot saved: %s", out_3600)
    except ValueError as e:
        logger.warning("Could not plot 3600s (no rows): %s", e)


if __name__ == "__main__":
    main()
