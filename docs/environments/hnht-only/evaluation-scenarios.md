# HNHT evaluation scenarios

Evaluation scenarios define repeatable simulation conditions shared by automatic
control, IQL, and other agents. Experiment configs still define the controller,
state interface, rewards, and solver settings.

| Scenario | Conditions |
| --- | --- |
| `single_14_day` | One 14-day episode starting 26 September 2025; 180-second steps, fixed storage temperatures, identified FMU baseline. |
| `randomized_7_day` | 32 episodes of 7 days, selected between 10 August 2024 and 30 May 2025; 16 environments, measured storage profiles, independent uniform FMU changes from -10% to +10%. Used by the IQL sweep. |

The automatic controller evaluation uses `single_14_day`.

## Run an evaluation

Construct the experiment with the runner's overrides, then pass that experiment
to the runner. The public interfaces have explicit arguments; no controller
constructor arguments are passed through a generic keyword dictionary.

```python
from eta_ctrl import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput


def main():
    evaluation = HNHTEvaluationRunner(
        scenario_name="single_14_day",
        output=EvaluationOutput(plots=False, episode_csv=True),
    )
    experiment = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_relpath="experiments/automatic",
        config_overwrite=evaluation.config_overwrite(),
    )
    result = evaluation.evaluate(
        experiment, series_name="automatic_evaluation", run_name="experiment_1"
    )
    print(result.summary["reward_total"].mean)


if __name__ == "__main__":
    main()
```

For IQL, construct `IQLEtaCtrl` with the same arguments and an explicit
`checkpoint_path`. The shared adapter loads the offline checkpoint through
EtaCtrl's model hook. Masked PPO retains its existing `MaskableEtaCtrl` class.
MPC and MBC retain their own controller setup. Parallel execution requires
support from that controller; changing the runner does not add such support.
Windows entry scripts need the `__main__` guard for subprocess environments.

`HNHTEvaluationRunner()` without a scenario retains the supplied experiment
settings. Existing PPO and QRDQN sweeps use this to preserve their evaluation
conditions while sharing result collection and reporting with IQL.

`evaluation.config_overwrite(overrides)` accepts ordinary ETA Ctrl overrides
for deliberate changes such as a results directory or shorter diagnostic run.
They take precedence over the scenario. The runner always enables episode
result recording and applies its own output options. Effective experiment
settings are included in the saved report. Use a new run name when results
already exist; the runner refuses to overwrite a completed evaluation.

## Outputs and metrics

`EvaluationOutput` has two independent options:

| Option | Default | Behavior |
| --- | --- | --- |
| `plots` | `False` | Produce PNG/PDF plots at EtaCtrl's existing plot interval. |
| `episode_csv` | `True` | Save every completed episode's full state log as CSV. |

Evaluation metrics are always collected, regardless of either option. The
simulation saves them at the terminal step, before automatic reset. Plotting
reuses the completed episode's KPI calculation. Online completion percentage
uses the actual step counter; historical CSV analysis retains its existing
row-count convention.

For a run named `experiment_1`, outputs are:

```text
experiment_1_000-01_episode_result.json
experiment_1_001-01_episode_result.json
experiment_1_evaluation.json
experiment_1_000-01_episode.csv          # when episode_csv=True
experiment_1_000-01_episode.png          # when plots=True and rendering is due
experiment_1_000-01_episode_evaluation.pdf
```

Per-episode filenames retain EtaCtrl's worker-local episode number and worker
ID. Each episode JSON contains KPIs (with their units), all reward terms, the
actual start time, initial temperatures in `degC`, selected CSV row/time, and
actual FMU parameters. Earlier episode files are never replaced. There is no
extra file containing only the latest episode and no separate context JSON.

The final report contains every episode, effective settings, and a
`MetricSummary` for each metric: `mean`, population `std`, `count`, and
`excluded`. A single valid episode has standard deviation zero. An unavailable
metric has `mean` and `std` set to null when no valid values exist. Global
episode indices start at one in this report and in charts, ordered by
completion step and worker ID. No additional `eta_episode` column is exposed.

`n_episodes_play` is the total completion target across workers. EtaCtrl
finishes a whole vector step, so up to `n_environments - 1` extra completions
can occur; all are retained. With equal-length episodes, 32 episodes on
16 workers take two completion batches in the randomized scenario.

HNHT declares metric-specific `-1` sentinels alongside `EpisodeEvaluator`:
CHP mean runtimes, thermal/overall energy efficiency, and CO2 per unit of
thermal energy. Aggregation excludes those values, while preserving negative
rewards and costs. Raw sentinel values remain in episode results. Nonfinite
values are excluded from numeric aggregation.

Existing historical files are not rewritten. The separate
`evaluate_episode_over_time.py` replay workflow retains its interval selection,
local CSV mapping, and traditional CSV/JSON/plot outputs.

## Optional W&B callback

Evaluation has no W&B project default. Pass a project to the callback to create
and finish a run when the saved evaluation result is uploaded. For example,
inside `main()`:

```python
from eta_factory_thermal_system_operation.utils.evaluation_utils.wandb_reporting import WandbEvaluationCallback

result = evaluation.evaluate(
    experiment,
    series_name="automatic_evaluation",
    run_name="experiment_1",
    callbacks=[
        WandbEvaluationCallback(
            project="my_comparison_project",
            entity="ETA-Research-Factory",
            series_name="automatic_evaluation",
            run_name="experiment_1",
            tags=["automatic"],
        )
    ],
)
```

Omit `callbacks` for local evaluation. Sweeps pass their existing training run
to `WandbEvaluationCallback(run)`; the callback does not finish that shared run.
All uploads
happen after evaluation and local report saving. Callback failures propagate,
but the complete local report remains available. To retry or upload later:

```python
from pathlib import Path
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import EvaluationResult

result = EvaluationResult.load(Path("path/to/experiment_1_evaluation.json"))
WandbEvaluationCallback(
    project="my_comparison_project",
    series_name="automatic_evaluation",
    run_name="experiment_1_retry",
).on_evaluation_end(result)
```

The callback writes episode rewards and KPIs under `eval/episode_metric/...`,
using `eval/episode` as the chart x-axis. The `eval/episodes` table includes
initialization details and all numeric metrics. Run summaries contain
`eval/mean/...`, `eval/std/...`, `eval/n/...`, and `eval/n_excluded/...`.
Existing `eval/<metric>` sweep objectives are retained as aliases of the mean,
including `eval/reward_total`.

Compare run means across agents and open a run to inspect its episode charts.
The standard deviation describes variation between episodes within that run;
it is not the standard deviation between training seeds. A custom comparison
chart can draw error bars using the mean and standard deviation fields.

## Scenario JSON and sampling

Scenario files remain under `eta_hnht_only/evaluation/scenarios/`. Their
`settings` use ETA Ctrl's existing names: `scenario_time_begin`,
`scenario_time_end`, `episode_duration`, `sampling_time`, `n_episodes_play`,
`n_environments`, `seed`, and `use_random_time_slice`. Durations are in seconds.
`use_random_time_slice: false` starts at the beginning; `true` selects random
windows. Each scenario also declares `settings.scenario_files`, so selecting it
from the desktop launcher fixes the time-series data as well as the evaluation
and initialization settings. The launcher offers this override only for HNHT
simulation evaluations; "Experiment defaults" retains the entry point's existing
configuration. Real-world evaluation is not implemented.

Initialization uses the same two blocks in scenarios and experiment configs:
`settings.environment.storage_initialization` and
`settings.environment.fmu_parameters`. An omitted scenario block inherits the
experiment defaults. Paths are relative to `HNHT_ROOT`, or absolute.

### Storage temperatures

| Method | Required fields | Behavior |
| --- | --- | --- |
| `fixed` | `values` | One scalar per storage layer; consumes no random draws. |
| `uniform` | `ranges` | Independent uniform draws from each `[minimum, maximum]` pair. Equal bounds remain supported. |
| `sample_csv_row` | `path`, `columns_to_storage` | Uniform draw of one complete valid row, with replacement; measured temperatures stay together. |

All methods accept `temperature_unit` as `degC` or `Kelvin`. The sampler returns
`degC`; the FMU mapping explicitly converts to `Kelvin` by adding 273.15.
The six HNHT names are `buffer_upper`, `buffer_mid`, `buffer_lower`, `vsi_upper`,
`vsi_mid`, and `vsi_lower`. For example:

```json
"storage_initialization": {
  "method": "fixed",
  "temperature_unit": "degC",
  "values": {
    "buffer_upper": 60, "buffer_mid": 50, "buffer_lower": 45,
    "vsi_upper": 65, "vsi_mid": 55, "vsi_lower": 53.5
  }
}
```

CSV input uses semicolons and decimal commas. `columns_to_storage` maps source
column names to storage names. Rows with missing or nonfinite temperatures
are excluded. The optional `time` column is saved with the selected row.
CSV-row selection is independent of the scenario-data episode start.
`randomized_7_day` continues to use `randomized_14_day.csv`, which retains the
timestamp and six temperatures from the measured recording, taking every fifth
row without averaging (865 profiles).
Change the path and column mapping to use another recording.

### FMU parameters

| Distribution | Fields | Behavior |
| --- | --- | --- |
| `fixed` | `baseline_path` | Use the baseline unchanged. |
| `uniform` | `baseline_path`, `percent_change_range` | Independently vary each listed parameter by its percentage range on every reset. |

A range `[-10, 10]` means 90% to 110% of the baseline value. Unlisted parameters
stay fixed. The baseline JSON contains an `fmu_parameters` object. Evaluation
never modifies that baseline or the FMU asset.

ETA Ctrl seeds both the environment RNG and its separate scenario-date RNG
from the configured seed. Storage and FMU sampling use the existing environment
RNG, without an additional seed. Use the same seed, worker count, and sampling
configuration for comparisons. Early termination can change which workers
complete episodes before the overall target, so saved actual episode starts
and parameters are the record of what was evaluated.

Fixed scalars do not consume the draws previously used for equal-bound ranges.
Uniform ranges retain their existing draw order. Physical fixed values are
unchanged, but later draws from the environment RNG can differ after migration.
No SHA fingerprints are generated.

## Code responsibilities

- `scenarios.py`: named `EvaluationScenario` loading and validation.
- `sampling.py`: storage/FMU configuration dataclasses and their samplers, both with `sample(rng)`.
- `results.py`: episode/result dataclasses, aggregation, and JSON persistence.
- `runner.py`: overrides, evaluation, collection, and the `EvaluationCallback` interface.
- `wandb_reporting.py`: the optional W&B callback.
- HNHT `scenario_evaluation.py`: the small `HNHTEvaluationRunner` specialization.

The HNHT environment owns physical FMU mappings, and the existing HNHT
`EpisodeEvaluator` owns KPI definitions. Shared utilities do not import HNHT.
