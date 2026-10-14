# HNHT evaluation scenarios

An evaluation scenario defines the conditions under which a controller is tested:
which demand and price data it sees, how long it runs, and how the simulated plant
starts. Using the same conditions makes controller comparisons more meaningful.
Controller logic, rewards, and action interfaces remain part of the experiment config.

Scenarios are stored in `eta_hnht_only/evaluation/scenarios/`.

| Scenario | Conditions |
| --- | --- |
| `single_14_day` | 14 days from 26 September 2025; 180-second sampling; fixed storage temperatures and identified FMU parameters. |
| `randomized_7_day` | 32 seven-day episodes across 16 workers; measured storage profiles and selected FMU parameters varied by -10% to +10%. |
| `sequential_14_day` | 21 consecutive, non-overlapping 14-day episodes from 10 August 2024 to 31 May 2025, one per worker; storage profiles and FMU parameters sampled as in `randomized_7_day`. Used by the IQL sweep and its automatic baseline. |
| `classic_3_day_live` | 72 hours from 1 January 2026 in the replay clock; uses `ETAFactory_HNHT_ScenarioData_LiveScenario.csv`. |
| `classic_3_day_simulation` | The same period and CSV; one episode, 180-second sampling, fixed storage temperatures and identified FMU parameters. |

## Compare the classic live and simulation scenarios

The classic scenario provides a three-day test with the same recorded schedule
and prices in both modes. The January dates identify the replay data, not the
calendar date when the live experiment starts. The CSV window extends beyond
72 hours to provide data coverage; the episode itself remains exactly three days.
Both classic scenarios set `use_random_time_slice: false` to start at the beginning
of the replay window.

Simulation replays recorded thermal loads and ambient conditions. Live operation
measures the actual plant loads, weather, and storage temperatures. The simulation
therefore estimates expected performance; matching the CSV alone does not make
physical conditions identical. For a specific live comparison, use measured
starting storage temperatures in the simulation.

For IQL, set `CHECKPOINT_PATH` to the same model file in
`experiments/rl/iql/evaluate_classic_3_day.py` and `experiments/rl/iql/live.py`.
For example:

```python
CHECKPOINT_PATH = HNHT_ROOT / "results/iql_sweeps/iql_sweep_v2/012/training/step_150000.pt"
```

Choose a new `RUN_NAME` for each saved evaluation.

```powershell
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.evaluate_classic_3_day
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.live
```

Live operation requires interactive `LIVE` confirmation. The IQL adapter loads
the checkpoint during EtaCtrl model preparation. Older local checkpoints may
require migration to the current loader format.

Automatic and masked PPO retain their existing settings. Automatic's JSON says
73 hours, but its live script runs 72 hours. MBC now uses the three-day scenario,
extending its previous 24-hour run while retaining 180-second sampling and its
controller settings. Its episode totals consequently differ from the one-day setup.
MPC remains unchanged.

## Sequential episode windows

`sequential_14_day` evaluates every day of the scenario window exactly once
instead of drawing random start times. Set
`settings.environment.episode_starts` to `{"method": "sequential"}` together
with `use_random_time_slice: false`. Episode windows then start at
`scenario_time_begin` and follow each other without overlap; worker `k`
(1-based) plays windows `k - 1`, `k - 1 + n_environments`, and so on. The
evaluation scenario passes the effective `n_environments` to the environment.

The windows fit while `scenario_time_end` leaves one sampling step of data after
the last window, as ETA Ctrl requires. With 10 August 2024 to 1 June 2025 there
are exactly 21 windows; the last one ends on 31 May 2025. Use one worker per
window, or a worker count that divides the window count. The seed then only
affects storage profiles and FMU parameters, so controllers see the same
seasonal mix. Results are not directly comparable with `randomized_7_day`.

## Outputs and metrics

Simulation evaluations save each episode's KPIs and reward terms, followed by a
report covering all completed episodes. The report includes the effective settings,
actual episode starts, initial storage temperatures, and FMU parameters so the
conditions behind a result can be checked later.

The classic IQL simulation writes to `results/iql_classic_3_day/evaluation/`.
Each run has an aggregate `*_evaluation.json` report and per-episode
`*_episode_result.json` files. Episode CSVs contain the full state history;
plots show its development over time. `EvaluationOutput` controls CSV export
(default on) and plots (default off), independently of metric collection.
The classic IQL entry point enables both. Existing result files are never overwritten.

Each aggregate KPI has four statistics:

| Statistic | Meaning |
| --- | --- |
| `mean` | Average over episodes with a valid value. |
| `std` | Population standard deviation: how much those episode values vary. |
| `count` | Number of valid values used. |
| `excluded` | Number of reported values excluded because they are unavailable or invalid. |

A single valid episode has zero standard deviation. If no valid values exist,
`mean` and `std` are `null`. Compare means for average performance and inspect
standard deviations for consistency across episodes. This variation is not the
variation between independent training seeds.

Live evaluations retain the live environment's CSV, KPI, and plotting outputs.
Optional W&B reporting uploads saved simulation results after evaluation; see
[W&B reporting](../../agents/rl/wandb.md).

## Storage temperatures

Initial storage temperatures determine how much heat is already available when
an episode starts. A controller starting with warm storages may need less heat
production than one starting with cold storages, so initialization is part of
the comparison conditions.

Both the buffer and VSI have upper, middle, and lower temperature layers.
`settings.environment.storage_initialization` selects how their six initial
values are obtained:

| Method | Use |
| --- | --- |
| `fixed` | Set one temperature per layer for a repeatable starting condition. |
| `uniform` | Draw each layer independently from its configured range on every reset. |
| `sample_csv_row` | Select one complete measured profile, keeping its six layer temperatures together. |

The classic simulation uses buffer temperatures of 60/50/45 degrees C and VSI
temperatures of 65/55/53.5 degrees C, ordered upper/middle/lower. Live operation
uses measured temperatures and does not apply simulated initialization.

Configuration accepts `temperature_unit: "degC"` or `"Kelvin"`. The sampler returns
Celsius values; the FMU interface converts them to Kelvin. CSV profiles use
semicolon separators and decimal commas. Profiles with missing or nonfinite
temperatures are excluded. Storage-profile selection is independent of the
scenario's episode start time. The randomized scenarios sample from
`evaluation/scenarios/storage_initial_temperatures.csv`, which contains measured
storage profiles recorded every five minutes from 24 to 27 March 2026.

## FMU parameters

FMU parameters describe the simulated plant, such as generator nominal powers
and hydraulic parameters. Varying them tests whether a controller still performs
well when the plant differs from its identified baseline.

`settings.environment.fmu_parameters` selects a baseline JSON and a distribution:

| Distribution | Behavior |
| --- | --- |
| `fixed` | Use the identified baseline unchanged for every episode. |
| `uniform` | Independently vary each listed parameter within its percentage range on every reset. |

For example, `[-10, 10]` samples between 90% and 110% of a parameter's baseline
value. Parameters without a listed range remain fixed. The classic simulation
uses fixed parameters; `randomized_7_day` varies selected parameters to test
robustness. Sampling does not modify the baseline file or the FMU asset.

Use consistent seeds, worker counts, and sampling settings when comparing
controllers. Saved episode starts, temperatures, and parameter values show which
conditions were actually evaluated, including when episodes terminate early.

## Use a scenario in an experiment

For simulation, construct `HNHTEvaluationRunner(scenario_name)`, pass its
`config_overwrite()` to EtaCtrl, then call `evaluate(...)`. Omitting the scenario
retains experiment settings; explicit overrides take precedence. Omitted storage
or FMU initialization blocks inherit the experiment defaults.

Live entry points load the scenario overrides directly inside the existing
confirmation workflow. The simulation runner rejects live scenarios.
