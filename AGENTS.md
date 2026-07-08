# AGENTS.md

Guidance for AI coding agents and contributors working in this repository.

## Repository purpose

This repository contains the **ETA Factory Thermal System Operation** framework used to develop, simulate, benchmark, and transfer control strategies in industrial energy systems. At the moment, the Heating Network High Temperature (HNHT) of the ETA Research Factory is implemented as a use case. The main application is real-world and simulation-based benchmarking of rule-based control, reinforcement learning, model predictive control, and market-based control for an industrial thermal energy system.

The instructions in this file apply to the **entire repository**. Most active development happens in:

```text
eta_factory_thermal_system_operation/
```

## High-level structure

- `eta_factory_thermal_system_operation/common/`: shared helpers, metrics, and state-variable processing.
- `eta_factory_thermal_system_operation/drl_utils/`: reinforcement-learning utilities such as action masks, reward helpers, trajectory recording, and Weights&Biases (W&B) helpers.
- `eta_factory_thermal_system_operation/eta_hnht_only/`: HNHT use case, experiment entry points, controller code, environments, data utilities, evaluation code, and configuration.
- `eta_factory_thermal_system_operation/eta_hnht_only/environment/`: simulation and live environments, FMU, FMU parameter files, live OPC UA mappings, and state-variable CSV files.
- `eta_factory_thermal_system_operation/eta_hnht_only/controller/`: rule-based, MPC, DRL, and market-based controller code and configuration.
- `eta_factory_thermal_system_operation/eta_hnht_only/linear_model/`: linear HNHT model used by the MPC controller.
- `eta_factory_thermal_system_operation/eta_hnht_only/multi_agent_system/`: market-based control components, traders, markets, pricing models, quantity models, and message utilities.
- `eta_factory_thermal_system_operation/parameter_identification/`: reusable FMU parameter-identification workflow.
- `eta_factory_thermal_system_operation/simulation/`: Modelica package and Dymola setup files for the thermal supply system.
- `eta_factory_thermal_system_operation/tests/`: pytest tests, mainly for market-based control components and related helpers.

## Safety rules for live operation

This repository contains code and configuration that can interact with the real ETA Factory building automation system.

Do **not** run live experiments unless the user explicitly asks for it and confirms that the necessary real-system access and safety conditions are available.

Treat the following as live-system-sensitive:

- scripts with `live` in the name, for example `automatic_mode_live.py`, `mas_mode_live.py`, and `ppo_live.py`;
- live experiment configuration files such as `*_live.json`;
- OPC UA mapping files in `eta_factory_thermal_system_operation/eta_hnht_only/environment/live_config/`;
- `LiveStateVar_*.csv` files in `eta_factory_thermal_system_operation/eta_hnht_only/environment/state_variables/`.

When editing live-system-related files:

1. Be conservative and make the smallest possible change.
2. Explain why the change is needed.
3. Check that variable names, action mappings, units, and safety-relevant limits remain consistent.
4. Do not change writable action mappings, OPC UA node mappings, fallback-related variables, or permission logic casually.
5. Prefer simulation or tests for validation. Do not use the real system as a debugging target.

## Simulation and Modelica assets

Do **not** change or regenerate simulation assets unless the user explicitly requests it and the required toolchain and model versions are clear.

This includes:

- FMU files such as `eta_factory_thermal_system_operation/eta_hnht_only/environment/eta_hnht_only.fmu`;
- Modelica files (`*.mo`) under `eta_factory_thermal_system_operation/simulation/`;
- Dymola setup scripts (`*.mos`), including `eta_factory_thermal_system_operation/simulation/Dymola_setup.mos`.

If Python-side code depends on FMU variables, state-variable CSVs, or Modelica variable names, preserve the existing simulation-to-real naming consistency unless the user explicitly asks to revise the interface.

## Data handling

Historical scenario data is expected at:

```text
eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData.csv
```

This file is external scenario data and is intentionally not committed. Usually, the user has already placed it where the README specifies. Do not invent, overwrite, commit, or rename the scenario data file unless explicitly requested.

The repository may generate results, logs, plots, trained agents, W&B runs, and other experiment artifacts. Do not commit generated artifacts unless the user explicitly asks for them. In particular, avoid committing:

- `*results/` directories;
- `wandb/`;
- generated plots and evaluation reports;
- trained RL agents and checkpoints;
- `*.log` files;
- local caches such as `.pytest_cache/`, `.ruff_cache/`, and `__pycache__/`.

## Experiment configuration and paper reproducibility

Several scripts and configuration files correspond to experiments reported in the associated paper. These settings may be changed for new experiments, but do not change them accidentally while fixing unrelated code.

Be especially careful with:

- scenario start and end times;
- sampling times;
- episode durations;
- controller-specific benchmark configurations;
- state-variable interfaces;
- KPI definitions and normalization logic;
- action mappings and admissible action spaces;
- RL reward weights and hyperparameter sweep configurations;
- MPC prediction horizon, discretization, cost parameters, and solver assumptions;
- MBC market limits, product definitions, and clearing parameters.

If you change an experiment setting, make that change explicit in the summary and state that results are no longer directly comparable to the paper configuration unless this was intended.

## Development setup

Use Poetry for dependency management. The following commands can be used, but do not overuse as the commands take time to run.

Recommended setup:

```bash
poetry sync
poetry run pre-commit install
```

Recommended checks before handing back changes:

```bash
poetry run pre-commit run --all-files
poetry run pytest
```

If a check cannot be run because optional software, private data, live-system access, or external services are unavailable, say so explicitly and describe what was not verified.

## Gurobi and MPC

MPC development requires Gurobi. The base project does not install `gurobipy` automatically. If MPC code needs to be executed, Gurobi must be installed and added to the Poetry environment, for example:

```bash
poetry add gurobipy
```

It is acceptable to edit MPC code without Gurobi, but do not claim that MPC execution was verified unless the solver was actually available and the relevant MPC path was run.

## Coding style

Follow the existing project style.

- Follow Ruff.
- Use type hints where practical, especially for new functions and public helpers.
- Prefer clear names over clever abstractions.
- Keep changes focused and minimal.
- Do not perform broad refactors unless the user explicitly asks for them or they are required to fix the issue.
- Preserve existing APIs unless changing them is part of the requested task.
- Avoid hidden behavior in scripts. Experiment entry points should remain readable and explicit.

Ruff and pre-commit are configured in `pyproject.toml` and `.pre-commit-config.yaml`. Let those tools guide formatting and linting decisions.

## Testing guidance

If applicable, use existing tests. But use them only if required, to still provide fast answers.

```bash
poetry run pytest
```

For focused work, run the nearest relevant tests first. Examples:

```bash
poetry run pytest eta_factory_thermal_system_operation/tests/test_market_agent.py
poetry run pytest eta_factory_thermal_system_operation/tests/test_mas_controller.py
poetry run pytest eta_factory_thermal_system_operation/tests/test_json_config.py
```

When changing evaluation logic, action mappings, pricing models, quantity models, or market clearing behavior, add or update tests where practical.

When changing experiment scripts, configuration, state-variable CSVs, or environment logic, verify at least that imports and configuration parsing still work. Prefer simulation checks over live-system checks.

## Controller-specific guidance

### Reinforcement learning

RL-related code is mainly in:

- `eta_factory_thermal_system_operation/drl_utils/`;
- `eta_factory_thermal_system_operation/eta_hnht_only/masked_ppo.py`;
- `eta_factory_thermal_system_operation/eta_hnht_only/ppo_baseline_experiment.py`;
- `eta_factory_thermal_system_operation/eta_hnht_only/ppo_sweep.py`;
- `eta_factory_thermal_system_operation/eta_hnht_only/config/*ppo*.json`;
- `eta_factory_thermal_system_operation/eta_hnht_only/sweep_config/`.

Be careful with reward terms, action masks, minimum-runtime logic, and action-space definitions. These directly affect controller behavior and comparability.

### Model predictive control

MPC-related code is mainly in:

- `eta_factory_thermal_system_operation/eta_hnht_only/mpc_mode.py`;
- `eta_factory_thermal_system_operation/eta_hnht_only/controller/eta_hnht_mpc_agent.py`;
- `eta_factory_thermal_system_operation/eta_hnht_only/linear_model/`;
- `eta_factory_thermal_system_operation/eta_hnht_only/config/*mpc*.json`.

Be careful with units, time discretization, solver assumptions, binary variables, cost terms, and forecast handling.

### Market-based control

MBC/MAS-related code is mainly in:

- `eta_factory_thermal_system_operation/eta_hnht_only/multi_agent_system/`;
- `eta_factory_thermal_system_operation/eta_hnht_only/controller/mas_controller.py`;
- `eta_factory_thermal_system_operation/eta_hnht_only/controller/eta_hnht_only_mas_agents*.json`;
- `eta_factory_thermal_system_operation/eta_hnht_only/mas_mode_sim.py`;
- `eta_factory_thermal_system_operation/eta_hnht_only/mas_mode_real2sim.py`;
- `eta_factory_thermal_system_operation/eta_hnht_only/mas_mode_live.py`;
- `eta_factory_thermal_system_operation/eta_hnht_only/config/*mas*.json`.

Market clearing, quantity models, pricing models, and role-specific trader behavior are tightly coupled. Use the existing tests in `tests/` as the first validation layer.

### Rule-based and automatic mode

Rule-based and automatic-mode scripts are used as baselines and for system comparison. Be careful not to change baseline behavior unless the user explicitly asks for it.

## State-variable CSV and configuration files

State-variable CSV files define the interface between controller code, simulation environments, and live environments.

- `StateVar_*.csv` files describe simulation interfaces.
- `LiveStateVar_*.csv` files describe real-world interfaces.

When editing these files:

1. Preserve column structure and expected names.
2. Keep units and sign conventions consistent.
3. Check matching code in environment classes and action maps.
4. For live files, apply the live-operation safety rules above.

JSON configuration files are part of experiment definitions. Keep them valid JSON and avoid unrelated formatting churn.

## Units and conventions

Respect the existing physical conventions:

- electrical and thermal powers are generally in kW;
- energies are evaluated in kWh using the experiment sampling time;
- electrical consumption is positive;
- electrical generation can be represented as negative net power;
- costs are positive for expenses and negative for remuneration;
- temperatures are in degrees Celsius unless code or model interfaces specify otherwise;
- sampling time and scenario resolution must be handled explicitly.

When adding calculations, make unit conversions visible in the code.

## Documentation and comments

Update documentation when behavior changes. Keep comments useful and close to the code they explain. Do not add comments that simply repeat the code.

When changing scientific formulas, KPI logic, or experiment settings, document the reason in the relevant README, docstring, or code comment if the change would otherwise be hard to interpret.

## Pull request or handoff summary

When handing back changes, include:

1. What changed.
2. Why it changed.
3. Which checks were run.
4. Which checks could not be run and why.
5. Any effect on reproducibility or live-system behavior.

If live-system files, FMU/Modelica files, scenario data handling, or benchmark configurations were touched, call that out explicitly.
