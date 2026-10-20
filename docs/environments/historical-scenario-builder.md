# Historical scenario builder: Phases 2A and 2B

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

Phase 2A supported **ORIGINAL only**: correction declarations were transferred
as immutable context, not executed. Its tests confirm that the original
February12 zero-temperature samples remain zero. The separately approved
Phase 2B extension below adds only the finite six-cell derivative, not a
general-purpose repair API.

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

## Phase 2B: separate approved ambient derivative

The scientific manifest `revision-a-v1.json` is unchanged, including its byte
hash `14d32a4428baf637a38a369369fa52b56ce9a6e318b43a49c0b75f79c45fa4dd`.
The added `scenario_manifests/revision-a-ambient-correction-v1.json` declares
protocol `REVISION-A-AMBIENT-2025-02-12-v1`, version 1. It binds the complete
approved scientific-content hash and original dataset hash, and references
the existing `ambient_correction.events` whitelist. Neither the scientific
selection nor the source values in that declaration are rewritten.

The builder/CLI still defaults to ORIGINAL. Generate the derivative separately:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.data.scenario_replay --variant CORRECTED_AMBIENT
```

The Python API adds `variant="CORRECTED_AMBIENT"` and optional `original_dir`;
the CLI equivalent is `--original-dir`. With default output paths the existing
sibling ORIGINAL bundle is the reference. For a custom corrected output path,
pass `--original-dir` explicitly if ORIGINAL is not its sibling. Unknown variant
names are rejected. There is no user-supplied correction callback or CLI option
to relax the whitelist, reference values or tolerance.

The existing Phase-2A reference must pass its original three published data
hashes, source-manifest, schema/count/day-order metadata and mapping-file hashes.
Absence or a mismatch stops generation: ORIGINAL is never implicitly rebuilt.
All its files are fingerprinted before/after derivation. The original historical
CSV is also hash-checked before loading, after validation and before completion.

The ambient column is resolved from the real MBC StateConfig mapping to
FMU variable `T_ambient`, then checked against the manifest (`t_amb`). The source
data are loaded/validated first. All target and anchor values must pass before
copying the source rows and replacing the six cells. The original in-memory
rows and authoritative files are never modified.

### Fixed corrections and reference precision

All source times below are **2025-02-12 UTC**, and all changes occur in S2.
Synthetic times fall on **2025-01-17 UTC**, using the unchanged offline anchor.

| Source time | Original [degC] | Derived [degC] | Synthetic offset [s] |
| --- | --- | --- | --- |
| 14:09 | 5.5194525718688965 | 5.92 | 310140 |
| 14:10 | 2.4202051162719727 | 5.92 | 310200 |
| 14:32 | 4.586900234222412 | 6.00 | 311520 |
| 14:33 | 0.0 | 6.00 | 311580 |
| 14:34 | 0.0 | 6.00 | 311640 |
| 14:35 | 2.4446001052856445 | 6.00 | 311700 |

Observed anchors 14:08/14:11 are `5.920000076293945`; observed anchors
14:31/14:36 are `6.0`. These anchors are validated independently and left
unchanged. The interpolation uses the separately approved nominal anchor
values 5.92 and 6.00, yielding exactly the authorized derived values rather
than interpolating from display-rounded observations accidentally.

The Phase-2B instruction explicitly permits a narrow numeric reference
tolerance: absolute **1e-12 degC**, relative **0**. This accommodates only
binary64/serialization rounding (many orders below sensor precision); it
does not accept replacing the observed 5.920000076293945 anchor by 5.92
(difference about 7.63e-8 degC), or the displayed target approximations.
The source hash remains exact, so this tolerance cannot authorize any
modified source file. Private Phase-1 audit checks remain unchanged.

Missing/duplicate target timestamps, wrong targets/anchors, changed mapping,
unsupported protocol/schema, altered freeze or any non-whitelisted difference
fail closed. Re-fingerprinting an edited scientific manifest does not grant
new correction capability: this derivative is pinned to the approved full
scientific-content digest. No other weather anomaly is repaired automatically.

### Output and audit

The new sibling directory is `CORRECTED_AMBIENT/`, still git-ignored and subject
to the same refusal to overwrite an existing destination. It contains the
three CSVs, unchanged mapping files and manifest copy, plus:

- `correction_protocol.json`: exact versioned protocol bytes.
- `correction_audit.json`: exactly six changed-cell entries, ordered by source
  UTC timestamp. Each records scenario/variant/protocol/event, original source
  and synthetic timestamps, seconds offset, column, original CSV token/value,
  derived value/delta, both observed and nominal anchor values/timestamps,
  interpolation method, original input hash and generated S2 hash.
- `provenance.json`: builder 1.1.0/source hash, manifest identity/version/hash,
  protocol and audit hashes, all ORIGINAL reference hashes, per-scenario
  derived hashes, full-cell comparison guarantees and explicit unvalidated
  physical/forecast status. Only this new bundle gets new provenance.
- `SHA256SUMS`: detached receipt covering all other files, including provenance;
  it excludes itself to avoid circular hashing. No file embeds its own hash.

All 30240 rows and every column are compared against ORIGINAL after writing.
Exactly six S2 `t_amb` cells may differ, with the precise approved values.
S1/S3 payloads are byte-identical. No other ambient value, thermal input, price,
mode, calendar field, row order or sample count changes. Each scenario still
contains 10080 minutes and no fabricated terminal measurement.

**Mapping lineage:** all time-mapping files are byte-identical to ORIGINAL.
Their existing `data_variant=ORIGINAL` field labels the reference coordinate
map, not the derivative payload. `derivative_checks.time_mapping_reference_variant`
documents that lineage. The corrected payload's actual variant is unambiguously
`CORRECTED_AMBIENT` in provenance and every audit record. Phase 2C must consume
payload variant identity from bundle provenance, not reinterpret this shared
reference map as a statement that the corrected payload is unmodified.

Existing ORIGINAL provenance remains the historical Phase-2A receipt. A new
ORIGINAL build keeps identical data/mapping hashes and the same default API,
but its provenance naturally records builder 1.1.0 and the new source-code hash.

This is an **offline derived sensitivity condition**, not a replacement for
authoritative history or proof of a physical sensor failure. Both conditions
remain available; training/model choice/window and physical policies are not
adapted to correction outcomes. No FMU, MAS controller, fitting or forecast
evaluation was run. Terminal transport, 180-s hold policy, evaluator data paths,
replay causality, initialization and approved physical tests remain Phase 2C.

The new tests in `test_historical_ambient_correction.py` cover independent
full-cell comparison, exact audit values/anchors, golden ORIGINAL hashes,
reproducibility and negative tampering cases. Run them with the unchanged
Phase-2A builder suite and the previously listed offline regression subset.

Phase-2B acceptance on 2026-10-20: **235 passed, 0 failed, 0 skipped**
(30 new correction tests + 27 Phase-2A tests + 178 relevant existing tests).
Ruff/format/diff checks passed in the changed scope. The full EFTSO suite was
not executed. An independent read of the saved production bundles compared
all 30240 rows: exactly the six declared S2 cells differ, S1/S3 and every mapping
file are byte-identical. All eight existing ORIGINAL files, including its
historical provenance, retain their pre-task hashes. The original scenario
source and unchanged scientific manifest retain their approved hashes.

The new production S2 SHA256 is
`b60879d8bf7240c0282c182d9d25f7105570b59011007eae39d5edfb0a77e632`.
S1/S3 keep their published ORIGINAL hashes. The detached receipt was verified
against all ten other generated files. Audit SHA256:
`b4cb0bcab4786ace2ed4df63d0524788c24cd5374941bf8833ff05b6676b6c01`.
The final derivative references the existing Phase-2A ORIGINAL bundle, not a
newly regenerated substitute. An initial test-created derivative was preserved
separately under `CORRECTED_AMBIENT-test-fixture-20261020/`; it is not the
production derivative or reference. Subsequent tests write only temporary
explicit destinations. No existing output was deleted or overwritten.

Branch remains `feat/paper-scenario-replay-builder`, HEAD `e4d2047`.
No commit, push or parent submodule-pin update was made.

**ORIGINAL AND CORRECTED_AMBIENT VARIANTS AVAILABLE. FMU VALIDATION PENDING.**
