# Revision A: S3 smoke and first-day boundary preparation

Historical checkpoint: the separate S1 boundary run was subsequently executed
by the user. Its saved physical evidence is reviewed in
[Phase 2C.3 boundary analysis](coupled-replay-boundary-analysis.md).
The pending-approval statements below describe the earlier preparation task.

2026-10-20. Starting branch `feat/paper-scenario-replay-builder`, HEAD `daf2a55`.
Extends [physical smoke and causal startup](coupled-replay-physical-smoke.md),
not the frozen selection, ordinary evaluator, controller or FMU. No commit/push.

## Actual S3 ORIGINAL evidence

The actual configuration-only preflight returned **READY**, followed by one
explicitly requested local physical execution, **PASS**:

`eta_heating_networks/results/replay_physical_smoke/S3_ORIGINAL_20261020T144634_095266Z_6c0298fa/`

| Observation | Actual result |
| --- | --- |
| Original first source day | 2025-05-08 UTC |
| Physical transitions / duration / saved states | 10 / 1800 s / 11 |
| Wall time, context/runtime/export included | 6.220 s |
| Environment reset / simulator initialization | 1 / 1 |
| Initial production / heating mode; all subsequent samples | 1 / 0 |
| Initial signed StaticHeating load | -0.996380 kW |
| CMH, CMS, Compressor, UFH, ICTM exogenous load | 0 kW throughout this 30-minute window |
| HNHT buffer upper: initial / min / max / final | 60.000 / 47.071 / 65.772 / 65.772 degC |
| HNLT buffer upper: initial / min / max / final | 43.000 / 38.101 / 43.000 / 38.377 degC |
| HNLT buffer lower: initial / min / final | 37.000 / 34.742 / 34.869 degC |
| HVFA upper: initial / min / final | 35.000 / 30.630 / 30.630 degC |
| Nonfinite states/actions, invalid action bounds, solver exception | None detected |
| Recorded Python warnings / native runtime error text | None recorded |
| Termination | Requested 1800 s completed, no extra action/reset |

Source power is signed kW (negative consumption); unchanged StateConfig scaling
converts physical inputs as before. Summer routing is selected by heating=0,
production=1; recorded exogenous CMS/Compressor/UFH/ICTM flows remain zero.
**Active summer HNLT injection is not exercised** in these first 30 minutes.
The scenario-wide summer-injection label must not be taken as smoke coverage.

Effective FMU initialization parameters are identical to both previously passed
S1/S2 runs. No warm-up or imported historical thermal state is used. The existing
cold-start policy and its parameter-versus-measured-temperature distinction remain.
The initial controller requests HEX ON/38 degC, HP ON/338.15 K, CHP1/CHP2/boiler
ON/74 degC, VSI ON/loading, HVFA ON/unloading and OCTM ON/34 degC. Subsequent
named actions and physical responses are recorded, not retuned. Measured HEX
heat flow reaches 29.099 kW and HP electrical power 10.337 kW; these are sampled
responses, not an efficiency or adequate-supply claim.

All 30 saved consumer forecasts are `persistence` / `ok`: 24 at issuance 0 with
information cutoff -60, six at 900 with cutoff 840. No missing-history fallback,
B0, Oracle or training occurs. The approved Jan7-Jan14 prefix is unchanged;
after each completed physical step, only completed synthetic minutes are revealed.
The winter prefix can initially overpredict zero summer loads; this is the
declared startup convention, not evidence of forecast quality.

The boiler records its existing first low-flow fallback, then nine lower-bound
clips. These are retained diagnostics, not solver failures or tuning changes.
Raw initial states, temperature trajectories, effective agent config, named
actions, bidding/settlement log, interval-start scenario inputs, history reads,
lifecycle and runtime logs are saved in the new ignored directory. The existing
initial derived-metric backfill limitation still applies. StateConfig has no
finite temperature abort bounds: PASS is numerical/interface completion, **not
thermal operating-quality certification** or continuous-within-step safety.

## S1 boundary: prepared and dry-run only

The actual default-dry CLI returned **READY**, configured 88200 s / 490 x 180-s
transitions, seed 123, no warm-up, unchanged `quantity_temperature` and cold state.
**No separate physical-run approval was given; no 88200-s FMU run was executed.**
Physical behavior, solver response and thermal continuity at t=86400 are unknown.
The prior 1800-s physical S1/S2 results are preserved, not repeated or extended.

The fixed transition is synthetic t=86400:
2025-02-11 23:59 UTC -> 2025-09-08 00:00 UTC. An offline archive check finds:

| Source-minute input | Before (t=86340) | After (t=86400) |
| --- | --- | --- |
| Ambient [degC] | 4.320 | 12.800 |
| StaticHeating [signed kW] | -1.360372 | -0.345532 |
| UFH [signed kW] | -0.539797 | 0 |
| ICTM [signed kW] | -0.751894 | 0 |
| CMH / CMS / Compressor [signed kW] | 0 / 0 / 0 | 0 / 0 / 0 |
| Production / heating mode | 1 / 1 | 0 / 1 |
| Archived Europe/Berlin hour | 0.983333 | 2.0 |
| Existing synthetic UTC FMU hour | 23.983333 | 0.0 |

These are source-minute discontinuities, not measured physical temperature jumps.
The last physically held pre-join input is at t=86220 (source Feb11 23:57),
because the existing environment uses 180-s sampling; no minute-energy-conservation
claim is made. `applied_inputs.csv` records interval-start archived inputs and
scaling semantics separately from the episode's post-step/next-input state.
The original UTC/Berlin calendars are provenance, not a chronological physical
restart. Raw archived `hour` is preserved, but the unchanged environment supplies
synthetic time-of-day to the FMU; this distinction is explicit in diagnostics.

### Causal product/history and accounting checks

Preflight probes all six consumers with the existing Persistence provider:

| Issuance [s] | Product / lead [s] | Target [s] | Latest permitted source observation |
| --- | --- | --- | --- |
| 82800 | 3600 / 3600 | [86400,90000) | Feb11 22:59 UTC, synthetic 82740 |
| 86400 | 900 / 0 | [86400,87300) | Feb11 23:59 UTC, synthetic 86340 |
| 87300 | 900 / 0 | [87300,88200) | Sep08 00:14 UTC, synthetic 87240 |

All 18 offline requests pass. Target calendar labels come from the mapping,
not target power observations. Configured 900/3600-s products align with midnight;
the ordinary schedule has outstanding lead-time products targeting the next day,
not an internally straddling midnight product. No market/product semantics change.
Changing all next-source-day powers in an in-memory test leaves earlier forecasts
and actual ConsumerAgent bid directions/quantities unchanged, including t=86400.

A nonphysical BaseEnv stub executes all 490 transitions from zero, retains one
simulator identity, advances a state counter 480 -> 481 across the join and logs
491 unique 180-s states, without reset or an extra join action. This is **not a
physical FMU result**. A separate real ConsumerAgent unit test integrates a fixed
test load -12 kW across one 900-s product: 3 kWh settled once at 86400, ledger
reset to zero, next 180 s adds 0.6 kWh. This supports elapsed-time accounting
independence from source calendar jumps; it is not whole-market physical validation.

No join-specific invalid dependency was found in these checks. Thermal continuity
under the actual ambient/load/mode changes remains untested. The 88200-s endpoint
is a bounded diagnostic cutoff: outstanding longer-lead commitments remain, so
this is not full-week settlement or forecast-performance evidence.

### Execution gates and future diagnostic output

Default remains dry. Physical boundary execution requires both execution flags,
separate user approval and S1 ORIGINAL. The programmatic entrypoint also refuses
unapproved long runs before loading data or creating an FMU. No automatic start
follows an S3 PASS, and no jump to 86400, reinitialization or thermal-state import
is implemented. Controller/history/FMU clocks and simulator identity are checked
at every step; actual reset and initialization call counts must both equal one.

When approved/executed, existing traces will be sliced to 85800..87000:
`boundary_states.csv`, `boundary_applied_inputs.csv`, `boundary_lifecycle.csv`,
`boundary_actions.csv` (named columns), `boundary_forecasts.csv`,
`boundary_history_access.csv` (original timestamps) and `boundary_market.csv`
(unchanged network-specific bidding/settlement fields). This window contains
seven existing 180-s control ticks, not invented ticks at 85800 or 87000. No such
physical boundary artifacts exist yet; slice-export tests use stub/fixture data.

Critical numerical/interface failures stop execution. Python KeyboardInterrupt
is classified and writes partial episode/history/input/lifecycle/boiler/market
diagnostics, then closes the original environment; no automatic retry occurs.
Interruption cannot be guaranteed instantaneously inside a native FMU doStep,
and forced process termination cannot guarantee cleanup or a final receipt.

Reproduce from EFTSO root (no result directory for dry checks):

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S3
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S3 --run-local-fmu
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_smoke --scenario S1 --first-day-boundary
```

After a **separate user-approved execution action only**, the last command can
add `--run-local-fmu --approve-boundary-run`. That command was **not executed**.
Every actual execution gets a fresh UTC/UUID directory; prior artifacts persist.

## Regression scope and preservation

386 selected relevant offline tests passed, 0 failed, 0 skipped, covering smoke,
startup, boundary, replay evaluator, builder/ambient correction, scenario data,
interface/config, market/quantity/consumer/accounting, logging, architecture,
boiler and ordinary-evaluator context restoration. No full-suite physical/training
tests were selected. Ruff and format check pass for all six changed/new Python
files; whitespace checks pass. Test-only future mutations never touch source files.

Before/after hashes match for all 162 protected existing files, including original
source, all 29 generated bundle files, scientific manifests, physical models and
previous smoke outputs. Source SHA256 remains
`9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048`;
S3 ORIGINAL remains `84bfc0fa50a0dc4ccd8c6e71e5ed74c4716f6e6f2e72c7fdcf836b9fe3c00538`.
The parent gitlink is unchanged at 6ffe5f3. No ordinary controller/provider,
shared MBC, live config, scientific input, FMU, Modelica or parent file was edited.

Changed: `replay_smoke.py`, `replay_smoke_runtime.py`, new `replay_boundary.py`,
`test_coupled_replay_smoke.py`, `test_replay_startup_context.py`, new
`test_replay_boundary.py`, this report and the link in the earlier smoke report.

**S3 PHYSICAL SMOKE PASS (1800 s). S1 BOUNDARY PREFLIGHT READY; PHYSICAL EXECUTION
PENDING SEPARATE APPROVAL. No full-week validation or physical supply-quality claim.**
