# MAS Hyperparameter Map Reference

This document is the operational reference for MAS controller tuning in HNHT. It links the current architecture to a structured hyperparameter map and a benchmark-locked profile for comparable runs.

## 1) Current architecture summary

Controller orchestration runs in `eta_hnht_only/controller/mas_controller.py`:

1. Read observation and normalize into dict.
2. Update trader states (`get_state`) each control step.
3. On trading boundary (`control_step == 0`), execute trading loop across products and lead times.
4. Traders submit orders to market (`trade -> order_msg`).
5. Market clears order book (`clear -> double_auction_uniform_pricing`).
6. Trade messages are fed back to traders (`process_msg`), then balancing-energy prices are billed by system operator.
7. Traders provide actuator intents (`set_actions`).
8. Action dict is projected to MAS vector (`_to_mas_action_vector`) and passed through CHP runtime guard (`_apply_runtime_guard`).

Agent and model layout is defined in `eta_hnht_only/multi_agent_system/hnht_architecture.py`:

- Market: `HNHT`
- System operator trader: `BufferStorage_HNHT`
- Storage trader: `VSIStorageSystem`
- Converter traders: `CHP1System`, `CHP2System`, `CondensingBoilerSystem`
- Consumer traders: `StaticHeatingSystem`, `CentralMachineHeatingSystem`, `HeatExchanger1System`

Model registries are in `eta_hnht_only/multi_agent_system/components.py`:

- Quantity models: `heating_utility`, `storage`, `demand_prescribed`, `thermal_network`
- Pricing models: `heat_producer_pricing`, `storage_pricing`, `demand_pricing`, `thermal_network_pricing`
- Market model: `double_auction_uniform_pricing`

Clearing and matching behavior is implemented in `eta_hnht_only/multi_agent_system/models.py`:

- Merit order sorting: buy descending, sell ascending
- Match condition: `buy_price >= sell_price`
- Pair trade price: midpoint of matched buy/sell prices
- Uniform clearing: overwrite all matched trades with last trade price
- Acceptance guard: enforce per-order `min_acceptance_ratio`

## 2) Hyperparameter map deliverable

The complete single-source map is in:

- `eta_hnht_only/multi_agent_system/mas_hyperparameter_map.csv`

Schema (one row per parameter):

- `parameter_name`
- `layer` (`architecture`, `trader`, `pricing`, `clearing/matching`, `action_mapping`, `runtime_guard`, `diagnostics_override`, `evaluation`)
- `location`
- `current_default`
- `behavioral_effect`
- `allowed_adaptation`
- `recommendation` (`fixed`, `tunable`, `diagnostic-only`)
- `comparability_impact` (`low`, `medium`, `high`)
- `notes`

## 3) Fixed vs tunable classification

Use these rules when reading `recommendation` in the map:

- `fixed`: Keep locked for comparable benchmark runs. Changing creates a new benchmark generation.
- `tunable`: Allowed adaptation within the same benchmark generation if declared and tracked.
- `diagnostic-only`: Must be neutral/off for benchmark runs. Allowed only for debug/stress diagnostics.

Impact interpretation:

- `high`: Affects market structure, core safety logic, actuation semantics, or objective comparability.
- `medium`: Changes behavioral distribution without changing algorithmic backbone.
- `low`: Primarily logging or minor exogenous fallback behavior.

## 4) Benchmark-locked profile

Machine-readable lock file:

- `eta_hnht_only/multi_agent_system/benchmark_locked_profile_v1.json`

Locked baseline includes:

- Time grid and market envelope (`products`, `sampling_time`, market limits)
- Clearing/matching semantics (double auction + uniform pricing + overlap rule)
- Action semantics (CHP/boiler 59/74 C mapping, VSI modes, 70 C threshold)
- Runtime guard policy (`chp_min_on_time_seconds`, `chp_min_off_time_seconds`)
- Diagnostic overrides pinned to neutral:
  - `MAS_VSI_DIAGNOSTICS=0`
  - `MAS_VSI_DIAG_FORCE_SHORTTIME_BID_KWH=0`
  - `MAS_VSI_DIAG_PRICE_STRESS=0`
- Evaluation runtime expectations (`eta_hnht_only/data/eta_hnht_only_system.json`)

Important comparability note:

- `MASController` currently has fallback `min_off` conversion defaulting to 3600 s if architecture value is absent.
- Benchmark runs must treat architecture values as source of truth and ensure fallback is not active.

## 5) Adaptation protocol for future runs

### Adaptation categories

- `A`: Trader behavior tuning (allocations, efficiencies, capacities, target temperatures)
- `B`: Price formation tuning (cost terms, pricing interpolation, market-limit ratios)
- `C`: Clearing/matching policy changes (auction/matching/acceptance/uniform pricing logic)
- `D`: Controller safety/actuation changes (runtime guard, action mapping thresholds/semantics)

### Required run metadata

Each experimental run must declare:

1. `baseline_profile_id` (for example `hnht_mas_benchmark_v1`)
2. `changed_parameters` (exact keys and values)
3. `change_reason` (why)
4. `expected_directional_effect` (hypothesis)
5. `diagnostics_env_values`
6. `git_commit_sha`

### Comparability policy

- Category `A`/`B`: comparable only if baseline-locked fields remain unchanged and all changes are declared.
- Category `C`/`D`: default to new comparability class (new benchmark generation recommended).

### Soft-penalty policy

- `security_of_supply.permission_revoke_count` is treated as a high-priority penalty, not an automatic reject.
- Candidate selection prioritizes fewer revoke events, then better security/cost/efficiency trade-offs.
- Keep MAS controller and architecture close to baseline and tune behavior via trader/pricing hyperparameters.

### Run card template

Use this minimal run card for every adaptation:

| Field | Value |
| --- | --- |
| run_id | |
| baseline_profile_id | `hnht_mas_benchmark_v1` |
| adaptation_category | `A` / `B` / `C` / `D` |
| changed_parameters | |
| unchanged_locked_profile | `true` / `false` |
| change_reason | |
| expected_directional_effect | |
| diagnostics_env_values | |
| git_commit_sha | |

## 6) Validation checklist (before accepting changes)

- Market/clearing invariants: `tests/test_mas_market_loop.py`, `tests/test_mas_models.py`
- Runtime lock invariants: `tests/test_mas_runtime_guard.py`
- Action semantics invariants: `tests/test_mas_action_map.py`
- Selection policy: prefer low `permission_revoke_count`, then lower exceedance/RMSE, lower COTE, higher efficiency

If any locked baseline parameter changes, mark run as a new benchmark generation before comparing KPIs against prior baseline.

## 7) Constrained tuning ranges (hyperparameter-driven)

Use these bounded ranges for iterative tuning rounds. Start with the baseline values and change only one category per round.

| Parameter group | Baseline | Constrained range |
| --- | --- | --- |
| `system_operator_target_temperature` | `338.15` K | `[337.15, 339.15]` K |
| `system_operator_target_temperature_heating` | `329.15` K | `[328.65, 330.15]` K |
| `system_operator_target_temperature_production` | `341.15` K | `[339.65, 341.65]` K |
| `storage_market_limit_ratio` | `0.8` | `[0.65, 0.95]` |
| `converter_cost_operating_hours` | CHP `0.4`, Boiler `0.3` | CHP `[0.32, 0.48]`, Boiler `[0.24, 0.36]` |
| `converter_cost_ramp_up` | CHP1 `0.22`, CHP2 `0.26`, Boiler `0.09` | CHP1 `[0.16, 0.30]`, CHP2 `[0.18, 0.34]`, Boiler `[0.05, 0.14]` |
| `converter_minimal_load` | CHP `0.55`, Boiler `0.22` | CHP `[0.50, 0.60]`, Boiler `[0.18, 0.30]` |
| `converter_bid_discretization` | CHP `1`, Boiler `20` | CHP `[1, 4]`, Boiler `[8, 30]` |
Sequential / iterative execution rule:

1. Round 1 (security/supply): tune `system_operator_target_temperature*`.
2. Round 2 (economics): tune storage/price knobs while keeping safety metrics non-regressed.
3. Round 3+ (fine tuning): small step-size updates around best feasible profile.

Parallel worker rule:

- Run 3-6 candidates per round in parallel.
- Keep one conservative candidate in every round as fallback.
- Do not hard-stop on first revoke; score revokes as top-priority penalty in ranking.

## 8) Parallel round execution helper

Use:

`python eta_factory_thermal_system_operation/eta_hnht_only/multi_agent_system/parallel_safety_tuner.py --candidates-file eta_factory_thermal_system_operation/eta_hnht_only/multi_agent_system/safety_round_candidates.template.json --series-prefix eta_hnht_only_sim_mas_safety_r1 --max-workers 3 --output-json eta_factory_thermal_system_operation/eta_hnht_only/results/eta_hnht_only_sim_mas_safety_r1/ranking.json`

The runner applies:

- soft-penalty ranking with priority: revoke count, exceedance ratio, RMSE, COTE, energy efficiency, runtime violations
