# ETA Factory Thermal System Operation

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.17399210.svg)](https://doi.org/10.5281/zenodo.17399210)

The energy- and cost-efficient operation of industrial energy systems is challenging for conventional control strategies. Advanced control strategies, such as deep reinforcement learning or model predictive control, can optimize operation, but are often benchmarked only in simulation. The **ETA Factory Thermal System Operation** framework supports the development, benchmarking, and simulation-to-real transfer of optimized control strategies. It implements the Heating Network High Temperature (HNHT) of the ETA Research Factory as a real-world industrial use case.

## Use Cases

This framework includes two use cases. The `eta_hnht_only` covers the Heating Network High Temperature (HNHT) of the ETA Research Factory. The `eta_heating_networks` extends it by the Heating Network Low Temperature (HNLT).

| Name | Number of thermal networks | Number of controllable systems | Number of non-controllable systems | Number of active storages |
| --- | ---: | ---: | ---: | ---: |
| `eta_hnht_only` | 1 | 4 | 3 | 1 |
| `eta_heating_networks` | 2 | 8 | 6 | 2 |

## Framework Structure

The Python package is located in `eta_factory_thermal_system_operation/`. The most relevant parts are:

- `eta_hnht_only/`: the HNHT use case. It contains controller implementations, environment definitions, scenario data utilities, evaluation code, and result folders.
- `eta_hnht_only/experiments/`: self-contained experiment families for automatic control, rule-based debugging, the multi-agent market-based controller (MBC), MPC, RL, and FMU parameter identification, together with their experiment-specific configs and state-variable CSVs.
- `eta_hnht_only/evaluation/`: shared episode evaluation and plotting scripts.
- `eta_hnht_only/environment/`: simulation and live environments, the FMU, FMU parameter files, and live OPC UA mappings.
- `eta_hnht_only/controller/`: controller-side code and configuration for rule-based, MPC, DRL, and market-based control experiments.
- `eta_hnht_only/experiments/mpc/model/`: the linear HNHT model used by the MPC controller.
- `eta_hnht_only/market_based_system/`: market-based control components, including traders, market models, pricing models, and message utilities.
- `utils/`: use-case independent evaluation, data, live, RL, MPC, and FMU identification utilities.
- `utils/rl_utils/`: utilities for RL experiments, including action masking, reward helpers, trajectory recording, and Weights and Biases support for callbacks and sweeps.
- `utils/fmu_parameter_identification/`: reusable FMU parameter-identification workflow and helper functions.
- `simulation_models/`: Modelica package for the ETA Factory thermal supply system and the HNHT FMU export model.
- `tests/`: pytest tests for the market-based control components and related helpers.

## Development

If you want to perform experiments or development work, install Poetry first. See the [ETA Ctrl docs](https://eta-ctrl.readthedocs.io/en/latest/guide/development.html) for more information.

### Install required packages

To install the project with CPU-only PyTorch and its development dependencies,
navigate to the project folder and execute:

```bash
poetry sync
```

For PyTorch-based training, such as IQL and the Stable-Baselines3 algorithms,
install the CUDA 12.8 PyTorch build to use a supported NVIDIA GPU:

```bash
poetry sync --extras gpu
```

This option only enables GPU execution for code implemented with PyTorch. It
does not accelerate the FMU simulation, environment stepping, data preparation,
or code using other computational backends. The installation requires a working
NVIDIA driver, but not a separately installed CUDA Toolkit. Verify that PyTorch
detects the GPU with:

```bash
poetry run python -c "import torch; print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
```

### Install Git hooks

For development, install the pre-commit hooks after either of the dependency
installation commands above:

```bash
poetry run pre-commit install
```

Pre-commit runs the configured checks before commits, fixes some code style issues automatically, and reports problems that need manual attention.

### Gurobi

The `gurobipy` Python package is included in the project dependencies and is
installed by `poetry sync`. Running the MPC experiments additionally requires a
working Gurobi installation and license.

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

Before a live experiment is initialized, the command displays a warning and
requires the case-sensitive confirmation phrase `LIVE`. Any other input, or a
non-interactive launch without console input, aborts before a live environment
can be initialized. This confirmation is an accident safeguard, not an
authentication mechanism. It must only be given when real-system access and
all operational safety conditions are available.

New live experiment entry points must use the scoped
`utils.live_utils.live_safety.live_system_confirmation` helper around both experiment
construction and execution. The live environment independently verifies this
confirmation before initializing its parent environment.

## Simulation Model

The Modelica package is available in `eta_factory_thermal_system_operation/simulation_models/ETAFactoryThemalSupplySystems`. To open the model in Dymola, clone the [ThermalSystemsControlLib](https://doi.org/10.5281/zenodo.19823023) and adjust `eta_factory_thermal_system_operation/simulation_models/Dymola_setup.mos` according to your local system paths.

The model to export as an FMU is `ETAFactoryThemalSupplySystems.ETA_HNHT_Producers_Only`. The exported FMU used by the simulation environment is stored as `eta_factory_thermal_system_operation/eta_hnht_only/environment/eta_hnht_only.fmu`. Additional information can be found in the Modelica model documentation.


## Citing This Work

See [CITATION.cff](CITATION.cff) for information on how to cite this repository.

The authors further acknowledge contributions to this repository by:

- Giovanna Bottini Ehrmann Fusco
- Jonas Klingelhoefer
