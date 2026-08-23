from __future__ import annotations

import multiprocessing
from datetime import datetime

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.mpc.evaluate import (
    MPC_VARIANT_NAMES,
    run_variants,
)


def _run_variant(variant_name: str, run_timestamp: str) -> None:
    """Run one MPC variant in an isolated worker process."""
    run_variants(
        variant_names=(variant_name,),
        run_timestamp=run_timestamp,
        log_filename=f"output_{variant_name}.log",
    )


def main() -> None:
    """Start every MPC evaluation variant in a separate process."""
    # Use spawn explicitly so behavior is consistent on Windows and Linux and
    # solver state is never inherited from the parent process.
    context = multiprocessing.get_context("spawn")
    run_timestamp = datetime.now().astimezone().isoformat(timespec="minutes").replace(":", "-")
    processes = [
        context.Process(
            target=_run_variant,
            args=(variant_name, run_timestamp),
            name=f"mpc-{variant_name}",
        )
        for variant_name in MPC_VARIANT_NAMES
    ]

    for process in processes:
        process.start()
    for process in processes:
        process.join()

    failed_processes = [process for process in processes if process.exitcode != 0]
    if failed_processes:
        failures = ", ".join(f"{process.name} (exit code {process.exitcode})" for process in failed_processes)
        raise RuntimeError(f"MPC evaluation worker(s) failed: {failures}")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
