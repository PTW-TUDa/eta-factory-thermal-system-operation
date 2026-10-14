# AGENTS.md

Guidance for AI coding agents and contributors working in this repository.

## Scope and purpose

These instructions apply to the whole repository. The project develops, simulates, benchmarks, and transfers control strategies for industrial thermal energy systems. The current main use case is the Heating Network High Temperature (HNHT) of the ETA Research Factory.

Most active development is under:

```text
eta_factory_thermal_system_operation/
```

Key areas:

- `agents/`: reusable agent implementations. `agents/offline_rl/common/` holds the offline dataset format, network specifications, and checkpoint I/O; `agents/offline_rl/iql/` holds Implicit Q-Learning.
- `utils/`: use-case independent evaluation, data, live, RL, MPC, and FMU identification utilities.
- `utils/rl_utils/`: reinforcement-learning helpers, action masks, rewards, trajectories, and W&B helpers.
- `eta_hnht_only/`: HNHT experiments, controllers, environments, data utilities, and evaluation tools.
- `eta_hnht_only/experiments/`: experiment families with entry points, ETA Ctrl configs, and experiment-specific state-variable CSVs; RL algorithms are nested under `experiments/rl/`.
- `eta_hnht_only/evaluation/`: shared episode evaluation and result-plotting scripts.
- `eta_hnht_only/environment/`: simulation/live environments, FMU assets, and OPC UA mappings.
- `eta_hnht_only/controller/`: rule-based, MPC, DRL, and market-based controllers (MBC).
- `eta_hnht_only/experiments/mpc/model/`: linear HNHT model for MPC.
- `utils/mbc_utils/`: reusable market-based control components.
- `utils/fmu_parameter_identification/`: reusable FMU parameter-identification workflow.
- `simulation_models/`: Modelica package and Dymola setup files.
- `tests/`: pytest tests, mainly for market-based control and helpers.

## Project planning

For substantial tasks, read the version-controlled `PLAN.md` if present.
Temporary task-specific planning may be written to `PLAN.local.md`.
Do not commit `PLAN.local.md`.

## Live-system safety

This repository can interact with the real ETA Factory building automation system. Do not run live experiments unless the user explicitly asks and confirms that real-system access and safety conditions are available.

Treat these as live-system-sensitive: scripts or configs with `live` in the name, OPC UA mappings in `eta_hnht_only/environment/live_config/`, and live state-variable CSVs (normally named `state_variables_live.csv` inside an experiment folder).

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

Recommended checks before handoff, when performing major or risky changes:

```bash
poetry run pre-commit run --all-files
poetry run pytest
```

For focused work, run the nearest relevant tests. If checks cannot run because optional software, private data, live access, or external services are unavailable, say exactly what was not verified.

MPC execution requires Gurobi; `gurobipy` is not installed by default. It is fine to edit MPC code without Gurobi, but do not claim MPC execution was verified unless the solver and relevant path were actually run.

## Coding style

Follow existing project style and Ruff. Use type hints where practical, prefer clear names, keep changes focused, avoid broad refactors, preserve APIs unless a change is requested, and keep experiment entry points readable and explicit.

Update documentation when behavior changes. Add comments only when they explain non-obvious intent, formulas, KPI logic, or experiment settings.

Prefer clean classes/dataclasses in `utils/` for logic shared across use cases,
with short use-case-specific scripts.
Evaluation runners accept explicitly constructed EtaCtrl experiments and save
structured local results before invoking callbacks. Keep W&B run creation and
project selection in experiment scripts or sweep coordinators. Plotting and
episode CSV export must be independent of metric collection.

## Controller guidance

Rule-based and automatic-mode scripts are baselines. Do not change baseline behavior unless requested.

## Interfaces, units, and configs

State-variable CSVs define the interface between controllers, simulation, and live environments. They are stored with their experiment family and normally use `state_variables.csv` for simulation and `state_variables_live.csv` for real-world interfaces. Preserve columns, names, units, sign conventions, and matching environment/action-map code.

JSON configuration files stored with each experiment family are experiment definitions. Keep them valid JSON and avoid unrelated formatting churn.

Respect existing physical conventions: powers are generally kW, energies kWh, electrical consumption positive, generation can be negative net power, costs positive for expenses and negative for remuneration, temperatures in degrees Celsius unless specified otherwise, and sampling time/scenario resolution handled explicitly. Make unit conversions visible in code.

## Handoff summary

When handing back changes, include what changed, why, which checks ran, which checks could not run, and any effect on reproducibility or live-system behavior. Call out explicitly if live-system files, FMU/Modelica assets, scenario data handling, or benchmark configurations were touched.
