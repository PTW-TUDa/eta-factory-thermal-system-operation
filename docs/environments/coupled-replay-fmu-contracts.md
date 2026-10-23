# Versioned replay FMU contracts

## Scope and evidence

This compatibility implementation is based on research commit `077820b`.
It neither merges MR !82 nor installs/rebuilds its FMU. The MR archive is
inspected in memory from commit `09e930d`, without loading or extracting its DLL.
No native FMU initialization, reset or step is part of offline validation.
General HeatingNetworks behavior, forecasting, markets, accounting, dispatch,
physical models, scenario manifests and KPI definitions are unchanged.

## Explicit contracts

| Contract | FMU SHA256 | Python UFH/ICTM factor | Internal factor |
|---|---|---|---|
| `legacy-python-kw-v1` | `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84` | 1000 | 1 |
| `mr82-modelica-kw-v1` | `5ac9c33089c77b9a137337f9ddce3dbe421c27f0150f597d7fbf7283d2bdae63` | 1 | 1000 |

The default is the historical legacy contract. Smoke and weekly preflights
accept an explicit `--fmu-contract` selection. Selecting a contract does not
install a model, enable scaling, relax execution approvals or prove physics.
`MAS_LEGACY_UFH_ICTM_X1000` must be `1` for legacy and `0` (or unset) for MR !82;
other values and unknown contract IDs are rejected. A wrong path/hash or a
model/adapter mismatch is rejected, including when a READY receipt is supplied.
The smoke CLI additionally accepts `--fmu-path` for a separately stored corrected
archive. It must match the corrected contract hash; the tracked legacy archive
is never copied over or replaced. The legacy contract remains canonical-path
restricted. The selected resolved path is saved in the receipt, propagated
through the repeated preflight, and bound to the existing environment immediately
before its first reset. A different path at initialization/reset is rejected.

Both source loads remain signed kW, negative for withdrawal. Only UFH and ICTM
are converted; no sign inversion or change to other inputs occurs. Public FMI
inputs do not declare units. Their effective units are W in legacy and kW in
MR !82; the physical consumer Q_flow inputs remain W. The corrected XML gains,
their alias connections, model identity and HP1 metadata are checked explicitly.

HP1 remains numeric ON=65.0 and OFF=0.0. The legacy replay implementation is
physically verified; the corrected model's matching automatic value and absence
of declared algorithm-setpoint units are only static evidence. Public K metadata
is not globally changed and does not perform a numeric conversion. Historical
338.15 actions remain erroneous historical observations, not corrected results.

## Execution boundary and provenance

The existing `track_effective_inputs` context wraps the instance's existing
input assembly and `_init_simulator`. It never performs additional scaling.
Before every native construction/reset it rechecks the actual selected path,
file bytes, adapter mode and initial gain/HP1 overrides. A swapped model after
preflight/context entry is therefore rejected before the native method is called.
Input assembly rejects midrun mode changes and missing/nonfinite thermal values.
This safety scope is the guarded paper replay, not arbitrary general simulator use.

New `execution_provenance.units` retains the old receipt fields and adds model
contract ID/hash, GUID/build metadata, scaling location/factors, source/effective
units/signs and explicit HP1 evidence status. Receipts without the new field keep
their strict legacy interpretation. No historical receipt or artifact is rewritten.

The frozen manifest keeps its legacy physical-reference hash. An explicit
corrected-model execution overlay changes only the expected FMU identity during
configuration preparation. All frozen controller, physical-parameter and dispatch
fingerprints remain mandatory. No source-day selection or research dataset changes.
These fingerprints are byte-sensitive: historical config/dispatch references use
LF, while the parameter JSON reference uses CRLF. A new checkout must reproduce
the recorded bytes; silently normalizing fingerprints at runtime is forbidden.

## Offline validation and remaining gates

`test_replay_fmu_contracts.py` blocks native constructors/reset/step and inspects
the two pinned Git archives. It exercises valid and invalid contracts, negative
loads, unchanged other inputs, repeated assembly, mode/model replacement,
initialization/reset guards, static HP1 assumptions and actual dry preflights.
Existing legacy adapter and replay safety/provenance tests remain unchanged.

The MR archive's generationTool license declaration is recorded as metadata,
not an additional preflight gate. The corrected archive is intended to use the
same existing Python/FMPy environment. Investigate licensing only if an actual
initialization/execution error points to it; do not bypass licensing. No such
runtime has been attempted here. Corrected-model runtime compatibility is NOT
established. A separately authorized initial runtime test must verify initialization,
effective UFH/ICTM scaling and the numeric 65.0 HP1 selector/physical chain before
any boundary or weekly migration. The existing general simulator continues to
use its legacy adapter implementation; there is no implicit global migration.

## Minimal corrected S1 smoke

From this contract worktree, using the existing research Python environment:

```powershell
$py = "C:\Users\F.Meldt\dev\mas\mas-pilot\.venv\Scripts\python.exe"
$smoke = "eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke"
$fmu = "C:\Users\F.Meldt\dev\worktrees\eftso-mr82-kpi\eta_factory_thermal_system_operation\eta_heating_networks\environment\eta_heating_networks.fmu"
$env:MAS_LEGACY_UFH_ICTM_X1000 = "0"
& $py -B -m $smoke --scenario S1 --fmu-contract mr82-modelica-kw-v1 --fmu-path $fmu --verbose-json
```

This only performs the offline preflight. `READY` does not establish physical
validity or license availability. After separate authorization, append
`--run-local-fmu --acknowledge-assumed-price-schedule` to the same invocation.
Do not supply `--first-day-boundary`. The existing runner retains 10 x 180 s,
seed 123, unchanged initialization and causal Persistence/MAS behavior. Both
S1/S2 preflights must still pass; only S1 is physically executed. Results receive
fresh timestamp/UUID directories under `results/replay_physical_smoke`, with
the model contract/hash/path recorded. Missing runtime dependencies or native
execution errors are saved as failures, never converted into a physical PASS.

The legacy invocation remains unchanged: canonical legacy file, default contract
`legacy-python-kw-v1`, and `MAS_LEGACY_UFH_ICTM_X1000=1`. Restore the adapter
environment variable before switching contracts. A fixed-action A/B harness is
not part of this change; investigate it only if the initial smoke warrants it.

## Validation receipt (2026-10-23)

Using the established research Python environment, with bytecode/cache writing
disabled where supported:

- Contract, unchanged legacy adapter, replay execution safety/provenance and
  coupled smoke-preflight files: **132 passed**.
- Weekly-runner preflight/CLI/programmatic-approval selection: **9 passed**,
  13 unrelated long-loop/saved-artifact tests deselected; no physical week run.
- Ruff lint, formatter check and Git whitespace checks passed for the changed scope.
- Both pinned archives were read from Git. Corrected-model filesystem reads in
  isolated tests resolve to the same in-memory blob for identity and streaming
  hashes; the on-disk FMU was never replaced or executed.
- Existing historical tests were not edited. Their byte-sensitive guards caught
  the new worktree's automatic line-ending conversion; reference checkout bytes
  were restored rather than weakening the frozen hashes.

## External-file selection validation (2026-10-23)

The existing contract, unchanged legacy-unit adapter, execution-safety, smoke
preflight and MBC action-adapter suites plus the new external-file selection
tests: **154 passed**. The new tests use disposable copies of the pinned Git
archive and forbid native initialization/reset/step. ETA-Ctrl's real Python
initialization method is exercised only with its entire simulator constructor
replaced by a Python stub, verifying the selected path and 1800/180-s settings.
Coverage includes wrong hashes/modes, file replacement, path drift, no model
swap after initialization, exactly-once scaling, preserved authorization and
distinct result directories. No physical runtime or fixed-action comparison
is claimed. Historical tests and source artifacts remain unchanged.
