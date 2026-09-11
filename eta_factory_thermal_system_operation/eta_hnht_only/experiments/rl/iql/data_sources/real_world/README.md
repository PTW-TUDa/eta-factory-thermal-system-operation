# Real-world data for IQL

Convert historical EnEffCo measurements into the offline dataset used by
[IQL training](../../README.md). Downloading requires EnEffCo access and credentials.
Set the export period in `aggregate_eneffco_data.py` and review the enabled signals
and cleaning limits in `eneffco_signals.csv` before running.

Run these stages in order from the repository root with the Poetry environment installed:

```powershell
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world.aggregate_eneffco_data
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world.clean_eneffco_data
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world.prepare_eneffco_data
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world.build_real_world_dataset
```

Each stage reads the preceding stage's output:

| Stage | Purpose | Output in `data/` |
| --- | --- | --- |
| Aggregate | Download the selected measurements | `01_eneffco_raw.csv` |
| Clean | Apply signal validation and forward-fill invalid values | `02_eneffco_cleaned.csv` |
| Prepare | Derive inputs needed for observations and rewards | `03_eneffco_prepared.csv` |
| Build | Recover discrete actions and calculate transition rewards | `04_eneffco_dataset.npz` |

Review the diagnostics in `reports/` before training. Leading invalid values may
remain missing after cleaning; dataset construction requires complete prepared
inputs and excludes transitions whose actions cannot be recovered. The configured
export begins on 2025-06-07 to avoid an earlier faulty VSI temperature-sensor period.

The builder uses the observation order in `../simulation/state_variables.csv`
and sampling time and reward settings in `../../config.json`. Keep these consistent
with the intended evaluation when preparing a new dataset. Generated `data/` and
`reports/` files are ignored by Git.
