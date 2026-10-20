# Historical scenario builder: Phase 2A

Revision A is accepted as a scientific input design, not a validated physical
episode or causal forecast benchmark. This offline builder performs only
historical-day selection and time-axis concatenation. No FMU, MAS controller,
training, preprocessing, data repair or live connection is invoked.

## Manifest and invocation

From the EFTSO repository root:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.data.scenario_replay
```

Poetry environments can use `poetry run python -m` with the same module name.
Optional explicit paths: `--manifest`, `--source`, `--output-dir`.
The default manifest is
`eta_factory_thermal_system_operation/eta_heating_networks/data/scenario_manifests/revision-a-v1.json`.
No private absolute paths are embedded in the builder. The source CSV defaults
to its manifest-declared repository-relative path. An explicit source override
must still match the declared SHA256.

The manifest transfers the complete frozen scientific configuration from
mas-pilot commit `12940fc`, including all 21 ordered days, unchanged policies,
source hash and separate approval/validation statuses. `transfer_provenance`
records its original path/file hash and a canonical scientific-content hash.
The loader rejects duplicate JSON keys, unsupported schemas/policies, changed
scientific-content fingerprints, repeated/wrong-year dates and invalid time
contracts. This fingerprint detects accidental changes; it is not a signature
or an independent scientific approval mechanism. A deliberately edited and
re-fingerprinted declaration requires a new scientific review/version.

S1/S2 retain original V2 broad; S3 retains Q15 and dominance >=75%, with the
original all-year quantile population and low-consumption Q75. The private
research review remains the policy-eligibility evidence: the production builder
does not reproduce the private candidate-selection framework or reselect days.
Its source-data checks independently enforce 5 production days >=4 h followed
by 2 days with exactly zero production hours.

## Outputs and integrity

Default new bundle directory, relative to the repository:

```text
eta_factory_thermal_system_operation/eta_heating_networks/data/
  generated_scenarios/MAS-PAPER-REVISION-A-2026-10-19-v1/ORIGINAL/
    S1.csv
    S1_time_mapping.csv
    S2.csv
    S2_time_mapping.csv
    S3.csv
    S3_time_mapping.csv
    source_manifest.json
    provenance.json
```

The entire `generated_scenarios/` directory is git-ignored. Existing destination
directories are refused, even if empty; use a new explicit output directory for
repetition. No historical input, existing experiment or model artifact is
overwritten. Validation completes before output creation. `provenance.json` is
written last and is the bundle completion marker. An I/O failure can leave an
incomplete new directory; do not consume it or rerun into it. The builder does
not delete incomplete or historical results automatically.

Approved original input SHA256:
`9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048`.
The source is hashed before reading, after validation and before completion.
Each selected UTC day must contain exactly its ordered 1440 one-minute samples.
Missing/duplicate/irregular samples, missing mapped columns, duplicate headers,
nonfinite numeric fields and nonbinary operating modes abort the build.
Unselected days are not resampled, repaired or required to have regular cadence.

All 38 original columns, their order and every non-time CSV field token are
preserved, including negative zero, thermal loads/injections, volume flows,
electricity/gas price and CO2 signals, original `hour` and operating modes.
No round-trip through float formatting is used. Numeric validation does not
rewrite values; the downstream CSV consumer infers numeric dtypes as before.
Only `Time (UTC)` becomes a continuous synthetic timeline. The output CSV uses
the original semicolon/decimal-comma dialect and deterministic LF line endings;
the whole-file byte hash therefore differs intentionally from the source.

`scenario_input_mapping()` derives actual source columns from the coupled
`experiments/mbc/state_variables.csv` and existing `config.json` `rename_cols`.
All scenario signals are preserved, including the 23 FMU-fed inputs. The old
`eta_without_hnht_electric_power` header is copied unchanged; the existing
runtime rename to `eta_without_hnht_hnlt_electric_power` is not moved or bypassed.
Thermal direction contracts remain those in
`heating_network_utils/mbc_interface.py::SCENARIO_SIGNALS`, not newly inferred
BUY/SELL roles. Tests independently compare all non-time fields to original
source rows and verify the 23 FMU names by reading `modelDescription.xml` only.

`provenance.json` records builder version/source hash, manifest identity/schema/
hash, upstream provenance, original input hash, original column schema, actual
scenario-to-FMU mapping, ordered source dates, counts, intervals and output/
mapping hashes. It has no execution timestamp or machine-specific output path,
so repeated generation is byte-identical on the tested environment. The exact
manifest bytes are also saved. Record library/timezone database versions for
cross-environment archival comparisons, especially historical Berlin offsets.

## Three clocks, no terminal fabrication

Each CSV contains exactly 10080 rows, from synthetic
`2025-01-14 00:00:00` through `2025-01-20 23:59:00`. The nominal half-open
episode is `[2025-01-14,2025-01-21)` UTC, 604800 s / 168 h. This synthetic origin
is an offline technical anchor, not evidence of FMU compatibility.

The sidecar records sample index, relative simulation seconds, synthetic UTC,
original source UTC, original Europe/Berlin timestamp/date, source-day position,
scenario/design/variant identity and evaluation flag. Day selection can jump
backwards in original time; synthetic time never resets. Last sample offset is
604740 s, nominal endpoint 604800 s. No invented sample at the endpoint, no
padding and no cyclic extension are added. Original modes/calendar fields are
not recomputed from the synthetic weekday.

The following installed ETA-Ctrl 0.4 interfaces were inspected read-only:

- `config/config_settings.py::create_scenario_manager`: default CSV setup
  requests episode duration plus sampling time, i.e. 168 h +180 s here.
- `timeseries/scenarios.py::import_scenario_config`: resamples before slicing
  and requires coverage through the requested end.
- `timeseries/dataframes.py::df_resample`: existing 180-s `ffill` selects/holds
  a subset of minute samples, not an energy-preserving average.
- `envs/base_env.py::step`: loads the next scenario state even at termination.
- `envs/sim_env.py::_update_state`: multiple internal substeps do not themselves
  reload a fresh minute input between substeps.

Consequently these files are **offline payloads, not drop-in validated 168-h
experiments**. The normal 180-s runtime physically applies approximately one
in three minute values; retaining all minutes here does not establish that
the FMU consumes all of them or conserves their integrated minute energy.

Phase 2C must deliberately implement/test the terminal observation and native
CSV-loader span boundary, preferably through the previously identified use-case
ScenarioManager extension point. It must preserve exactly 10080 canonical
measurements and distinguish any transport-only terminal state from truth and
physical integration. No such adapter or artificial terminal state is included
here. Continuous 168-h execution/no intermediate resets, identical initial
conditions, premature termination, valid actions and nonfinite states remain
unverified. Boiler `quantity_temperature`, control scheduling and all experiment
configs remain untouched.

## Remaining phases and validation

Phase 2B alone may derive `CORRECTED_AMBIENT` using the approved six-cell
whitelist and exact original-value/anchor checks. This implementation supports
**ORIGINAL only**: correction declarations are transferred as immutable context,
not executed; there is no correction callback, interpolation or variant switch.
Tests confirm the original February12 zero-temperature samples remain zero.

Phase 2C additionally needs evaluator data-path/provider alignment, source
calendar versus replay history handling, full forecast-product tail policy,
physical initialization and separately authorized FMU smoke tests. No physical
or ML-performance claim follows from the offline builder tests.

```powershell
.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider eta_factory_thermal_system_operation/tests/test_historical_scenario_builder.py
.venv/Scripts/ruff.exe check --no-cache eta_factory_thermal_system_operation/eta_heating_networks/data/scenario_replay.py eta_factory_thermal_system_operation/tests/test_historical_scenario_builder.py
.venv/Scripts/ruff.exe format --check --no-cache eta_factory_thermal_system_operation/eta_heating_networks/data/scenario_replay.py eta_factory_thermal_system_operation/tests/test_historical_scenario_builder.py
git diff --check
```

Actual-source tests skip explicitly if the external historical CSV is absent;
manifest/schema tests do not require it. Negative test fixtures intentionally
declare separate source hashes; production builds always enforce the hash in
the supplied versioned manifest. No hash-verification bypass exists.

### Local acceptance on 2026-10-20

The default ORIGINAL bundle above was generated successfully. All 30240 saved
rows were additionally compared to their original rows by an independent CSV
reader outside the builder. All non-time field tokens match. Repeated test
generation produced byte-identical payloads, mappings and provenance.

Combined offline acceptance: **205 passed, 0 failed, 0 skipped**, comprising
27 new builder tests and 178 existing tests from `test_heating_networks_scenario_data`,
`test_hnht_hnlt_mbc_interface`, `test_eta_ctrl_v04_config`, `test_market_models`,
`test_quantity_models`, `test_consumer`, `test_physical_energy_settlement` and
`test_mbc_package_architecture`. Ruff, formatter and diff checks passed for the
changed scope, including untracked files. The full repository suite was not
run; this is an offline data/interface/MBC regression acceptance, not a physical
simulation or forecasting acceptance. No training or controller experiment ran.

The private read-only Phase-1 preflight also passed: original input and frozen
design hashes, HEAD/gitlink `6ffe5f3` and 134 historical research artifacts remain
unchanged. Only this new EFTSO feature branch has uncommitted changes; its
HEAD still equals the original pin. No commits, merges, pushes or parent-index
updates were performed.

**SCENARIO BUILDER IMPLEMENTED - FMU VALIDATION PENDING.**
