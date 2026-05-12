# ETA Factory Thermal System Operation

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.17399210.svg)](https://doi.org/10.5281/zenodo.17399210)

The energy- and cost-efficient operation of industrial energy supply systems is challenging for conventional control strategies. Control strategies, such as Deep Reinforcement Learning or Model Predictive Control, can optimize the operation, but are often benchmarked in simulation without the transfer to the real world. The **ETA Factory Thermal System Operation** framework is suitable for the development, benchmarking and simulation-to-real (Sim2Real) transfer of optimized control strategies. We implement the Heating Network High Temperature (HNHT) of the ETA Research Factory as a real, industrial use case.

## Framework Structure

The framework consists of the following main modules:
- **common**: Contains use case independent functions and helpers.
- **eta_hnht_only**: Implements the HNHT use case, including the live and simulation environment.
- **parameter_identification**: Provides generic functionality for parameter identification of FMU models, independent of any use case.
- **simulation**: Contains the Modelica models of the various use-cases. For now, this includes only the HNHT.


## Development

If you want to perform experiments or development work, you have to install Poetry. See the [ETA Ctrl docs](https://eta-ctrl.readthedocs.io/en/latest/guide/development.html) for more information.

### Install required packages

To install the project along with its development dependencies, navigate to the project folder and execute the following command:
   ```bash
   poetry sync
   ```

Followed by
   ```bash
   poetry run pre-commit install
   ```

After this you are ready to perform the first commits to the repository.

Pre-commit ensures that the repository accepts your commit, automatically fixes some code styling problems and provides some hints for better coding.

If you want to develop the MPC-module you additionally need to install gurobi on your device and add it to poetry via
   ```bash
   poetry add gurobipy
   ```

### Recommended Extensions

We recommend the VS Code extensions *Ruff* to adhere to the code style and *Edit CSV* to specify a state variable configuration.

## Getting Started

This section briefly describes the process to run a first experiment.

### Get Historical Scenario Data

Aggregate the scenario data, currently available from 10 August 2024–1 October 2025 in a 60-second resolution from [TUDataLib](https://doi.org/10.48328/tudatalib-1969).

Place the file `ETAFactory_HNHT_ScenarioData.csv` inside the directory `eta_factory_thermal_system_operation/eta_hnht_only/data`.

### Include Your Own Control Algorithm

The first experiment can be performed once the required packages have been installed and the data has been aggregated as described above. To simulate the model with historic scenario data, run  `eta_factory_thermal_system_operation/eta_hnht_only/automatic_mode_sim.py`. In this configuration, no actions are overwritten and the HNHT runs in automatic mode.

Create a state variable file in `eta_factory_thermal_system_operation/eta_hnht_only/environment/state_variables` to define your own action space and observation space for rule-based controllers, deep reinforcement learning algorithms or model predictive control.

### Perform live experiment

Run `eta_factory_thermal_system_operation/eta_hnht_only/automatic_mode_live.py` to run a live experiment in automatic mode, without any actions set in the real system.

## Simulation

The simulation model HNHT_Producers_Only is available in the folder `eta_factory_thermal_system_operation/simulation`. To open the model in Dymola, clone the [ThermalSystemsControlLib](https://git.ptw.maschinenbau.tu-darmstadt.de/eta-fabrik/public/thermalsystemscontrollib/) and adjust the file `Dymola_setup.mos` according to your local system paths.

The model to export as a FMU is the following: `ETAFactoryThemalSupplySystems.ETAFactory_HeatingSystems_HNHT_Producers_Only`. Additional information can be found in the model documentation.

## Weights & Biases Integration

### Overview
Weights & Biases (W&B) is a powerful tool for experiment tracking, visualization, and collaboration. It allows you to monitor training metrics (e.g., episode rewards, policy loss) in real-time, visualize results, and share experiments with your team. The framework includes a callback and sweep class for EtaCtrl.

### Setup

1. **Log in to W&B**: Log in via the terminal using your API key (found in your [W&B account settings](https://wandb.ai/settings)):
   ```bash
   wandb login
   ```
2. **Verify Setup**: Ensure your W&B team (entity) and project names are ready for use.

### Usage

The W&B functions are located in `drl_utils.wandb_functions.py`.

#### Callback

- The callback **`EtaCtrlWandbCallback`** can be initialized according to the class description and passed to the `learn()` method.
- Remember to define `tags`. This is extremely useful for filtering and grouping experiments in the W&B dashboard (e.g., distinguishing between "production", "test", or specific algorithm versions).
- Ensure an internet connection for W&B logging.
- Metrics logged include:
  - **Training Performance**: Episode rewards, timesteps, episode average lengths.
  - **Algorithm-Specific**: e.g. Policy loss, value loss, entropy loss, KL divergence, clipping ratio, explained variance, learning rate.
- Each training run uploads the environment source to W&B as an artifact; you can view and download it from the run’s Artifacts tab in the W&B project UI.

#### Hyperparameter Sweeps
W&B sweeps enable automated hyperparameter optimization (e.g., tuning learning rates or gamma values). Sweeps are integrated with the `WandbSweep` and can run on a single machine or distributed across multiple machines for parallel execution.

The search space (parameters) and method (grid, random, bayes) are defined with a sweep config. `sweep_example.yaml` provides an example file.


#### Running Sweeps on a Single Machine
For local testing or small sweeps:
  - Create an instance of the `WandbSweep`.
  - Call the class method `create_and_run_sweep()`, which initializes and starts the sweep.

#### Running Distributed Sweeps (Multiple Machines)
For large-scale parallel sweeps:
1. **On the Controller Machine** (e.g., your local machine):
   - Create an instance of the `WandbSweep`.
   - Call the class method `create_sweep()`: It creates the sweep and prints the `sweep_id` on the terminal (e.g., `ab12cd3e`).
   - Copy the `sweep_id` for workers.
2. **Worker Machines** (e.g. servers):
   - Ensure the code, configs, and dependencies are synced (e.g. via Git pull and `poetry install`).
   - All worker machines must be running **the exact same code and dependencies**. If you make a change in one repo, you must update and sync **all machines** before starting agents. Mismatched codebases will cause inconsistent results or failed runs.
   - Log in to W&B on each worker: `wandb login`.
   - Call `run_sweep()` with providing the sweep id from the init process.
   - Run the script on each worker: Each acts as an independent agent, pulling and executing trials in parallel.
   - Workers will continue until the sweep completes (all trials done).

## Citing this work

See [CITATION.cff](CITATION.cff) for information on how to cite this repository.

The authors further acknowledge contributions to this repository by:
  - Giovanna Bottini Ehrmann Fusco
  - Jonas Klingelhöfer
