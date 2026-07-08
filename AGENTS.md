# AGENTS.md

Guidance for AI coding agents and contributors working in this repository.

## Scope and purpose

These instructions apply to the whole repository. The project develops, simulates, benchmarks, and transfers control strategies for industrial thermal energy systems. The current main use case is the Heating Network High Temperature (HNHT) of the ETA Research Factory.

Most active development is under:

```text
eta_factory_thermal_system_operation/
```

Key areas:

- `common/`: shared helpers, metrics, and state-variable processing.
- `drl_utils/`: reinforcement-learning helpers, action masks, rewards, trajectories, and W&B helpers.
- `eta_hnht_only/`: HNHT experiments, controllers, environments, data utilities, evaluation, and config.
- `eta_hnht_only/environment/`: simulation/live environments, FMU assets, OPC UA mappings, and state-variable CSVs.
- `eta_hnht_only/controller/`: rule-based, MPC, DRL, and market-based controllers.
- `eta_hnht_only/linear_model/`: linear HNHT model for MPC.
- `eta_hnht_only/multi_agent_system/`: market-based control components.
- `parameter_identification/`: reusable FMU parameter-identification workflow.
- `simulation/`: Modelica package and Dymola setup files.
- `tests/`: pytest tests, mainly for market-based control and helpers.

## Live-system safety

This repository can interact with the real ETA Factory building automation system. Do not run live experiments unless the user explicitly asks and confirms that real-system access and safety conditions are available.

Treat these as live-system-sensitive: scripts or configs with `live` in the name, OPC UA mappings in `eta_hnht_only/environment/live_config/`, and `LiveStateVar_*.csv` files in `eta_hnht_only/environment/state_variables/`.

When editing live-related files, make the smallest possible change, explain why it is needed, and check variable names, action mappings, units, permissions, fallback behavior, and safety limits. Prefer simulation or tests for validation; never use the real system as a debugging target.

## Simulation, data, and artifacts

Do not change or regenerate FMUs, Modelica files (`*.mo`), or Dymola setup scripts (`*.mos`) unless the user explicitly requests it and the required toolchain/model versions are clear. Preserve simulation-to-real naming consistency for FMU variables, state-variable CSVs, and Modelica interfaces.

Historical scenario data is expected at:

```text
eta_factory_thermal_system_operation/eta_hnht_only/data/ETAFactory_HNHT_ScenarioData.csv
```

This file is external data and intentionally not committed. Do not invent, overwrite, commit, or rename it unless explicitly requested.

Do not commit generated artifacts unless explicitly requested, including `*results/`, `wandb/`, plots, reports, checkpoints, `*.log`, and local caches such as `.pytest_cache/`, `.ruff_cache/`, and `__pycache__/`.

## Reproducibility-sensitive settings

Be careful with scenario timing, sampling time, episode duration, controller configs, state-variable interfaces, KPI definitions, normalization, action spaces, RL rewards and sweeps, MPC horizons/costs/solver assumptions, and MBC market limits/products/clearing parameters.

If you change an experiment setting, state it explicitly in the summary and note whether results remain comparable to the paper configuration.

## Development workflow

Use Poetry for dependencies:

```bash
poetry sync
poetry run pre-commit install
```

Recommended checks before handoff, when practical:

```bash
poetry run pre-commit run --all-files
poetry run pytest
```

For focused work, run the nearest relevant tests. If checks cannot run because optional software, private data, live access, or external services are unavailable, say exactly what was not verified.

MPC execution requires Gurobi; `gurobipy` is not installed by default. It is fine to edit MPC code without Gurobi, but do not claim MPC execution was verified unless the solver and relevant path were actually run.

## Coding style

Follow existing project style and Ruff. Use type hints where practical, prefer clear names, keep changes focused, avoid broad refactors, preserve APIs unless a change is requested, and keep experiment entry points readable and explicit.

Update documentation when behavior changes. Add comments only when they explain non-obvious intent, formulas, KPI logic, or experiment settings.

## Controller guidance

RL code is mainly in `drl_utils/`, `eta_hnht_only/masked_ppo.py`, PPO experiment scripts, `config/*ppo*.json`, and `sweep_config/`. Be careful with rewards, action masks, minimum-runtime logic, and action spaces.

MPC code is mainly in `eta_hnht_only/mpc_mode.py`, `controller/eta_hnht_mpc_agent.py`, `linear_model/`, and `config/*mpc*.json`. Be careful with units, time discretization, binary variables, cost terms, forecasts, and solver assumptions.

MBC/MAS code is mainly in `multi_agent_system/`, `controller/mas_controller.py`, MAS agent JSON files, `mas_mode_*.py`, and `config/*mas*.json`. Market clearing, quantity models, pricing models, and trader behavior are tightly coupled; use existing tests first.

Rule-based and automatic-mode scripts are baselines. Do not change baseline behavior unless requested.

## Interfaces, units, and configs

State-variable CSVs define the interface between controllers, simulation, and live environments. `StateVar_*.csv` files are for simulation; `LiveStateVar_*.csv` files are for real-world interfaces. Preserve columns, names, units, sign conventions, and matching environment/action-map code.

JSON configuration files are experiment definitions. Keep them valid JSON and avoid unrelated formatting churn.

Respect existing physical conventions: powers are generally kW, energies kWh, electrical consumption positive, generation can be negative net power, costs positive for expenses and negative for remuneration, temperatures in degrees Celsius unless specified otherwise, and sampling time/scenario resolution handled explicitly. Make unit conversions visible in code.

## Handoff summary

When handing back changes, include what changed, why, which checks ran, which checks could not run, and any effect on reproducibility or live-system behavior. Call out explicitly if live-system files, FMU/Modelica assets, scenario data handling, or benchmark configurations were touched.
