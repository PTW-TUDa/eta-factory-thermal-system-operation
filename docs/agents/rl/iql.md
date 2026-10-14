# Implicit Q-Learning (IQL)

EFTSO implements discrete Implicit Q-Learning to learn an HNHT control policy from recorded transitions. Training is offline: the algorithm updates its policy from a fixed dataset without stepping the environment. A trained checkpoint can then be evaluated in the HNHT simulation.

## Implementation

The reusable algorithm is implemented in `eta_factory_thermal_system_operation/utils/rl_utils/iql/`. `trainer.py` builds the actor, Q-networks, and value network and uses TorchRL's `DiscreteIQLLoss` for training. `dataset.py` defines the offline transition format and observation normalization. `policy.py` loads a checkpoint and exposes a `predict()` method compatible with ETA Ctrl's agent interface.

The trainer applies optimizer updates without gradient clipping.

The IQL sweep uses 200,000 optimizer updates per trial and evaluates checkpoints every 50,000 updates with the `sequential_14_day` scenario (21 consecutive, non-overlapping 14-day episodes from 10 August 2024 to 31 May 2025, one per environment, with sampled storage profiles and FMU parameters). Each hyperparameter configuration has one W&B run. Evaluation means are logged against `trainer/step` in three groups: `eval_primary/` contains total reward, CHP mean runtime, temperature RMSE and absolute limit exceedance, overall energy efficiency, cost of thermal energy, and CO2 per unit of thermal energy; `eval_reward/` contains total reward and every `reward_*` term; `eval_secondary/` contains the remaining KPIs with their original category paths. The sweep minimizes `eval_primary/best_reward_total`, the lowest finite `eval_primary/reward_total` observed across that run's checkpoints; `eval_primary/best_step` identifies the corresponding optimizer update count. The ordinary `eval_primary/reward_total` run summary still shows the final evaluation. Evaluation files use distinct step names under each trial's results directory. The sweep samples 1–4 hidden layers plus one width, activation, and layer normalization setting, then repeats those settings across all hidden layers of the actor, both Q-networks, and value network.

The HNHT-specific experiment lives in `eta_factory_thermal_system_operation/eta_hnht_only/experiments/rl/iql/`. Its `train.py` selects the prepared dataset and training settings, then evaluates the final checkpoint with `single_14_day` before ending its W&B run. `sweep.py` selects `sequential_14_day` and configures the reusable `utils/rl_utils/iql/sweep_runner.py` coordinator. Both use the HNHT-specific `eta_hnht_only/evaluation/iql_checkpoint.py` helper and the shared `utils/rl_utils/iql/eta_ctrl_adapter.py` adapter. These entry points do not deploy the policy to the live system.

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
