# Coupled replay physical smoke: Phase 2C.2

**Current follow-up, 2026-10-20: CAUSAL STARTUP CONTEXT VALIDATED; S1/S2 PHYSICAL SMOKE PASS (30 minutes only).**

Subsequent bounded extension: [S3 smoke and S1 boundary preparation](coupled-replay-boundary-validation.md).
S3 also passed 1800 s; the S1 88200-s physical boundary run still requires separate approval.

The original preflight account below is an archived record of commit `fd98af9`,
when both scenarios were BLOCKED without FMU execution. See
[Causal startup follow-up](#causal-startup-follow-up) for the current implementation,
actual physical runs, preserved failed attempt and limits of the claim.

Base: `feat/paper-scenario-replay-builder` at `82b9a48`.
See [replay integration](coupled-replay-evaluator.md) and
[historical inputs](historical-scenario-builder.md) for the unchanged contracts.

## Verified interface and bounded configuration

Installed runtime: Windows AMD64, Python 3.11.9, ETA-Ctrl 0.4.0, FMPy 0.3.26.
The existing FMI 2.0 archive contains `binaries/win64/eta_heating_networks.dll`.
Its SHA256 is `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84`.
Archive inspection does not establish that its DLL initializes successfully.

The actual local execution path is `EtaCtrl.play` -> environment/model
preparation -> `HeatingNetworks` / `SimEnv.reset` -> `_init_simulator` ->
`FMUSimulator` -> stepping with the existing MBC controller. The frozen config
imports the simulation class, not a live environment. Neither this path nor
any plant, credential, network, cloud or training interface was executed here.

`experiments/mbc/replay_smoke.py` is a fail-closed preflight entrypoint. It
reuses dataset validation, `prepare_replay`, temporary configuration cleanup,
the actual EtaCtrl Config constructor and the existing persistence provider.
It constructs a **separate 1800-s configuration**: exactly 10 x 180-s steps,
one integration step/sample, one environment, one episode, seed 123, no random
slice, no warm-up, unchanged `quantity_temperature`. There is no duration,
live, S3 or corrected-variant opt-in. The frozen 168-h contract is not edited.

All 10080 minute rows remain available read-only. Physical input ticks would
be 0..1620 s, with the terminal observation at 1800 s already inside the real
archive. The short configuration requires no padding or invented endpoint.
The manager retains its full-week source coverage; it is the environment's
episode duration that limits the requested integrations. A nonphysical test
of ETA-Ctrl's real BaseEnv verifies 10 transitions and 11 logged states without
an intermediate reset. This is **not** a physical runtime or solver test.

The current entrypoint deliberately has no `.play()` dispatch: causal startup
has not passed review. `--run-local-fmu` requests execution but cannot override
this gate; it saves a fresh BLOCKED receipt instead. Completing a physical
executor remains pending, including early-stop/state/action/constraint checks,
terminal settlement, boiler export and simulator cleanup. No mock is used to
manufacture physical diagnostics or a PASS.

## Causal startup blocker

The controller trades immediately at decision time 0. The existing replay
agent binding retains `legacy_scenario_window`: **future-informed B0**, not a
causal provider. The Phase-2C.1 guard intentionally rejects silently replacing
it with persistence. No such guard was removed.

Direct probes use `PersistenceForecastProvider` with a historical-only
`SimulationScenarioDataSource` pointing to the selected ORIGINAL payload.
At issued time 0, persistence requests **[-60,0) s**. The file begins at 0,
so all six consumers return `ForecastUnavailableError` for all four configured
product/lead identities: 900/0, 3600/0, 3600/3600, 3600/7200. There are **24
unavailable probes per scenario**, without Oracle target reads or model fitting.
The provider is not intrinsically noncausal; its required start history is
absent. A separate read-only test at t=60 confirms it reads [0,60), preserves
the signed ICTM value and identifies cutoff 0, strictly before issuance.

ConsumerAgent catches unavailable predictions and uses its physical-energy
ledger (`unavailable_meter_fallback`). At the first decision that new ledger
is zero after interval rollover. Running this silently would not validate
persistence with permitted start history, especially for the nonzero initial
ICTM/UFH loads. No meter-fallback startup policy was substituted. Later
historical timestamps alone also do not establish a verified reveal/arrival
boundary for minute observations relative to 180-s control sampling.

No original-neighbor observations, fabricated pre-start rows, constant padding,
training context or warm-up were inserted. Known-future B0/Oracle were not used
as causal replacements. Resolving this needs a reviewed minimal initialization
context/reveal binding for the existing provider, not new ML training. It must
declare the context identity/cutoff, time-origin mapping, first complete sample,
fallback policy and all six consumer bindings. Do not silently implement the
full causal forecasting replay adapter in this smoke phase.

## Reproduction commands and receipts

From the EFTSO root, default **dry inspection**, no saved result directory:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S1
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S2
```

Explicit requests, performed in S1 then S2 order; currently both stop BLOCKED:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S1 --run-local-fmu
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S2 --run-local-fmu
```

Dry inspection returns 0 to indicate a completed inspection, **not readiness**;
always read `status`. An explicit execution request returns nonzero (Python
entrypoint 2) while blocked. Reports have unique UTC/UUID directories under the
git-ignored `eta_heating_networks/results/replay_physical_smoke/`. No older
scenario or result is overwritten. Complete local receipts:

- `S1_ORIGINAL_20261020T123125_289851Z_59275ede/preflight.json`
- `S2_ORIGINAL_20261020T123200_501014Z_e727404f/preflight.json`

These contain dataset/provenance/frozen configuration/FMU hashes, runtime,
configured initialization, all 23 physical-input bindings including original
scaling metadata, product-specific startup errors and zero execution counters.
They are **preflight artifacts**, not episodes/evaluation or solver output.
An earlier S1 receipt in `S1_ORIGINAL_20261020T122930_500135Z_c18cccd8` is incomplete:
JSON serialization encountered ETA-Ctrl's injected StateConfig object. It was
preserved, not reused as evidence. The new report excludes that runtime object,
is tested for JSON serialization and serializes before creating its directory.
No physical initialization occurred during this reporting error or its retry.

## Results and initialization risk

| Observation | S1 ORIGINAL | S2 ORIGINAL |
| --- | --- | --- |
| First original UTC day | 2025-02-11 | 2025-03-18 |
| Archived initial ICTM [kW] | -39.00372314453125 | -40.53828811645508 |
| Archived initial UFH [kW] | -5.470227241516113 | -6.264997482299805 |
| Archived initial StaticHeating [kW] | -1.399198055267334 | -1.1971111297607422 |
| Initial production/heating mode | 1 / 1 | 0 / 1 |
| Completed physical steps / seconds | 0 / 0 | 0 / 0 |
| Classification | BLOCKED before initialization | BLOCKED before initialization |

The same existing cold-start configuration was verified for both: HNHT buffer
60/55/50 degC, VSI 65/55/53.5, HNLT buffer 43/40/37, HVFA 35/30/25, HNHT
nonstorage 45 degC; existing environment code converts to Kelvin and applies
baseline FMU parameter overrides. These are **configuration values**, not
observed effective FMU states. No alternate initial conditions were selected.

There are no physical temperature trajectories, action outputs, constraint
evaluations, solver warnings, wall-clock simulation times or numerical-error
counts. They are **unobserved**, not zero or passed. High-load initialization,
nonfinite temperatures, infeasibility, transients, limit violations and solver
divergence consequently remain untested. There is no evidence yet to change
the cold start or approve a warm-up. Full-week physical testing is premature;
it additionally retains the documented complete-product/tail-policy gate.
An isolated physical-input-only diagnostic could be approved separately, but
would not establish MAS/MBC controller validation and was not performed here.

## Validation and preservation

Added files: `experiments/mbc/replay_smoke.py`,
`tests/test_coupled_replay_smoke.py`, and this document. Existing evaluator,
manager, provider, controller, model, tuning and scientific input files are
unchanged. Focused tests cover dry/explicit opt-in, forbidden scope, provenance
failure without historical fallback, startup causality/product identity, JSON
serialization, exact stub step budget, temporary-file/environment restoration
on exception, and forbidden FMU/model/network entrypoints. Existing evaluator
default/context and replay tests remain in the regression subset.

Acceptance: 15 focused tests and 342 combined relevant offline tests passed,
0 failed, 0 skipped. The full repository suite, physical simulation tests and
model-training tests were deliberately not run. Ruff, formatter and whitespace
checks apply to the two new Python files. Original/generated scenario hashes
and physical files are verified unchanged; no parent gitlink/index update,
commit or push is part of this phase.

**PHYSICAL SMOKE BLOCKED: causal replay startup/context unavailable for S1 and S2.**

## Causal startup follow-up

Starting HEAD: `fd98af9`, same `feat/paper-scenario-replay-builder` branch.
The earlier blocked receipts remain unchanged. No commit or push was made.

### Requirement and minimal integration

The first MAS decision calls ConsumerAgent.trade at time 0. Persistence needs
one completed source **power observation in kW**, not a realized 15-minute
energy product, cumulative meter reading, temperature or learned feature.
All six configured consumers use signed power: negative withdrawal becomes
positive market demand/BUY; positive injection becomes SELL. No absolute-value
clipping or unit conversion is introduced in the history adapter. Product
energy continues to be computed by the existing demand_prescribed logic.

`replay_startup_context.json` versions policy `REVISION-A-PERSISTENCE-STARTUP-v1`.
`replay_history.py` reads the unchanged original source, verifies its frozen
SHA256 before/after reading, and requires exact unique minute timestamps and
finite values for all six signals. No interpolation, smoothing, zero filling,
neighbor-day lookup, Ridge loading or training occurs. Legitimate source zeros
remain distinguishable from missing observations, which fail closed.

Approved context: **[2025-01-07 00:00 UTC, 2025-01-14 00:00 UTC)**, 10080 minutes.
Original UTC minus the fixed Jan14 cutoff becomes synthetic seconds
**[-604800,-60]**. The original Jan13 23:59 minute supplies **[-60,0)**.
UTC, Europe/Berlin and synthetic timestamps are separately saved in the context
mapping. The synthetic time_origin remains Jan14, not Jan7; the controller
therefore still issues its first request at 0 rather than at +604800.

At t=0 no evaluation measurement is revealed through the history API. After
a successful 180-s transition, minute observations at 0,60,120 become available:
each minute s is available only after s+60. Later decisions use the last
completed revealed minute. A requested as_of cannot advance the reveal clock.
Unknown signals, missing/duplicate timestamps, nonfinite values, incompatible
power/accounting units or signs, wrong source hashes and unsupported/unrevealed
windows raise before physical execution can proceed. Oracle diagnostics are
explicitly unavailable, leaving their target fields empty.

These are **minute exogenous scenario observations**, not reconstructed FMU
energy or measurements at hidden original calendar neighbors. The physical
environment still holds its existing 180-s input sample. Neither minute-energy
conservation nor a real installation's observation latency is established.

The runtime hook binds the existing PersistenceForecastProvider to all six
already configured consumers after their normal setup and before the first
control decision. It replaces their forecast source/provider only in that
model instance, and records effective configuration. Their physical-energy
ledgers, get_state integration, clearing, settlement, parameters and action
adapter are unchanged. The first zero realized-energy ledger is genuine: no
physical interval has elapsed. It is **not used as a forecast fallback**.
Normal evaluator defaults, replay_agents' B0 guard and the preparation-only
168-hour contract remain unchanged; only the explicit smoke runner adds this hook.

### First forecasts and causal bid evidence

The prefix's final minute is identical for S1/S2 and both data variants:

| Consumer | Signed forecast [kW] | First 900-s consumer order [kWh] |
| --- | --- | --- |
| StaticHeatingSystem | -0.7005427479743958 | BUY 0.17513568699359895 |
| CentralMachineHeatingSystem | 0 | Structural zero, no nonzero requirement |
| CentralMachineSupplySystem | 0 | Structural zero, no nonzero requirement |
| CompressorSystem | 0 | Structural zero, no nonzero requirement |
| UnderfloorHeatingSystem | -8.31108570098877 | BUY 2.0777714252471925 |
| InnerCapillaryTubeMatsSystem | -21.527759552001957 | BUY 5.381939888000489 |

These order quantities describe the independent real-ConsumerAgent tests,
not a claim that every order cleared in the complete MAS. All four configured
product/lead identities are retained. Each actual successful physical run logs
30 consumer forecast records: 24 at issuance 0 with cutoff -60, then six at
issuance 900 with cutoff 840. All records are `persistence` / `ok`; none uses
B0, Oracle or unavailable_meter_fallback. First valid MAS forecast/bid time is
0 in both runs. Every saved history access ends at or before its as_of.
Independent tests alter every unrevealed future load and show unchanged first
forecasts and consumer bid directions/quantities.

### Actual local physical evidence

The commands above still apply: default dry runs report READY and do not create
an FMU; explicit `--run-local-fmu` requires both S1/S2 preflights to pass.
The runtime uses actual EtaCtrl environment/model preparation, the exact existing
HeatingNetworks class and its real FMUSimulator. It calls the existing
controller's control_rules and raw environment.step ten times, rather than
VecEnv.step, to avoid the automatic post-terminal reset. No independent physical
simulator is implemented. Python network connections are denied during execution.
Native side files are confined to the new ignored run directory. All physical
steps, initial effective parameters, observations, actions, boiler diagnostics,
market logs and history accesses are saved before resources are closed.

| Actual observation | S1 ORIGINAL | S2 ORIGINAL |
| --- | --- | --- |
| Initial ICTM / UFH [kW] | -39.003723 / -5.470227 | -40.538288 / -6.264997 |
| Final classification | PASS | PASS |
| FMU instantiated | Yes | Yes |
| Physical transitions / simulated seconds | 10 / 1800 | 10 / 1800 |
| Saved episode states | 11 | 11 |
| Wall time, context/runtime/export included [s] | 8.661 | 8.063 |
| HNHT upper temperature min / max / final [degC] | 47.131 / 65.973 / 65.973 | 52.825 / 60.000 / 57.725 |
| HNLT upper temperature min / max / final [degC] | 37.671 / 43.000 / 37.671 | 38.865 / 43.000 / 38.865 |
| HNLT lower minimum [degC] | 35.684 | 37.000 |
| Nonfinite states/actions or solver exception | None detected | None detected |
| First-decision boiler fallback | reverse_zero_or_low_flow | reverse_zero_or_low_flow |

Successful artifacts under `eta_heating_networks/results/replay_physical_smoke/`:

- `S1_ORIGINAL_20261020T135218_101941Z_8cc1e296/`
- `S2_ORIGINAL_20261020T135717_077082Z_4bb4309f/`

Each contains preflight.json, physical_smoke.json, effective_agents_config.json,
smoke_000-01_episode.csv, bidding_log.csv, boiler_dispatch.csv, history_access.csv,
startup_context_kw.csv, startup_context_mapping.csv and runtime/ETA-Ctrl logs.
The JSON records effective FMU parameters and actual initial observed states;
these parameters are **identical across S1 and S2**. The measured initial VSI
lower temperature is about 53.8 degC despite its existing 53.5-degC model
initialization parameter; measured node temperatures and parameters are not
silently equated. No warm-up or initialization adjustment was performed.

One S2 attempt is deliberately preserved as FAIL:
`S2_ORIGINAL_20261020T135340_320733Z_16bfb1e6/`, 2 physical steps / 360 s.
The extra smoke diagnostic called ETA-Ctrl's abort checker on a derived scalar
absolute_temperature_error that is not a StateVar, causing KeyError. Only that
extra checker was corrected: all finite states are checked, and any explicitly
declared abort bounds are checked by name after scalar conversion. No ETA-Ctrl,
environment, controller or FMU logic changed. A dedicated regression tests
derived scalars, array-valued bound violations and nonfinite values. S2 was
repeated under a fresh name without changing scientific inputs. All numeric
columns in its first three exported rows match the failed attempt **exactly**
(maximum absolute difference 0), demonstrating the diagnostic-only correction.
S1 was not repeated; its numerical/finite-state evidence remains valid.

### Interpretation and limits

PASS means only ten successful physical transitions, finite numeric states,
finite actions within existing bounds and no declared abort-bound violation.
The current MBC StateConfig declares **no finite temperature abort bounds**:
this is not a certified operating-temperature or supply-quality acceptance.
The cold-start transients are substantial, particularly S1's early HNHT drop
below 50 degC. Boiler mapping clipped to its existing lower bound in nine S1
decisions and six S2 decisions after the initial low-flow fallback. These are
observations, not grounds for tuning or claiming optimal control.

The existing CSV exporter backfills missing derived initial metrics. Its
initial absolute_temperature_error is therefore not an independently measured
initial error; use raw initial_observed_states for initialization diagnostics.
No KPI formula or exporter was changed. No Python warnings were recorded;
boiler warning/status evidence is retained in its diagnostic CSV. No broader
solver-tolerance or continuous-within-step thermal-limit claim is made.

A concatenated historical-day replay is **not automatically a historically
chronological online backtest**. This common pre-cutoff context is an approved
initialization convention, not the actual preceding Feb10/Mar17 history of
the first selected source days. It supplies no additional physical week or
evaluation minutes and is not fitted training data. Original source-calendar
features for Ridge/nonlinear models remain outside this implementation.

The startup/provider integration no longer blocks bounded physical execution.
A full-week run still needs separate approval, operational-temperature criteria,
day-join assessment and the documented product-tail policy. No 168-hour
stability, forecasting-quality or real-plant result follows from these smokes.

### Final validation

369 relevant offline tests passed (including startup, bid-mutation, both-scenario
execution gate, cleanup, and unchanged builder/correction/evaluator regressions),
0 failed, 0 skipped. Full repository tests containing training/physical runs
were not selected. Ruff, format and whitespace checks cover all changed Python
files. Existing source, scenario bundles, scientific manifests and physical
files remain byte-identical; the parent gitlink remains 6ffe5f3.

Changed files: replay_history.py, replay_startup_context.json,
replay_smoke_runtime.py, replay_smoke.py, test_replay_startup_context.py,
test_coupled_replay_smoke.py and this document. No common controller/provider,
FMU, live config, paper, parent file or scientific input was changed.

**CAUSAL STARTUP CONTEXT VALIDATED. PHYSICAL SMOKE PASS for S1 and S2 (1800 s each).**

### Corrected legacy replay safety, 2026-10-22

The results above retain their historical execution contract; they are not
retroactively corrected physical references. See the dated Phase 2C.3b section
in [the corrected S1 readiness audit](coupled-replay-s1-corrected-readiness.md).

Corrected replay now requires `MAS_LEGACY_UFH_ICTM_X1000=1` and the verified
legacy FMU identity before initialization. The ordinary non-replay adapter
remains opt-in. A physical request additionally requires
`--acknowledge-assumed-price-schedule`; use the verified parent interpreter
`..\..\.venv\Scripts\python.exe` from the EFTSO root.

Short and boundary runs are intermediate prefixes of the approved 168-hour
market contract, not artificial economic episode ends. They save priced
completed intervals and pending books in `market_checkpoint.json`, together
with price-access and product-eligibility evidence. The latest physically
completed interval awaits the next normal control-cycle settlement; no zero-
price terminal reconstruction or premature weekly finalization is created.
At 88200 s this means 97 normally settled intervals per network, plus the
physically completed but still pending 98th interval. A checkpoint is not
a native FMU restart image. New execution receipts identify source changes,
effective units, configuration, scenario, provider and policy explicitly.

No new physical execution occurred during this implementation. Request a new
controlled 30-minute corrected S1 smoke first, then reassess thermal quality
before separately approving the 24.5-hour boundary diagnostic.
