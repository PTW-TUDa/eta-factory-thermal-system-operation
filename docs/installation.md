# Installation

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

### Get historical scenario data

Simulation experiments require `ETAFactory_HNHT_ScenarioData.csv`. Download the historical HNHT scenario dataset from [TUDataLib](https://doi.org/10.48328/tudatalib-2210) and place the CSV at `eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData.csv`. The file is external data and is not included in the repository.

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
