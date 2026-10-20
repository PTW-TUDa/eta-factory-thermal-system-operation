# Phase 2C.3: saved S1 physical boundary analysis

2026-10-20. Branch `feat/paper-scenario-replay-builder`, HEAD `daf2a55` plus the
preserved uncommitted [S3/boundary preparation](coupled-replay-boundary-validation.md).
**Analysis/reporting only: no new physical simulation, training, commit or push.**

## Verified run and provenance

Selected existing run under `eta_heating_networks/results/replay_physical_smoke/`:
`S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261020T153438_219980Z_69fc3871/`.
Its saved JSON, episode, lifecycle, inputs, forecasts and market traces identify
**real physical S1 ORIGINAL execution**, not a dry receipt or stub: PASS, 490
transitions of 180 s, 88200 s, 491 states, one reset and one FMU initialization,
one continuous simulator identity, no duplicate timestamps or post-terminal action.
First forecast/bid is at 0; history is revealed through 88200. Recorded internal
wall time is 35.212 s; external 46.23 s is user-reported, not independently measured
by this analysis. No Python warnings or solver exception are recorded.

The data validator verifies the frozen design and all original bundle hashes.
Every saved interval-start archived row matches the validated ORIGINAL payload
(absolute tolerance 1e-12), including all modes and flows. The saved startup powers
also match the approved original Jan7-Jan14 prefix and protocol. SHA256:

- Original source: `9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048`.
- S1 ORIGINAL: `59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4`.
- Bundle provenance: `af1ec49ad72699ec780d17d461c9b2219527970e53b6fe98825152622d1e8100`.
- FMU: `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84`.

## Temperatures and continuity

Full-run sampled values, all in degC. Boiler raw Kelvin values are converted
**only in the analysis table**, not in original artifacts or controller inputs.

| State | Initial | Minimum | Maximum | Final |
| --- | ---: | ---: | ---: | ---: |
| HNHT upper | 60.000 | 47.131 | 73.388 | 55.935 |
| HNHT mid | 55.000 | 54.070 | 70.872 | 54.070 |
| HNHT lower | 50.000 | 47.398 | 63.532 | 53.771 |
| HNLT upper | 43.000 | 37.474 | 55.238 | 51.275 |
| HNLT mid | 40.000 | 35.466 | 52.740 | 50.465 |
| HNLT lower | 37.000 | 35.440 | 53.707 | 50.316 |
| VSI upper | 65.000 | 64.964 | 72.995 | 70.862 |
| VSI mid | 55.000 | 54.988 | 70.253 | 68.251 |
| VSI lower | 53.800 | 51.401 | 68.459 | 62.821 |
| HVFA upper | 35.000 | 29.099 | 36.624 | 36.624 |
| HVFA mid | 30.000 | 29.810 | 35.804 | 35.804 |
| HVFA lower | 25.000 | 25.000 | 35.216 | 35.216 |
| HP internal chiller temperature | 22.938 | 22.938 | 50.456 | 48.680 |
| HP internal heating temperature | 20.000 | 20.000 | 69.833 | 54.786 |
| Boiler return | 38.906 | 38.906 | 63.533 | 58.883 |
| Boiler feed | 39.219 | 39.219 | 74.960 | 63.691 |

The state at 86400 is the **end of the final February-driven integration**, before
the first September-driven step finishes at 86580. There is no separate saved
left/right instantaneous state pair at exactly 86400; do not fabricate one.

| State [degC] | t86220 | t86400 | t86580 | First post-join change [K] |
| --- | ---: | ---: | ---: | ---: |
| HNHT upper | 66.389 | 67.521 | 60.963 | -6.558 |
| HNHT mid | 55.727 | 55.531 | 55.123 | -0.408 |
| HNHT lower | 58.148 | 59.122 | 59.221 | +0.099 |
| HNLT upper | 52.526 | 52.805 | 52.692 | -0.114 |
| HNLT mid | 50.275 | 50.467 | 50.721 | +0.253 |
| HNLT lower | 50.979 | 51.297 | 51.576 | +0.278 |

VERIFIED: no recorded reset/reinitialization; network/storage states carry forward
rather than returning to cold initialization. VSI upper moves 70.907 -> 70.903;
HVFA temperatures stay effectively constant. Continuous integration is supported
by the lifecycle and sampled states, not direct inspection of every internal FMU
continuous state. The largest short-window HNHT upper change is 6.558 K/180 s;
HNLT upper 0.633 K/180 s. Startup HNHT upper change reaches 12.869 K/180 s, larger
than the join transient. The wider 82800..88200 window also shows pre-join thermal
cycling: the join drop is not an isolated proof of instability or a reset.

**Numerical completion is verified; acceptable thermal regulation, energy
efficiency and mathematical closed-loop stability are NOT VERIFIED.**

## Actual exogenous input and controller transition

The first join maps Feb11 to Sep08, not adjacent historical dates. The actual
zero-order-held control inputs compare t=86220 (Feb11 23:57 UTC) with t=86400
(Sep08 00:00 UTC). Only 3360 archived ticks would be physically applied in a week,
not all 10080 minute samples; the history channel retains its declared minute cadence.

| Applied source input | t86220 | t86400 |
| --- | ---: | ---: |
| Ambient [degC] | 4.320 | 12.800 |
| Production / heating [0/1] | 1 / 1 | 0 / 1 |
| StaticHeating [signed kW] | -1.794707 | -0.345532 |
| UFH [signed kW] | -0.538023 | 0 |
| ICTM [signed kW] | -0.881288 | 0 |
| CMH / CMS / Compressor [signed kW] | 0 / 0 / 0 | 0 / 0 / 0 |
| StaticHeating flow [m3/h] | 0.096996 | 0.313855 |
| UFH flow [m3/h] | 0.134396 | 0 |
| ICTM flow [m3/h] | 3.240490 | 3.241639 |
| CMH / CMS / Compressor flow [m3/h] | 0 / 0 / 0 | 0 / 0 / 0 |

Volume-flow units/conversion are documented in `simulation_models/.../ETA_HNHT_HNLT.mo`:
external m3/h, internally converted using 1/3.6 to approximate water kg/s. The last
archived minute at 86340 differs from the last physically held input: StaticHeating
-1.360372, UFH -0.539797, ICTM -0.751894 kW. It is valid **forecast history**, not
an additional physical input tick. Original Berlin clock jumps 00:59 -> 02:00;
the unchanged FMU time-of-day follows synthetic UTC 23:59 -> 00:00. These are separate
calendars; no original September temperature state is imported.

All recorded actions are finite and inside the existing 0..1 status/loading,
0..100-degC ordinary-setpoint and 0..400-K HP action ranges. All eight algorithm-mode
activation observations stay 1. At 86400, production mode changes and the existing
adapter requests HEX 38 -> 44 degC and OCTM 34 -> 40 degC, both staying ON; boiler
ON/74 -> OFF/0. HP, CHP1/2, VSI and HVFA remain OFF in this narrow window.
Boiler measured heat flow falls 23.332 -> approximately 0 kW by 86580; HEX heat flow
falls 15.183 -> 9.460, OCTM 9.685 -> 7.681 kW. This is consistent with the saved mode,
action and physical response, not proof of optimal allocation or adequate supply.
Full-run boiler diagnostics retain 267 lower-bound clips, 31 fallbacks, 185 OFF
and 7 normal decisions. No new controller settings are proposed or applied here.

## Actual causal demand and market evidence

VERIFIED: 1038 saved forecasts across all six consumers are Persistence/ok, with
no fallback or B0/Oracle substitution. All 3978 historical reads end at the decision
origin and start one completed minute earlier; maximum as_of is 88020. Forecast
values match approved prefix/revealed signed source observations, not future targets.

| Issuance [s] | Cutoff [s] / original UTC | StaticHeating / UFH / ICTM [signed kW] |
| --- | --- | --- |
| 82800 | 82740 / Feb11 22:59 | -0.831575 / -4.894881 / -0.308180 |
| 86400 | 86340 / Feb11 23:59 | -1.360372 / -0.539797 / -0.751894 |
| 87300 | 87240 / Sep08 00:14 | -0.048470 / 0 / -0.063036 |

CMH/CMS/Compressor forecasts are genuine zeros at these origins, not imputation.
At 82800 the actual hourly requests target [86400,90000) and [90000,93600), with
Feb11 history; at 86400 the quarter-hour targets [86400,87300) but still uses Feb11.
Original-calendar provenance, synthetic product coordinates and available
information therefore remain distinct. Demand history continuity is verified.

Each network has 173 clearing rows plus one final reconstruction. Recorded BUY/SELL
cleared totals balance exactly per clearing row. At 86400 the StaticHeating quarter-
hour BUY is 0.340093 kWh and clears fully; UFH 0.134949 and ICTM 0.187974-kWh BUYs do
not clear. Total HNLT quarter-hour clearing is 10.509292 kWh at 86400 and 9.315385 at 87300.
The log retains rejected/noncleared demand and structural component balancing;
do not equate a correct forecast or a bid with guaranteed physical delivery.
The longer-lead clearings at 82800/86400 are zero despite valid cross-join requests.
No nonzero cross-join forward commitment is established by those rows alone.

Terminal 88200 rows are `reconstructed_no_price`, computed on copies, not a new
control action or fully priced future settlement. Per-product kWh must not be
summed across overlapping horizons as physical energy. **Overall causal market
information is NOT VERIFIED:** ConverterAgent/HP still average archived future
electricity/fuel/feed-in prices. The known-future price assumption is unchanged;
causal demand evidence does not make that price information causal.

## Applicable limits, not invented thresholds

Sources reviewed: MBC StateConfig, effective agent model parameters,
`quantity_models.py`, component action/boiler adapters, FMU XML, Modelica
`Records/HP1.mo`, `Systems/HNHT_HNLT/HeatPump1System.mo`, `ThermalNetworks/HNLT.mo`.

- StateConfig has **zero finite abort bounds**. Observation-space 273.15..373.15
  ranges are not certified network operating limits; logged network temperatures
  are Celsius. Actuator bounds and clipping limits are separate from fluid limits.
- Network/storage `temperature_limits` parameterize SOC using the mean of upper
  and lower nodes; they are not hard per-node safety interlocks. HNLT band 25..55
  has mean 36.458..54.473, within band. Its upper node exceeds 50 at 209 of 491 samples
  and 55 once: 55.238 at 51300 s. This warrants review but is not evidence that an
  established55-degC hard network safety limit was violated.
- HNHT mean 47.264..68.289 lies outside its 60..70 SOC band at 195 samples. Its
  heating target 56 is itself below the model-band lower bound 60. VSI mean
  58.195..70.717 leaves its 60..70 band at 31 samples; HVFA mean 29.610..35.920 stays
  in 25..40. These are existing configuration/model-band concerns, not retuning authority.
- HP1's implemented cool-inlet limit is 323.15 K/50 degC and hot-inlet limit 353.15 K/
  80 degC, both with 273.15-K lower limits. Saved T1 exceeds its upper bound twice:
  50.033552 degC at 52200, 50.035706 at 55980. At both samples the condition-check
  internal setpoint and electrical power are 0; physical ON status remains 1 while
  operating point decays, consistent with the recorded 120-s rise time. T2 stays
  299.478..336.017 K, within its implemented bounds. This is an observed local
  interlock excursion/response, not an unexplained FMU activation failure.
  The HP1 source comment explicitly notes a different datasheet value: model
  limits must not be presented as independently verified manufacturer limits.
- HNHT evaluation targets 70/55 and operator targets 66/56 are distinct conventions;
  HNLT operator targets 37/43 are not hard bounds. Existing `absolute_temperature_error`
  is HNHT undersupply-only, so zero does not certify HNLT quality or absence of
  overtemperature. Its backfilled initial row is not an independent measurement.

**Operating-quality compliance: UNDETERMINED.** No accepted network safety/evaluation
envelope has been established for this benchmark. No applicable limit is silently
invented, relaxed or converted into a tuning change.

## Reproducible output and console reporting

New read-only entrypoint, from EFTSO root:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_analysis --run-dir eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261020T153438_219980Z_69fc3871
```

Final analysis directory inside that run:
`analysis_20261020T183907_585610Z_605d68cb/` (git-ignored).
It contains `analysis.json`, `temperature_statistics.csv`, `physical_wide_window.csv`,
`applied_join_inputs.csv`, `join_forecasts.csv`, and seven diagnostic PNGs:
`hnht_full`, `hnlt_full`, `networks_join`, `networks_boundary_20min`,
`inputs_and_modes_join`, `actions_join`, `persistence_and_applied_loads_join`.
Plots label physical elapsed hours and the source-day boundary. Input/action
steps retain zero-order holds; forecast segments retain actual 900-s targets.
No smoothing, interpolation of new samples, source editing or rerun is performed.
Earlier analysis exports remain untouched. CSV wide states retain original units;
temperature statistics explicitly use degC and180-s differences in K.

The smoke CLI now defaults to a compact status/identity/execution/steps/duration/
wall-time/reset/initialization/result-path summary, plus blockers/warnings and
termination reason where present. `--verbose-json` restores complete stdout JSON;
full existing execution JSON remains persisted. The actual S1 boundary **dry-run**
command was tested after the change: READY, 0 executed steps, 490-step prepared
budget, no result directory. No new physical execution was used to test reporting.

## Full-week readiness: BLOCKED

VERIFIED STATIC: replay input manager supports 3360 real 180-s ticks plus an
observation-only terminal hold; history supports 604800 s and six consumers.
Expected physical endpoint 604800, final action 604620, 3361 logged states.
The completed boundary run has 5.722 MB of original artifacts; analysis frames
occupy 3.086 MB. Original-process peak RSS was **not measured**. Full-week trace/
ledger memory and performance remain unverified, even though linear trace growth
is plausibly manageable. History concatenation and retained market records must
be accounted for; 35.21 s is not a guaranteed week-runtime extrapolation.

Required changes/decisions before a separately approved full-week run:

1. Provide a dedicated, explicitly gated 604800-s Persistence executor using the
   validated causal hook/raw-step lifecycle. Current smoke budgets are deliberately
   only 1800/88200; `replay_evaluate` prepares 168 h but is execution-disabled and
   still declares future-informed B0. Do not silently relabel it causal.
2. Approve and test a product-tail policy covering bids, quantities, prices,
   commitments and final settlement. **Concrete inferred failure:** at 597600 s
   (hour 166), a 3600-s product with 7200-s lead targets [604800,608400), outside the
   archive. DynamicObject returns an empty price window and the unchanged heating
   ConverterAgent raises ValueError. At 601200 the same lead targets [608400,612000).
   A Persistence point can be computed without future observations, but this
   does not authorize missing future prices or settlement beyond 168 h. No padding,
   extrapolation or automatic product truncation is implemented here.
3. Establish applicable thermal operating/evaluation criteria and review HNLT
   over-target operation, HP interlock excursions and the existing HNHT SOC/target
   tension. Numerical completion alone cannot approve operating quality.
4. Obtain separate physical-execution approval. Remaining five source-day joins,
   seven-day physical behavior and full-week market settlement are NOT VERIFIED.

## Tests, preservation and changed files

399 selected relevant offline regressions passed, 0 failed/skipped; final focused
rerun 45 passed after metadata/plot refinements. Coverage includes saved-result
identification/missing files, clock/window/units, no FMU execution, immutable
artifacts, plot exports, compact and verbose reporting, full blocked receipts,
unchanged evaluator defaults, replay/builders/ambient correction and MBC/accounting.
Full-suite physical/training tests were not selected. Ruff/format/diff checks pass.

This task adds `replay_analysis.py`, `replay_analysis_plots.py`,
`test_replay_analysis.py` and this report. It changes only smoke console reporting,
corresponding JSON-mode tests in `test_coupled_replay_smoke.py` /
`test_replay_boundary.py`, and a dated follow-up link in the earlier boundary note.
Earlier uncommitted runtime/startup/boundary work is preserved. Scientific source,
generated inputs, frozen design, FMU/Modelica, boiler configuration, controllers,
accounting, live configuration and parent gitlink are unchanged. Final before/after
hashes match for all 195 protected files, including all 67 pre-existing result
artifacts; new analysis directories are additional outputs only. The parent pin
remains `6ffe5f3`, the index is unstaged and HEAD is still `daf2a55`. No commit/push.

**VERIFIED: continuous numerical boundary execution and causal demand history.
NOT VERIFIED: acceptable thermal operating quality or a legitimate full-week
product lifecycle. FIRST 168-HOUR PERSISTENCE BENCHMARK: BLOCKED.**
