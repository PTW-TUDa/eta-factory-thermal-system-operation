# MBC forecast experiments

This directory contains simulation-only experiment entry points for the HNHT market-based control system.

## Single run

`evaluate.py` executes one MBC simulation while projecting a selected forecast provider and market configuration onto the base agent configuration. It always uses the HNHT simulation environment from `config.json`.

## Pre-registered holdout evaluation

`holdout_config.json` fixes the evaluation design before results are generated:

- context: HNHT network;
- modes: DI-0 Oracle, DI-1 Persistence, and DI-3 Ridge;
- windows: W01 (April), W02 (July), and W03 (October 2025), each 14 days;
- products: 900 s at zero lead time and 3600 s at 0, 3600, and 7200 s lead time;
- market settings: `forward_first` clearing and scenario energy prices;
- primary endpoint: forecast MAE per independent temporal window.

DI-0 is a perfect-information upper reference and is not causal. DI-1 and DI-3 are checked for information cutoffs after the decision time. System KPIs are exported as accompanying diagnostics only. This experiment does not support a value-of-forecast or system-performance claim.

The runner validates the scenario, DI-3 model, and FMU SHA-256 hashes and checks history and future-data coverage before execution. It writes an immutable runtime manifest before starting a simulation. Each matrix cell runs in a separate sequential Python process to prevent environment-variable or controller-state leakage.

Run commands from the repository root:

```powershell
# Validate inputs and inspect all commands without executing simulations.
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.holdout_cli --dry-run

# One-day W01/DI-3 pipeline smoke test.
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.holdout_cli --smoke

# Full 3 x 3 holdout matrix.
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.holdout_cli

# Rebuild tables from already complete outputs without rerunning simulations.
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.mbc.holdout_cli --aggregate-only
```

Generated files are ignored by Git and reside below `eta_hnht_only/results/<experiment_id>/`:

- `manifest.json`: pre-run configuration and provenance;
- `per_run/<window>_<mode>/`: native EFTSO outputs, command, and log;
- `run_metrics.csv`: one row per window and forecast mode;
- `product_metrics.csv`: forecast metrics per product duration and lead time;
- `summary.csv`: cross-window descriptive statistics per mode;
- `di3_vs_di1.csv`: paired per-window MAE comparison;
- `analysis.json`: machine-readable endpoint summary and claim boundary.

The runner resumes safely by skipping only runs for which both the bidding log and episode evaluation JSON exist. A configuration or provenance mismatch against an existing manifest aborts execution.
