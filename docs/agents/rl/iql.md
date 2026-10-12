# Implicit Q-Learning (IQL)

EFTSO implements discrete Implicit Q-Learning to learn an HNHT control policy from recorded transitions. Training is offline: the algorithm updates its policy from a fixed dataset without stepping the environment. A trained checkpoint can then be evaluated in the HNHT simulation.

## Implementation

The reusable algorithm is implemented in `eta_factory_thermal_system_operation/agents/offline_rl/iql/`. `trainer.py` builds the actor, Q-networks, and value network and uses TorchRL's `DiscreteIQLLoss` for training. `dataset.py` defines the offline transition format and observation normalization. `policy.py` loads a checkpoint and exposes a `predict()` method compatible with ETA Ctrl's agent interface.

The trainer applies optimizer updates without gradient clipping.

IQL sweeps train offline and periodically evaluate checkpoints in simulation, logging training and evaluation metrics to one W&B run per trial. Actor, critic, and value architectures are sampled independently from the shared parameter spaces in `sweeps/sweep.yaml`. Resolved architectures are logged and saved in checkpoints; both Q-networks share the critic architecture.

The HNHT-specific entry points in `eta_factory_thermal_system_operation/eta_hnht_only/experiments/rl/iql/` configure standalone training (`train.py`) and sweeps (`sweep.py`), using shared training and evaluation utilities. Training settings, search spaces, and evaluation scenarios are defined in the experiment configuration and entry points. These scripts do not deploy policies to the live system.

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
