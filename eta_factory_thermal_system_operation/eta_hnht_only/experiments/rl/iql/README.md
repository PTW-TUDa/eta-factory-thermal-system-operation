# IQL for HNHT

Train a discrete Implicit Q-Learning (IQL) policy offline from recorded HNHT
transitions, then evaluate it in simulation. Training and sweeps currently use
historical real-world data; see [data preparation](data_sources/real_world/README.md).
Simulation data can instead be collected and converted with
`data_sources/simulation/record.py` and `data_sources/simulation/prepare.py`.

Run the following commands from the repository root with the Poetry environment
installed. Before running, review the entry-point settings:
`train.py` sets the training hyperparameters, update budget, checkpoint path, and
W&B project/entity; `evaluate_simulation.py` selects the checkpoint to evaluate.
Simulation evaluation also requires the external HNHT scenario CSV at
`eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData.csv`.

```powershell
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.analyze_dataset
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.train
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.evaluate_simulation
```

Set `DATASET_PATH` in `analyze_dataset.py` to inspect the prepared dataset before training.
The default training checkpoint is `eta_hnht_only/results/iql_training/model_real_world.pt`.
Training logs to W&B; configure access to your chosen project before starting.

For hyperparameter search, edit `sweeps/sweep.yaml` and the dataset, W&B settings,
and trial count in `sweep.py`, then run:

```powershell
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.sweep
```

Sweeps and standalone evaluation share the 14-day scenario configured in
`simulation_evaluation.py`. Sweep scores are used for model selection; use a
separate period for an independent test. These entry points evaluate in simulation.
