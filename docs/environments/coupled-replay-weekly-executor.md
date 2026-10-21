# Phase 2E: guarded weekly replay executor

2026-10-21. Starting branch `feat/paper-scenario-replay-builder`, HEAD `144fdd8`;
clean working tree. No commit, push, merge, parent edit, new physical run or
training in this phase. This is software preparation, not a weekly physical result.
See [terminal contract](coupled-replay-terminal-settlement.md) and
[previous physical boundary evidence](coupled-replay-boundary-analysis.md).

## Scientific and execution contract

The first execution candidate is **S1 ORIGINAL / Persistence**, fixed 604800 s,
180-s sampling, 3360 physical transitions and 3361 states. Seed 123, one environment,
one episode, deterministic cold state, zero warm-up and existing
`quantity_temperature` are retained. Scenario selection, all source days and their
synthetic order, archived values, units, FMU, Modelica, market economics, physical
interlocks, accounting and Persistence mathematics are unchanged.

Existing context [2025-01-07,2025-01-14) UTC maps to synthetic [-604800,-60].
Subsequent history reveals completed minutes only after a successful 180-s step.
Pre-bid availability probes use the real provider only for scheduled, admitted
products. No phantom 900-s target is requested on non-market ticks near the end.
All six consumer providers must remain Persistence/ok; missing history or a
B0/Oracle/meter fallback fails before the corresponding physical action.

The explicit tariff policy is `assumed_exogenous_known_ahead_tariff_v1`, contract
`REVISION-A-MARKET-TERMINAL-v2`. It is identical across forecast variants, independent
of demand history, **not evidence of historical price publication**. No fully
historically causal price-backtest claim is made.

Product (duration,lead) pairs remain (900,0), (3600,0), (3600,3600), (3600,7200).
Last admissible issue times are 603900, 601200, 597600, 594000 respectively.
All 1176 scheduled identities are examined; 1173 enter bid creation and three
post-horizon offers are rejected. Accepted commitments are never truncated.
Final action is at 604620; no action, bid, clearing or physical step at 604800.

## CLI and preflight

From the EFTSO repository root, **dry only**:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week --scenario S1 --variant ORIGINAL --provider persistence
```

The tested command reports READY, physical=False, steps=0/3360, t=0, no result
directory and no measured simulation wall time. Configuration files exist only
inside the already established temporary context and are removed on exit.
`--verbose-json` exposes the full preflight, including captured configuration logs.
No default invocation calls EtaCtrl.play/prepare_model or creates an FMU.

Dry preparation supports S1/S2/S3, ORIGINAL only. S2/S3 are **not execution
candidates**; their physical invocation fails before preparation, even with all
flags. CORRECTED_AMBIENT is a future extension, currently rejected by argparse.
No duration, live, resume, Ridge, Oracle or generic output-path switch exists.

The physical CLI needs **all three flags**: `--run-local-fmu`,
`--approve-weekly-run`, `--acknowledge-assumed-price-schedule`. The direct run_week
API enforces the same gates before creating a directory or preparing an environment.
The approval flag records the operator's separate approval; this phase supplies
no such execution approval. Ready software is not permission to start a run.

## Real integration and lifecycle

`replay_week.py` reuses prepare_replay/replay_overwrite, inspect_smoke's XML and
startup checks, actual EtaCtrl configuration and temporary simulation StateConfig.
It verifies coupled simulation/controller classes, hard episode budget, seed,
single environment and boiler mode. The inherited B0 preparation contract is not
relabeled or changed; runtime binding is explicit and happens before decision 0.

`replay_week_runtime.py` follows the previously validated raw-step route:

1. Revalidate preflight, frozen payload, source/FMU/config hashes and startup.
2. Create a fresh UTC/UUID directory, save input/provenance metadata and context.
3. Prepare the existing HeatingNetworks environment and MBC controller; bind
   startup history, then the approved finite-horizon/tariff contract.
4. Reset and initialize once. Execute exactly 3360 raw env.step calls, never
   VecEnv.step (avoids automatic reset). At each tick check controller/history/
   simulator clocks, simulator identity, finite states, declared abort bounds,
   finite/bounded actions and expected truncation. Reveal history only on success.
5. Retain thermal states and one simulator across all six source-day joins.
6. Export all 3361 states, call the existing finalizer **once**, require SETTLED
   and all 672 unique priced 900-s periods in each network. No copied unpriced
   log_terminal_interval call occurs here.
7. Reuse env.render for the repository's unchanged evaluation JSON/plots. Save
   separate thermal-quality diagnostics; close FMU and logs without reset/retry.

The finalizer integrates the saved 604800 observation into [603900,604800), then
uses the original SO/billing methods. It computes current rates from the rolled
accepted book and existing limit (0.3 EUR/kWh under this configuration), not a
new constant/fallback/auction. Existing BUY/SELL and HP/HEX network signs remain.
Repeated finalization is idempotent; the existing tests also reject changed state
evidence, missing prices, gaps or outstanding commitments. Completeness describes
the supported accounting model, not a newly invented zero-sum cash ledger.

## Outputs and reproducibility

Fresh actual runs go to `eta_heating_networks/results/replay_week/`
`S1_ORIGINAL_PERSISTENCE_<UTC>_<UUID>/`. No actual directory was created here.
Expected artifacts:

- `preflight.json`, `weekly_run.json`: exact Git HEAD/branch/dirty filenames,
  normalized tracked-patch hash, executor-source hashes, original source/data/
  bundle/FMU hashes, source-day order, policy/version, startup protocol,
  seed/horizons, baseline and effective initialization, dependency versions and
  OS/architecture. No environment dump, tokens or credentials.
- `source_day_mapping.csv`, `startup_context_mapping.csv`, `startup_context_kw.csv`:
  copied scientific coordinates and approved context, never edited source files.
- `effective_agents_config.json`, named `actions.csv`, `applied_inputs.csv`,
  `forecasts.csv`, `history_access.csv`, `lifecycle.csv`, `boiler_dispatch.csv`.
- `week_000-01_episode.csv`, existing evaluation JSON/PDF/plots and `bidding_log.csv`.
- `market_terminal_contract.json`, `product_eligibility.csv`, `price_access.csv`,
  `terminal_market_audit.json`, `thermal_quality.json`, `runtime.log`.

Scientific inputs, actual outputs, market accounting and derived diagnostics are
separate. The original exporter still backfills derived initial metrics; raw
initial states are separately retained, not silently treated as measured KPIs.

Console progress is limited to 0/25/50/75/100% of physical steps, with scenario,
provider, steps, elapsed simulated seconds, wall time and path. 100% integration
does not imply successful final accounting/export; only final COMPLETE does.
Full traces and warnings remain in files. Optional psutil records sampled RSS at
milestones; Windows process-lifetime peak working set is labeled as such, not a
new run-specific peak. If unavailable, values are null, not guessed.

## Failure and interrupt behavior

KeyboardInterrupt produces INCOMPLETE; initialization, solver, invalid state/
action/history/tariff/settlement and output failures produce FAIL/BLOCKED as
appropriate. No incomplete delivery is terminally settled. Best-effort cleanup
preserves partial episode, market, history, actions and error receipt, then closes
allocated resources. If export itself fails, output_errors and console identify
that loss; a full disk cannot guarantee a saved receipt. Graceful shutdown does
not guarantee instant cancellation inside native doStep or recovery after a hard
process kill. No fake resume, automatic simulation retry or rollback of FMU state.
Python network connects are blocked during physical execution; this is not a
claim of OS-level containment of arbitrary native libraries. No live class or
plant-access code is used.

## Thermal-quality interpretation

`replay_week_quality.py` reuses temperature extraction and constraint_review from
the saved-run analysis. Its classifications remain distinct:

- A: logged HP model-interlock ranges/response and action bounds, not certified
  manufacturer/plant envelopes. Outside-sample timestamps and responses are kept.
- B: descriptive SO mean-node target tracking (production-dependent), sample MAE/
  RMSE, plus unchanged official evaluator KPIs. No new acceptance threshold.
- C: upper/lower-node mean SOC operating bands and recorded storage trajectories,
  not hard per-node network safety limits.
- D: network exceedance duration remains null/NOT ASSESSED without approved bounds
  and sampling rule. Numerical completion is not acceptable thermal regulation.

Report fields cover HNHT/HNLT and storage min/max/initial/final, HP interlocks,
binary command switching rates, left-held heating/production modes and signed
consumer injection/withdrawal profiles. Profile durations are not continuous
interlock durations or fabricated physical sensors. Existing per-network positive/
negative balancing remains separate from unmet demand or a physical energy residual.
Inventory v1 is retained verbatim; its historical unpriced-terminal entries are
explicitly superseded by the saved v2 terminal receipt, not applied to new finance.

The known physical HNLT excursion, HNHT join transient and HP response remain
limitations. The saved 24.5-h data is read-only verification, not a new run.

## Validation and readiness

The new module initially passed 21 offline tests, including the entire real
controller/agents/market/history/settlement path with fixed **NONPHYSICAL** state
stubs and quantity_temperature adapter. Those states are not Modelica predictions.
Verified: 3360 steps, 3361 states, one initialization/reset, all six joins, all six
Persistence histories, final time/action, three rejected products, no out-of-range
price read, 672 settled periods/network, one terminal call and repeat no-op,
unapproved CLI/API rejection, fail/interrupt handling and no premature settlement.
Real native FMU entrypoints are forbidden throughout these tests.

Quality extraction against the original physical boundary artifacts recovers
HNLT max approximately 55.24 degC and two T1 outside samples, without changing files.
No further physical FMU was instantiated. Broad offline regression: **574 passed,
0 failed, 0 skipped** across 35 selected modules/node selections (423.15 s).
After the final profile/export/console refinements, the complete new executor
module passed **22 tests** (101.97 s), including bounded verbose JSON output.
The repository's unrelated physical/training tests were intentionally excluded.
Ruff and the four-file formatter check pass. Git whitespace checks cover each
new file, not just the empty tracked diff.

All **682/682** existing tracked/input/result hashes remain unchanged, including
all 102 earlier physical/analysis artifacts and the prior price-contract checks.
No new physical or contract-audit result directory was created. Parent gitlink
remains `6ffe5f377b025471469384d4d285ce62e69ba601`; HEAD remains `144fdd8`.
The Git index is untouched. Exactly five new untracked files belong to this phase:
replay_week.py, replay_week_runtime.py, replay_week_quality.py, test_replay_week.py
and this report. Existing smoke/boundary runners and their short-run guards,
contracts, models, forecasts, source data and ordinary MBC remain byte-identical.

Runtime planning only: scaling 35.21 s / 490 transitions linearly gives about
241 s for 3360, or 317 s from the user-reported external 46.23 s. These are not
measured weekly times; solver trajectories, preparation and plotting can differ.
Prior 5.722-MB original output suggests about 39 MB by linear scaling, not a disk
or RAM guarantee. Weekly RSS, native solver stability and physical energy delivery
remain unverified.

**WEEKLY EXECUTOR READY means offline software readiness only.** Before the first
physical week, the owner must separately approve S1 ORIGINAL execution and
acknowledge the unresolved thermal-quality assessment. Five later physical joins,
weekly solver dynamics and physical terminal closure have not yet been observed.

Exact future command, **NOT EXECUTED in Phase 2E**, only after separate approval:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week --scenario S1 --variant ORIGINAL --provider persistence --run-local-fmu --approve-weekly-run --acknowledge-assumed-price-schedule
```
