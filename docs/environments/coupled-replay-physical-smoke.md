# Coupled replay physical smoke: Phase 2C.2

**2026-10-20: PHYSICAL SMOKE BLOCKED for S1 and S2. No FMU was initialized.**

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
