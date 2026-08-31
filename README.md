# ETA Factory Thermal System Operation

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.17399210.svg)](https://doi.org/10.5281/zenodo.17399210)

The energy- and cost-efficient operation of industrial energy systems is challenging for conventional control strategies. Advanced control strategies, such as deep reinforcement learning or model predictive control, can optimize operation, but are often benchmarked only in simulation. The **ETA Factory Thermal System Operation** framework supports the development, benchmarking, and simulation-to-real transfer of optimized control strategies. It implements the Heating Network High Temperature (HNHT) of the ETA Research Factory as a real-world industrial use case.

## Framework Structure

The Python package is located in `eta_factory_thermal_system_operation/`. The most relevant parts are:

- `eta_hnht_only/`: the HNHT use case. It contains controller implementations, environment definitions, scenario data utilities, evaluation code, and result folders.
- `eta_hnht_only/experiments/`: self-contained experiment families for automatic control, rule-based debugging, the multi-agent market-based controller (MBC), MPC, RL, and FMU parameter identification, together with their experiment-specific configs and state-variable CSVs. RL algorithms are grouped below `experiments/rl/`, starting with PPO.
- `eta_hnht_only/evaluation/`: shared episode evaluation and plotting scripts.
- `eta_hnht_only/environment/`: simulation and live environments, the FMU, FMU parameter files, and live OPC UA mappings.
- `eta_hnht_only/controller/`: controller-side code and configuration for rule-based, MPC, DRL, and market-based control experiments.
- `eta_hnht_only/linear_model/`: the linear HNHT model used by the MPC controller.
- `eta_hnht_only/market_based_system/`: market-based control components, including traders, market models, pricing models, and message utilities.
- `common/`: use-case independent helpers, metrics, and state-variable processing.
- `drl_utils/`: utilities for RL experiments, including action masking, reward helpers, trajectory recording, and Weights and Biases support for callbacks and sweeps.
- `parameter_identification/`: reusable FMU parameter-identification workflow and helper functions.
- `simulation/`: Modelica package for the ETA Factory thermal supply system and the HNHT FMU export model.
- `tests/`: pytest tests for the market-based control components and related helpers.

## Development

If you want to perform experiments or development work, install Poetry first. See the [ETA Ctrl docs](https://eta-ctrl.readthedocs.io/en/latest/guide/development.html) for more information.

### Install Required Packages

To install the project along with its development dependencies, navigate to the project folder and execute the following command:
   ```bash
   poetry sync
   ```

Followed by
   ```bash
   poetry run pre-commit install
   ```

Pre-commit runs the configured checks before commits, fixes some code style issues automatically, and reports problems that need manual attention.

### Gurobi

If you want to develop the MPC-module you additionally need to install gurobi on your device and add it to poetry via
   ```bash
   poetry add gurobipy
   ```

### Recommended Extensions

We recommend using VS Code for development. The repository already contains `.vscode/extensions.json`, which recommends the Ruff extension for code style and the Edit CSV extension for state-variable configuration files.

## Getting Started

This section briefly describes how to run a first experiment.

### Get Historical Scenario Data

Historical scenario data is used for simulation inputs such as thermal loads, electrical demand outside the HNHT, energy prices, emissions, ambient temperature, and production mode. The dataset used in this repository covers 10 August 2024 to 8 December 2025 in a 60-second resolution and is available from [TUDataLib](https://doi.org/10.48328/tudatalib-2210).

Place `ETAFactory_HNHT_ScenarioData.csv` in `eta_factory_thermal_system_operation/eta_hnht_only/data`.

### Include Your Own Control Algorithm

The first experiment can be performed once the required packages have been installed and the scenario data is available. To simulate the model with historic scenario data, run:

```shell
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.automatic.evaluate
```

In this configuration, no actions are overwritten and the HNHT runs in automatic mode.

Create or adapt a state-variable CSV to define the action and observation interface. State-variable interfaces are stored with their experiment family under `eta_hnht_only/experiments`.


### Perform Live Experiment

Live experiments require access to the ETA Factory building automation system. To run a live experiment in automatic mode without setting actions in the real system, use:

```shell
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.automatic.live
```

### Monitor a Live Experiment From Another Machine

`live_experiment_watchdog` is a separate, read-only process. It is intended to run on a different machine from the
experiment and sends one email when either of two algorithm-permission nodes becomes false after both had been true.
It does not start, stop, or otherwise interact with an experiment.

Install this project and configure the watchdog machine with a TOML file based on
`common/live_experiment_watchdog.toml.example`. The default path is
`eta_factory_thermal_system_operation/common/live_experiment_watchdog.toml`, which is ignored by Git because it
contains the OPC UA and SMTP credentials:

```powershell
poetry run python -m eta_factory_thermal_system_operation.common.live_experiment_watchdog
```

`opcua.username` and `opcua.password` are optional when the endpoint permits anonymous reads.

The watchdog reads `HNHT.CHP1System.control.bAlgorithmModeActivated` and
`HNHT.CondensingBoilerSystem.control.bAlgorithmModeActivated`. It does not alert while both nodes are initially
false, so it can be started before the experiment.

## Simulation Model

The Modelica package is available in `eta_factory_thermal_system_operation/simulation/ETAFactoryThemalSupplySystems`. To open the model in Dymola, clone the [ThermalSystemsControlLib](https://doi.org/10.5281/zenodo.19823023) and adjust `eta_factory_thermal_system_operation/simulation/Dymola_setup.mos` according to your local system paths.

The model to export as an FMU is `ETAFactoryThemalSupplySystems.ETA_HNHT_Producers_Only`. The exported FMU used by the simulation environment is stored as `eta_factory_thermal_system_operation/eta_hnht_only/environment/eta_hnht_only.fmu`. Additional information can be found in the Modelica model documentation.


## Citing This Work

See [CITATION.cff](CITATION.cff) for information on how to cite this repository.

The authors further acknowledge contributions to this repository by:

- Giovanna Bottini Ehrmann Fusco
- Jonas Klingelhoefer
