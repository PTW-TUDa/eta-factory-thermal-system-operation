# Shared utilities

Use-case packages depend on these utilities; utilities must not import use-case packages.
Keep imports in package initializers minimal so using metrics does not load RL or solver dependencies.

| Package | Purpose |
| --- | --- |
| `evaluation_utils` | Numerical and thermal performance metrics |
| `data_utils` | Reusable dataframe preprocessing |
| `live_utils` | Live authorization and configurable permission monitoring |
| `rl_utils` | RL training, trajectories, replay buffers, and IQL |
| `mpc_utils` | Pyomo components, base system, and time-grid helpers |
| `fmu_parameter_identification` | Reusable FMU calibration workflow |

HNHT model assembly is in `eta_hnht_only/experiments/mpc/model`.
MBC remains in `eta_hnht_only/market_based_system` pending separation of plant observation mappings.
The shared replay-buffer loader accepts an action-conversion callable; the HNHT wrapper supplies its action map.

## Migration

Imports previously under `common`, `drl_utils`, `parameter_identification`, and
`eta_hnht_only.linear_model` have moved to the packages above. The unused
`common/state_var_processing.py` was removed; ETA Ctrl 0.4 loads state configuration itself.
External scripts need updated imports. Serialized Python objects that reference old module paths
may require migration before loading; historical artifacts are not rewritten by this change.
Model equations, controller settings, KPI definitions, and data formats are unchanged.

## Follow-up: MPC generalization

Replace HNHT-specific interface terminology such as `T_HNHT` with neutral network-temperature terminology.
Make solver selection and options configurable while retaining existing defaults, and review the
five-minute time-grid restriction. This migration deliberately preserves constraints and solver settings.
Acceptance: solver-free component/time-grid tests and solver-backed regression comparisons for
feasibility, objective values, and control outputs within documented tolerances.

## Follow-up: MBC extraction

Agent infrastructure, auction clearing, and thermal pricing/quantity models are candidates for
`utils/mbc_utils`. First replace `HEAT_FLOW_SCENARIO_KEY_TO_WMZ` and direct observation names such as
`eta_without_hnht_electric_power` with explicit configuration or a use-case observation adapter.
Preserve signal interpretation, units, missing-input behavior, and market results. Add observation
mapping and market-outcome regression tests before extraction; shared code must not import HNHT.

## Follow-up: testing

Add a pytest CI job with runtime dependencies (the current CI installs only development dependencies).
Check configured class imports as well as ordinary Python imports. Add a dependency-boundary check
preventing shared utilities from importing use cases. Extend solver-free MPC coverage for component
construction and grid aggregation, and separately mark Gurobi integration tests, explicitly skipping
them when the solver or license is unavailable. Automated tests must not access the real plant.
