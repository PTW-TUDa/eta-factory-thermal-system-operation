# Coupled replay evaluator: Phase 2C.1

Revision A input design is accepted. Phase 2A/2B datasets remain immutable.
This phase integrates their validation, configuration and finite-horizon
ScenarioManager with ETA-Ctrl **without executing an FMU or MBC experiment**.
It is not evidence of physical initialization, stability or forecasting quality.

## Explicit preparation entrypoint

From the EFTSO root:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_evaluate --scenario S1 --variant ORIGINAL
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_evaluate --scenario S2 --variant CORRECTED_AMBIENT
```

Both flags are mandatory. Additional options: `--manifest`, `--design-id`,
`--bundle-dir`. The latter selects an already generated variant directory;
corrected bundles must retain the sibling ORIGINAL reference. No builder is
run, no data are repaired/regenerated and no other historical file is substituted.

The command reads `experiments/mbc/replay_contract.json`, validates the selected
bundle, constructs the actual EtaCtrl Config and prints a JSON preparation
summary. **There is no execution flag or call to `.play()`** in this entrypoint.
No environment, controller model, results series or FMU is instantiated. The
context creates/removes temporary agents/diagnostic-StateConfig files using
the existing evaluator helper. `execution_enabled=false` describes this CLI
scope, not a modification of the generic EtaCtrl class.

Programmatic handoff: `load_replay_dataset(...)`, then
`with prepare_replay(dataset, log_path) as prepared:`. Temporary configuration
bindings are valid only inside that context. Any later authorized execution
must explicitly persist `prepared.summary()` with its result artifacts and
resolve the execution gates below; do not treat this preparation as approval.

The normal `experiments/mbc/evaluate.py::main` and its CLI defaults are unchanged:
24 h, existing source interval, `current`, and `fixed_temperature`. Its
`forecast_environment` helper gains only opt-in `scenario_data_dir` and
`force_agents_config` keyword arguments; default behavior remains identical.
Replay uses the existing HeatingNetworks class, not a new physical environment.
Thus the existing quantity-temperature simulation class guard is retained.

## Configuration and file alignment

The replay contract declares 604800 s, 180-s control, one integration step per
control interval, one environment, one episode, zero warm-up and explicit
`quantity_temperature`. Seed 123 and all initial-temperature ranges/permissions
come unchanged from the base MBC config. Config, FMU, baseline FMU-parameter and
boiler-dispatch hashes must match the scientific freeze before preparation.
No setpoint, physical interlock, pricing, clearing, settlement or KPI changes.

The use-case agents copy changes only `scenario_data_dir`, the two existing
price CSV filenames and all six consumer demand filenames to the selected
S1/S2/S3 payload. It does not change providers, parameters or the product grid.
The copied config is used even for `current`; otherwise the old helper would
select the canonical agent file and silently retain historical demand sources.
Temporary environment variables are restored on normal exit and exceptions.

Before any evaluator configuration is constructed, `replay_data.py` verifies:

- Exact frozen design ID/schema/content digest and transferred manifest hash.
- Authoritative source SHA256; selected variant and recorded dataset identity.
- All three generated CSV hashes against approved ORIGINAL/derived identities,
  record counts, endpoint metadata, source-day membership/order and map hashes.
- Corrected protocol, audit, detached checksum receipt, unchanged ORIGINAL
  reference and full six-cell derivative comparison using existing builder checks.
- Exact 38-column source schema, 10080 finite minute rows, unique/increasing
  timestamps and expected synthetic origin/coverage.
- Every source-to-synthetic mapping field, including UTC/Berlin calendar,
  original day order, relative minute/seconds and reference-map lineage.
- Actual `state_variables.csv`/`config.json` renames: 23 FMU-fed scenario inputs,
  plus all non-FMU scenario signals. Missing inputs fail, never fall back.

Mapping files stay byte-identical to ORIGINAL, including their ORIGINAL
coordinate-reference label. Actual payload variant identity comes from bundle
provenance, not that label. Source IDs and external/scenario multipliers are
compared to existing mappings; scaling remains in the existing StateConfig.
The old electrical CSV header retains the existing runtime rename.

## Verified ETA-Ctrl extension point

The installed ETA-Ctrl 0.4 source was inspected and its configuration API tested:

- `ConfigSettings.create_scenario_manager`: `scenario_files=None` suppresses
  only automatic CsvScenarioManager creation and its extra-endpoint span rule.
- `Config.model_post_init`: still creates the real StateConfig; an object passed
  through `settings.environment['scenario_manager']` survives Config construction.
- `EtaCtrl._prepare_environments`/`core_utils.vectorize_environment` pass that
  manager to the existing environment constructor, without new physical logic.
- `timeseries.scenario_from_csv` performs the original parsing, header renames
  and 180-s ffill resampling. Replay calls it with the last actual control tick
  as its import end, not a fictitious extra historical endpoint.
- `common.logging.log_run_config` uses a repr-capable JSON encoder. The injected
  manager survives the same Config model-dump/JSON serialization path in tests.

The minute payload itself is never downsampled or edited. Runtime arrays use
existing ETA-Ctrl parsing (Python-float converters); the validation dataframe
uses round-trip float parsing to agree, avoiding a one-ULP discrepancy with
Pandas' default decimal parser. No numeric values are rewritten to disk.

## Finite horizon, without a terminal measurement

| Quantity | Exact contract |
| --- | --- |
| Canonical source samples | 10080, offsets 0..604740 s in 60-s steps |
| Last archived observation | 604740 s / 167 h 59 min |
| Actual control/input ticks | 3360, offsets 0..604620 s in 180-s steps |
| Last decision/integration input | 604620 s / 167 h 57 min |
| Last integration interval | [604620,604800) with the 604620 input held |
| Terminal timestamp | 604800 s / 168 h, after the last transition |
| Expected state-log rows | 3361 including initial and terminal states |

`BaseEnv.step` loads inputs before integration at n, increments its step count,
then loads the next scenario state even when truncated. `ReplayScenarioManager`
therefore permits exactly one *kind* of boundary lookup: `(n_step=3360,
duration=1)` returns a copy of the last applied tick's value, explicitly an
**observation-only execution-boundary hold**. Repeated per-variable terminal
reads are allowed; no new sample, extra integration or controller action is
created. It is not the unused 604740 archive sample and not future-profile
extrapolation. The hold is specified in contract/preparation provenance.

Negative/noninteger indices, lookups beyond the horizon, and windows crossing
the terminal boundary are rejected. Returned arrays cannot mutate the manager.
The runtime dataframe contains 3360 real control ticks, not an appended
terminal data row. The source/mapping files retain exactly 10080 minutes.

The real BaseEnv with one scenario-fed test signal performs 6721 reads:
initial read plus before/after each of 3360 transitions. This is not 6721
independent measurements or integrations. There are 3360 unique physical input
ticks plus the observation-only boundary access. No clock rollover at day joins.

SB3 DummyVecEnv automatically resets *after* returning done at completion.
Its terminal observation is retained separately in `info['terminal_observation']`;
the returned ordinary observation belongs to the post-terminal reset. A test
confirms 3360 actions, one completed episode, no intermediate reset and one
post-terminal reset, without a 3361st action. Future physical logging must use
the completed episode/terminal observation, not the post-reset state.

## Sampling and physical limitations

The existing 180-s ffill policy physically selects minute indices
0,3,...,10077. All 10080 minutes remain in the archive and future forecasttruth.
The last two minutes are not separately applied during the final held input
interval. This is neither minute-energy-preserving integration nor evidence
that every minute value is consumed. There is no interpolation of thermal load.
The frozen `sim_steps_per_sample=1` preserves the current single FMU step per
control decision; internal substeps would not automatically reload minute data.

Only two of the six approved ambient corrections fall on physical control
ticks: source Feb12 14:09 and 14:33 UTC, offsets 310140/311580 s. All six remain
different at archive resolution. This is an input-sampling fact, not a measured
physical or forecast outcome. Original production/heating inputs remain intact.
HeatingNetworks' existing FMU `hour` update follows synthetic UTC time-of-day;
the copied original calendar/hour fields are not a new calendar controller.

## Initialization and remaining Phase 2C.2 gates

Initial-load risks remain: S1 starts ICTM about -39.003723 kW and UFH about
-5.470227 kW; S2 starts ICTM about -40.538288 kW. Preparation checks identical
configuration between variants, not identical realized FMU states. No warm-up,
initial-state optimization or exclusion of unfavorable initial intervals occurs.

Later separately authorized physical smoke tests should record initial
temperatures, effective FMU parameters, applied loads, permission/interlocks,
finite states, duration and early termination. Observe original-day boundaries
without resets and distinguish the terminal state from SB3's automatic reset.
No initialization or 168-h stability claim follows from this phase.

The current agents remain `legacy_scenario_window`: **future-informed B0,
not a causal benchmark**. Preparation rejects silently changed provider IDs.
No hidden original-neighbor lookup is added: all demand/price file paths point
to the selected constructed payload. No Ridge artifact or model is loaded.

Future handoff is `ReplayDataset.minute_data` + `source_mapping` before agents
are constructed. Persistence/Ridge need a separate reveal/context/calendar
adapter there, not a substitution of synthetic weekday into immutable artifacts.
It must isolate pre-cutoff context, already revealed synthetic history, original
UTC target-start calendar, artifact provenance and Oracle truth. A nonlinear
provider is not implemented in the current stack. Oracle may explicitly access
synthetic future truth, but never be labeled causal.

**Product tails remain an execution gate:** the existing current/Oracle paths
can request products extending past 168 h and may use partial windows. The
ScenarioManager's terminal observation does not solve or pad forecast targets.
The common complete-product/bidding policy requires explicit review before
physical comparisons; no clearing/product-grid change was made in Phase 2C.1.
This is not an obstacle to the verified preparation/terminal interface, but it
is a blocker to interpreting a full causal forecast benchmark today.
When adding authorized execution, retain the normal evaluator's terminal
settlement reconstruction, boiler-diagnostic export and bidding-log cleanup;
the preparation-only context deliberately does not invoke those run steps.

## Validation scope

`test_coupled_replay_evaluator.py` uses all six actual datasets read-only,
actual EtaCtrl Config construction/serialization, BaseEnv and DummyVecEnv with
a clearly nonphysical environment stub. It does not instantiate the FMU or an
MBC controller. Tests cover all 23 mappings, 180-s sampling, terminal access,
day joins, unchanged defaults, aligned data paths, initialization configuration,
tampering rejection and disabled causal/physical execution.

Acceptance on 2026-10-20: **327 passed, 0 failed, 0 skipped**: 41 new replay
tests, 57 Phase-2A/2B tests, 178 existing data/interface/market/accounting tests,
and 51 additional logging/boiler/evaluator-context regressions. The last group
includes `test_hnht_hnlt_mbc_logging`, `test_coupled_boiler_dispatch` and only the
two environment-context tests from `test_coupled_forecast_comparison`; no model
fitting tests were selected. This is not a complete repository-suite run.
Physical FMU/runtime-action tests and ML training/evaluations were not run.
Ruff, format and tracked/untracked diff checks passed in the changed scope.

Actual preparation-only CLI checks succeeded for S1/ORIGINAL and
S2/CORRECTED_AMBIENT. A before/after hash snapshot confirms all 29 existing
generated files remain byte-identical. The scientific source, builder,
approved corrections and underlying physical files were not edited. Branch
remains `feat/paper-scenario-replay-builder` at `da5cf6f`; no staged changes,
commit, push or parent-index/gitlink update was made.

**REPLAY EVALUATOR INTEGRATION IMPLEMENTED. PHYSICAL VALIDATION PENDING.**
