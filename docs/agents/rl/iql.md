# Implicit Q-Learning (IQL)

EFTSO implements discrete Implicit Q-Learning to learn an HNHT control policy from recorded transitions. Training is offline: the algorithm updates its policy from a fixed dataset without stepping the environment. A trained checkpoint can then be evaluated in the HNHT simulation.

## Implementation

The reusable algorithm is implemented in `eta_factory_thermal_system_operation/agents/offline_rl/iql/`; building blocks shared with future offline agents are in `agents/offline_rl/common/`:

| Module | Content |
| --- | --- |
| `common/dataset.py` | Offline transition format (`OfflineDataset`) and observation normalization. |
| `common/networks.py` | `NetworkSpec` (width, activation, and layer norm per hidden layer) and network factories. |
| `common/checkpoint.py` | Versioned checkpoint files. |
| `iql/trainer.py` | `IQLConfig` and `IQLTrainer`, which uses TorchRL's `DiscreteIQLLoss`. |
| `iql/training.py` | `train_iql()` and `save_model()`. |
| `iql/callbacks.py` | Training hooks and `IQLWandbLogger`, which only logs to a run created by the caller. |
| `iql/sweep_runner.py` | `IQLSweepRunner` for W&B random-search sweeps. |
| `iql/policy.py` | `IQLPolicy` and `IQLEtaCtrl`, which load a checkpoint for ETA Ctrl evaluation and live operation. |

`IQLConfig` has one `NetworkSpec` each for `actor`, `critic`, and `value`; both Q-networks share the critic architecture. Checkpoints saved with the former shared `hidden_dims` settings still load. The trainer applies optimizer updates without gradient clipping. Training metrics are averaged on the training device and copied to the CPU once per log interval; a non-finite loss is therefore reported at the end of the log interval in which it occurred.

The HNHT-specific entry points in `eta_factory_thermal_system_operation/eta_hnht_only/experiments/rl/iql/` are:

- `train.py`: standalone training with a hard-coded configuration, currently the best sweep result (`iql_sweep_v2`, trial `012`, step 150 000). It saves `results/iql_training/model_real_world.pt` and evaluates it on `single_14_day`.
- `sweep.py` with `sweeps/sweep.yaml`: random search. All fixed and sampled settings are in the YAML file; unknown parameters are rejected before the sweep starts.
- `automatic_baseline.py`: evaluates the automatic controller on the sweep scenario and logs it as a standalone W&B run at `trainer/step` 0 with the same metric names as the sweep.

These scripts do not deploy policies to the live system.

### Sweeps

W&B samples the scalar hyperparameters. Network architectures are drawn by the sweep runner from the fixed `architecture_space` value in `sweep.yaml`: for each trial, actor, critic, and value networks get an independent layer count, and every hidden layer gets its own width, activation, and layer-norm flag. The draw is seeded by the IQL seed and W&B run ID and is logged as `actor_architecture`, `critic_architecture`, and `value_architecture` (for example `100 relu, 150 tanh+ln`) and in `resolved_iql_config`.

Each trial evaluates a checkpoint every 50 000 updates and at the final update on `sequential_14_day`: 21 consecutive, non-overlapping 14-day episodes from 10 August 2024 to 31 May 2025, one per environment, with sampled storage profiles and FMU parameters. Evaluation means are logged against `trainer/step` in three groups: `eval_primary/` contains total reward, CHP mean runtime, temperature RMSE and absolute limit exceedance, overall energy efficiency, cost of thermal energy, and CO2 per unit of thermal energy; `eval_reward/` contains total reward and every `reward_*` term; `eval_secondary/` contains the remaining KPIs with their original category paths. Results are stored as:

```text
results/iql_sweeps/<sweep>/<trial>/
  training/step_XXXXXX.pt     every evaluated checkpoint
  model.pt                    copy of the checkpoint with the lowest eval_primary/reward_total
  training_history.json       interval-averaged training metrics
  evaluation/                 evaluation reports
```

`model.pt` is kept outside `training/`, so `analysis/evaluate_checkpoints.py` does not evaluate it twice. Its value and step are logged as `eval_primary/best_reward_total` and `eval_primary/best_step`. `reward_total` is the sum of all cost terms of the reward calculation, so lower is better.

Evaluation uses `HNHTEvaluationRunner` with an explicitly constructed `IQLEtaCtrl`
experiment. The runner saves an `EvaluationResult`; the IQL entry points log its
mean KPIs to their existing training run. See
[HNHT evaluation scenarios](../../environments/hnht-only/evaluation-scenarios.md)
for output options, scenario sampling, and standalone or sweep logging.

## Data sources

The current training and sweep entry points use historical measurements from the ETA Research Factory, obtained through EnEffCo. The prepared data represents HNHT observations, reconstructed controller actions, rewards, and next observations. The measurements and generated datasets are local artifacts; EnEffCo access and credentials are needed to retrieve the source data.

An alternative simulation pipeline lives in `data_sources/simulation/`. `record.py` records trajectories produced by the automatic controller in the HNHT simulation, and `prepare.py` converts them to the same offline dataset format. The current `train.py` selects the real-world dataset by default.

## Real-world data preparation

The pipeline in `data_sources/real_world/` turns historical EnEffCo measurements into the offline dataset used by IQL. The export period is defined in `aggregate_eneffco_data.py`; `eneffco_signals.csv` lists the enabled signals, their local names, and cleaning limits. Each stage reads the preceding stage's output:

| Stage | What it does | Output in `data/` |
| --- | --- | --- |
| Aggregate | Retrieves the selected EnEffCo measurements and writes the raw time series. | `01_eneffco_raw.csv` |
| Clean | Flags missing, out-of-range, or implausibly changing values and forward-fills invalid measurements where possible. | `02_eneffco_cleaned.csv` |
| Prepare | Derives the signals needed for observations and reward calculation. | `03_eneffco_prepared.csv` |
| Build | Reconstructs discrete actions and transition rewards, then stores the offline transition dataset. | `04_eneffco_dataset.npz` |

The final dataset follows the observation order in `../../state_variables_simulation.csv` and uses the sampling time and reward settings from `../../config.json`. The builder excludes transitions whose actions cannot be reconstructed and requires complete prepared inputs. Leading invalid values can remain missing after cleaning. The current export begins on 2025-06-07 to avoid an earlier faulty VSI temperature-sensor period.

Diagnostics are written to `reports/`. The generated `data/` and `reports/` files are ignored by Git. `analyze_dataset.py` can summarize the resulting dataset, including action coverage, rewards, and observation distributions.
