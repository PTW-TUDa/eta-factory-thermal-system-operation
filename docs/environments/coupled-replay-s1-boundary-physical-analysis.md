# Corrected S1 first-day-boundary replay: offline analysis

Date: 2026-10-22. Recorded/current branch: `feat/paper-scenario-replay-builder`.
Recorded/current HEAD: `54e2c94c0049d3cde0fba9290395c68ac9f4a6e4`.
Scope: existing saved data only; no FMU initialization or execution, training,
regeneration, configuration change or historical evidence modification.

## Decision summary

| Classification | Result | Meaning |
| --- | --- | --- |
| TECHNICAL EXECUTION | PASS | 490 complete transitions, 88200 s, 491 finite states, one initialization/reset, no extra terminal decision. |
| DAY-BOUNDARY CONTINUITY | PASS | Exact February 11 -> September 8 source switch at 86400 s; uninterrupted simulator/lifecycle and market books. Continuity is operational evidence, not a proof about unlogged substep derivatives. |
| MARKET ACCOUNTING | PASS | 97 unique regularly priced periods per network; period 98 pending, not artificially finalized; causal Persistence and declared known-ahead tariff assumption preserved. |
| PHYSICAL PLAUSIBILITY | OPEN | No divergent or impossible absolute temperature, but nominal HNLT band excursions, automatic fallback, repeated HNHT temperature dips and inversion/model-calibration limitations prevent scientific validation. |
| PROVENANCE | PASS | Stored source/FMU/configuration identities match; executable source unchanged since the corrected smoke. Known dependency/build and incomplete native-input-trace limitations remain. |
| Separately authorized 168-hour DIAGNOSTIC run | READY | Reasonable next evidence-gathering step with unchanged settings and intact protection. Not approval to execute, not qualification as a paper reference or forecast benchmark. |

The initial HNLT cooling reverses after roughly 30-40 minutes. The longer-run
issue is instead elevated HNLT temperature and oscillating HNHT delivery.
Most importantly, this is a **hybrid MBC/FMU-automatic trajectory** during a
brief permission withdrawal, not uninterrupted exclusive MBC authority.
No demonstrated numerical, unit, source-join or settlement defect blocks a
longer diagnostic. Publication/comparison readiness remains unestablished.

## 1. Evidence and exact provenance

Run root **R**:

```text
eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/
S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261022T150032_793600Z_9d5ee96d
```

Primary evidence: [physical_smoke.json][run], [episode CSV][episode],
[lifecycle.csv][lifecycle], [applied_inputs.csv][inputs],
[boiler_dispatch.csv][boiler], [bidding_log.csv][bids],
[market_checkpoint.json][checkpoint] and `R/market_terminal_contract.json`.
The `boundary_*.csv` files are convenient slices of the same saved traces,
not independent extra executions. Calculations used the complete traces.

Short Python paths below are relative to
`eta_factory_thermal_system_operation/eta_heating_networks/`; `utils/` paths
are relative to `eta_factory_thermal_system_operation/`. Modelica paths are
relative to `eta_factory_thermal_system_operation/simulation_models/ETAFactoryThemalSupplySystems/`.

- Receipt status PASS, `simulation_executed=true`, 490 decisions at
  0..88020 s, 88200 simulated seconds. Episode shape: **491 x 171**.
- All saved numerical states and decisions are finite. All **7840** action
  values equal the corresponding subsequent episode command values exactly.
  Physical status/selected-command diagnostics, not action columns alone,
  establish device response.
- Lifecycle rows are exactly 0,180,...,88200; one unchanged simulator identity.
  One `env.reset` and one `_init_simulator`, no intermediate reset. No early
  termination and no additional decision at 88200. Recorded internal wall
  time: **35.6441 s**. No recorded Python warnings or solver-failure message;
  this is not evidence that every internal solver event was logged.
- Simulation only, seed 123, no warm-up, 180-s sampling, one integration
  step/sample. `consider_algorithm_permission=false` prevents the Python
  episode from stopping at a permission withdrawal; it does not bypass the
  FMU's selectors/interlocks. Permission withdrawal actually occurs below.
- Execution source status was dirty only because of temporary generated
  `.eftso-coupled-forecast-rfkzsc7r/`; tracked patch SHA256 is the empty-patch
  digest and untracked source hashes are empty. It is not unidentified code WIP.

Nine identities were independently rehashed against the stored receipt:
dataset, original source, bundle provenance, FMU, config, executor, startup
protocol, market policy and saved effective agents. Important hashes:

| Identity | SHA256 |
| --- | --- |
| ORIGINAL/S1.csv | `59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4` |
| Original historical CSV | `9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048` |
| ORIGINAL/provenance.json | `af1ec49ad72699ec780d17d461c9b2219527970e53b6fe98825152622d1e8100` |
| Legacy eta_heating_networks.fmu | `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84` |
| experiments/mbc/config.json | `78a398fda02bb78ca75a1a94fd95216e9e6b1366c5c552094af2e21623043a5a` |
| replay_smoke_runtime.py | `315b3bd27f9960ef40dd2a42e9eb4e5614ce8439da3235a6a360622d60eb676f` |
| Saved effective_agents_config.json | `8639659748192ca59bbe846a86f06cd7b041f5325c0854311b983413bb44cf7f` |

The effective StateConfig hash is
`b33eadf42af9123d30dc3c94e58449883980c22df48e4538650f0e64c45dd75a`.
Temporary StateConfig/prepared-agent files were hashed but not permanently
saved, so they cannot now be independently rehashed. The saved effective
agents can. `full_source_fingerprint_available=false` explicitly excludes
dependencies/ignored files; Modelica source/build-library identity is not a
reproducible rebuild of the hashed FMU. These limitations also apply to the
prior smoke and are not silently upgraded to stronger provenance.

### Unit boundary

`execution_provenance.units` confirms flag `MAS_LEGACY_UFH_ICTM_X1000=1`,
matching guarded FMU path/hash, **490** runtime assembly calls, and first
effective inputs **-5470.227241516113 W** UFH and
**-39003.72314453125 W** ICTM. These equal the saved initial kW values times
1000 exactly. HP1 first FMI setpoint is **65.0**, Celsius-numeric contract
`verified-legacy-hp1-celsius-numeric-v1`; MBC OFF setpoint is 0.0.

The inspected `environment/eta_heating_networks_sim.py:152-177` scales fresh
parent inputs once, only UFH/ICTM. Their StateConfig multipliers remain 1,
and `ThermalNetworks/HNLT_CN_simple.mo:93-94` connects these inputs directly
to W-valued Q_flow. No additional model gain applies to these two channels.
`replay_execution.py:107-127` counts assembly and enforces the flag at every
call. Isolated tests also verify non-cumulative repeated calls. All 490 raw
input records match 36 common non-hour generated-scenario columns exactly;
16 original physical-input source columns match their mapped historical
timestamps within 1e-12. Thus the inspected conversion path and receipt are
consistent with exactly one conversion, not repeated or double scaling.
**Only the first effective FMI values were saved**: do not claim an independent
native readback series for all 490 transitions.

## 2. Exact source-day boundary and continuity

Applied records 0..479 cover original 2025-02-11 at 3-minute cadence;
records 480..489 cover original 2025-09-08 00:00..00:27 UTC. No intervening
historical day, skipped synthetic control interval or repeated interval exists.
Synthetic calendar starts 2025-01-14; it is not the original source calendar.

| Decision s | Source timestamp UTC | Ambient degC | Production/heating | StaticHeating kW | UFH kW | ICTM kW |
| ---: | --- | ---: | --- | ---: | ---: | ---: |
| 86220 | 2025-02-11 23:57 | 4.320 | 1 / 1 | -1.794707 | -0.538023 | -0.881288 |
| 86400 | 2025-09-08 00:00 | 12.800 | 0 / 1 | -0.345532 | 0 | 0 |
| 86580 | 2025-09-08 00:03 | 12.800 | 0 / 1 | -0.157210 | 0 | -0.159308 |
| 87480 | 2025-09-08 00:18 | 12.640 | 0 / 1 | -0.293530 | 0 | -0.096087 |
| 87660 | 2025-09-08 00:21 | 12.640 | 0 / 1 | -0.467225 | 0 | -0.096362 |
| 88020 | 2025-09-08 00:27 | 12.640 | 0 / 1 | -0.235309 | 0 | -0.219130 |

There is no control/observation sample at **87600**: it is not a multiple of
180. The table brackets it without interpolation. At 88200 there is a final
physical observation but no new applied-input/control record by design.
The +8.48-degC ambient jump and production-mode switch are preserved historical
join discontinuities, not spontaneous FMU state resets.

| Observation s | HNHT upper degC | HNLT mid degC | HEX supply kW | Boiler kW | UFH WMZ kW | ICTM WMZ kW |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 86220 | 69.229790 | 49.362042 | 17.762219 | 22.74714 | 0.538080 | 0.631284 |
| 86400 | 69.257408 | 49.686489 | 17.562736 | 22.36254 | 0.558739 | 0.906527 |
| 86580 | 61.512420 | 50.006790 | 10.579655 | approximately 0 | approximately 0 | -0.084194 |
| 87480 | 56.385855 | 50.293835 | 6.018305 | approximately 0 | approximately 0 | 0.008202 |
| 87660 | 56.866412 | 50.148203 | 6.437811 | approximately 0 | approximately 0 | 0.101391 |
| 88200 | 56.507118 | 50.015030 | 6.199101 | approximately 0 | approximately 0 | 0.205847 |

The physical state at 86400 is the endpoint of the preceding integration;
the decision issued there acts on [86400,86580). Do not equate an interval-start
source record to the next physical endpoint. Existing CSV `hour` is the prior
integration's start clock and is unsuitable for endpoint indexing; lifecycle
provides the independent clock (`replay_smoke_runtime.py:71-166`).

At decision 86400 the boiler is commanded OFF, HEX temperature changes
38->44 degC and OCTM 34->40 degC with the production-mode change. HP remains
MBC OFF. HNHT upper falls **7.745 K** in the next step. This is a substantial
local temperature change, but resembles prior boiler-OFF drops of **3.927-
7.380 K/step**, rather than a return to initial buffer values. HNLT mid
changes only +0.320 K and upper -0.140 K in that step; HVFA temperatures do
not jump. The same simulator/lifecycle persists. This supports continuity
and a dispatch/mixing transient, not a reset, while not proving the exact
substep mechanism or real-world plausibility of that response.

Persistence issued at 86400 uses cutoff **86340**, still February 11 23:59.
Its StaticHeating/UFH/ICTM points are **-1.360372/-0.539797/-0.751894 kW**,
not the new September loads. At 87300 the latest available minute is 87240,
from September 8. There is no new-day Oracle exposure in that transition.
Settlements [85500,86400] and [86400,87300] continue normally; existing books
and all trader archives extend across the boundary without reset.

## 3. Complete thermal trajectory and operating quality

Time of extrema is synthetic elapsed hours, not UTC source time. Ties report
the first occurrence. Temperature table includes every recorded passive/active
storage temperature; rows use their standard episode column prefixes
`HNHT_localState`, `HNLT_localState`,
`HNHT_VSIStorageSystem_VSIStorage_localState`, and
`HNLT_HVFASystem_localStorageState`, suffix `_f{Lower,Mid,Upper}Temperature`.

| Temperature, degC | Initial | Minimum @ h | Maximum @ h | Final |
| --- | ---: | --- | --- | ---: |
| HNHT lower | 50.000 | 46.851 @ 0.05 | 61.993 @ 4.05 | 54.076 |
| HNHT mid | 55.000 | 54.099 @ 24.50 | 68.679 @ 4.10 | 54.099 |
| HNHT upper | 60.000 | 47.042 @ 0.05 | 73.015 @ 4.45 | 56.507 |
| VSI lower | 53.800 | 51.375 @ 0.10 | 66.529 @ 5.15 | 62.660 |
| VSI mid | 55.000 | 54.988 @ 0.15 | 67.884 @ 5.15 | 66.054 |
| VSI upper | 65.000 | 64.926 @ 0.75 | 72.647 @ 5.00 | 70.628 |
| HNLT lower | 37.000 | 27.217 @ 0.45 | 53.056 @ 15.55 | 49.982 |
| HNLT mid | 40.000 | 27.647 @ 0.55 | 52.572 @ 16.15 | 50.015 |
| HNLT upper | 43.000 | 31.208 @ 0.60 | 54.756 @ 16.00 | 50.970 |
| HVFA lower | 25.000 | 25.000 @ 0.00 | 33.537 @ 16.30 | 33.537 |
| HVFA mid | 30.000 | 29.249 @ 1.65 | 33.797 @ 16.30 | 33.797 |
| HVFA upper | 35.000 | 28.470 @ 1.00 | 35.000 @ 0.00 | 34.182 |
| HP cold controller | 22.938 | 22.938 @ 0.00 | 49.589 @ 18.30 | 49.099 |
| HP hot controller | 20.000 | 20.000 @ 0.00 | 63.442 @ 3.95 | 56.452 |
| HP condition T1, converted K->degC | 20.000 | 20.000 @ 0.00 | 49.629 @ 16.30 | 48.833 |
| HP condition T2, converted K->degC | 26.328 | 26.328 @ 0.00 | 62.567 @ 5.25 | 57.404 |
| Boiler return, converted K->degC | 38.906 | 38.906 @ 0.00 | 61.993 @ 4.05 | 59.558 |
| Boiler feed, converted K->degC | 39.219 | 39.219 @ 0.00 | 73.907 @ 1.50 | 64.557 |

| Measured power, kW | Initial | Minimum @ h | Maximum @ h | Final |
| --- | ---: | --- | --- | ---: |
| HNHT consumer WMZxxx | 0 | -0.360 @ 24.05 | 2.509 @ 15.50 | 0.195 |
| CHP1 WMZ32x | 0 | -0.089 @ 0.05 | 12.662 @ 0.65 | approximately 0 |
| CHP2 WMZ32x | approximately 0 | -0.000418 @ 6.30 | 16.335 @ 5.10 | approximately 0 |
| Boiler WMZ331 | approximately 0 | -0.000130 @ 5.95 | 28.717 @ 22.80 | approximately 0 |
| VSI WMZ305, signed | 0 | -12.597 @ 0.05 | 26.291 @ 1.50 | approximately 0 |
| HEX WMZ215 | 0 | 0 @ 0.00 | 37.194 @ 4.95 | 6.199 |
| HP hot WMZ342 | approximately 0 | -0.674 @ 4.10 | 21.135 @ 0.15 | approximately 0 |
| HNLT producer WMZxxx, signed | 0 | -7.198 @ 15.85 | 0.016 @ 18.75 | approximately 0 |
| OCTM WMZ235 | 0 | -4.338 @ 16.15 | 10.188 @ 15.85 | 6.963 |
| HVFA WMZ7x0, storage side | 0 | -0.989 @ 0.45 | 33.266 @ 16.15 | approximately 0 |
| HVFA WMZx05, network side | 0 | -0.981 @ 0.45 | 33.366 @ 16.15 | approximately 0 |
| ICTM WMZxxx | 0 | -0.084 @ 24.05 | 39.058 @ 0.10 | 0.206 |
| UFH WMZxxx | 0 | approximately 0 @ 24.05 | 10.315 @ 2.20 | approximately 0 |
| HP electricity | 0 | 0 @ 0.00 | 8.961 @ 0.10 | 0 |
| Boiler gas input | 0 | 0 @ 0.00 | 26.000 @ 0.40 | 0 |

Small negative signals are retained, not abs()-corrected. The OCTM -4.338-kW
event at 16.15 h is material and coincides with the authority/fallback event;
it must not be reported as positive heat rejection. Its volume flow remains
positive at 2.770199 m3/h, ambient 7.2 degC; it is **not explained by a recorded
flow reversal**. The following sample is +3.864 kW. Its temperature-difference/
internal-storage mechanism cannot be isolated without the unrecorded OCTM
feed/return and secondary-circuit temperatures. Retain it as an unresolved
transient measurement/model-boundary question, not a confirmed physics defect.
Negative HNLT producer
meter values are consistent with its positive imposed CMS/Compressor heat
injection: `ThermalNetworks/HNLT.mo:289-293` adds the signed loads into the
ideal-consumer Q_flow. Their respective imposed energies are **+2.618556 /
+20.637945 kWh** versus signed producer WMZ **-23.161217 kWh**. These are
different measurement orientations, not three additional separate sources.

### Evolution, final six hours and limitations

HNLT cooling reaches lower/mid/upper minima at **27/33/36 minutes** and then
recovers; it does not continue toward freezing or divergence. The mid sensor
is 30.193 degC at hour 1, 35.394 at hour 6, 41.000 at hour 12, and 49.669 at
hour 18. The subsequent issue is high temperature, not sustained heat deficit.
This resolves the smoke's cooling-continuation question, not its exact energy
balance. The initial 1-m3, seven-segment buffer interpretation remains as in
the [prior plausibility review](coupled-replay-s1-physical-plausibility.md).

Final-six-hour snapshot ranges use [18.5,24.5] h, including its initial anchor;
energy/runtime proxies use only the subsequent right endpoints.

| Store | Lower range, degC | Mid range, degC | Upper range, degC | Interpretation |
| --- | --- | --- | --- | --- |
| HNHT buffer | 52.207-60.762 | 54.099-58.132 | 55.315-69.489 | Repeated upper-temperature sawtooth; not a settled operating point. |
| HNLT buffer | 47.812-51.772 | 48.015-51.427 | 49.576-53.238 | Bounded elevated temperature; no continuing initial cooling. |
| VSI | 62.660-63.192 | 66.054-66.618 | 70.628-71.235 | Slow evolution after circulation is switched off. |
| HVFA | 33.537 constant | 33.797 constant | 34.182 constant | Store/pumps off after 16.30 h, not a reset/frozen complete FMU. |

In that final window HP/CHP1/CHP2 and VSI heat transfer are effectively zero;
HEX remains 5.372-18.861 kW, OCTM 6.208-9.917 kW, boiler 0-28.717 kW,
UFH approximately 0-9.837 kW and ICTM -0.084-9.220 kW. HVFA heat transfer
is effectively zero. HNHT consumer and signed HNLT producer ranges are
-0.360..1.758 and -6.697..0.016 kW. At the source boundary their behavior is
tabulated above.

Stratification violations here mean any lower>mid or mid>upper by >1e-6 K,
not a newly imposed safety constraint. Duration is a 3-minute sample-count
proxy, not an exact switching time or proof of convective instability.

| Store | Inverted samples | Maximum inversion, K @ s | Longest sampled run | Final-six-hour inverted samples (excluding anchor) |
| --- | ---: | --- | ---: | ---: |
| HNHT buffer | 257 | 7.991 @ 180 | 153 min | 89 |
| HNLT buffer | 317 | 2.200 @ 50580 | 153 min | 61 |
| VSI | 0 | none | 0 | 0 |
| HVFA | 46 | 2.480 @ 2880 | 105 min | 0 |

The maximum HVFA inversion is larger than at 30 minutes but resolves; passive
buffer inversions recur, rather than growing without bound. Mixing, sensor
location and the external library model require further physical validation.
Do not interpret the three sensors as seven measured segment temperatures.

### Temperature bands and supply quality

`Strategies/Strategy/Methods/SetTemperatures.mo:7-26` declares **mode-dependent**
FMU nominal bands: HNHT 45-85 / 40-85 degC and HNLT 10-50 / 25-55 degC
in production / building mode. These differ from agent pricing targets and
are fed into hysteretic RangeCheck logic; they are not instantaneous abort
bounds on all sensors. CSV low/high metadata and empty abort fields are not
unit-consistent physical protection certificates.

HNHT mid stays inside its nominal mode-dependent band. HNLT mid exceeds
production 50 degC for **106 samples, approximately 5.30 h**, maximum excess
**2.572 K**. Sample spans are 52560-58320 s, 63360-63900 s, and 65160-77400 s;
their sample-count durations are 99/12/207 minutes. It is never below its
applicable lower band. These are nominal-band excursions, not evidence that
the hysteretic safety selector was bypassed.

HNHT upper is below its mode-dependent 70/55-degC delivery target at 461 of
490 endpoints, approximately **23.05 h**. The existing heating-error semantics
are one-sided `max(target-T,0)`, not symmetric absolute error
(`utils/evaluation_utils/metrics.py:213-225`). Recomputed endpoint mean error
is **5.311526 K**, RMS **6.760912 K**. Final error is 0 because 56.507>55;
it does not mean exact target matching. Initial CSV error is backfilled from
the first step, as explained in the prior smoke review; it is not a true reset
measurement. These delivery deficits and oscillations preclude claiming
acceptable thermal control merely from a completed episode.

## 4. HP1 operation and explicit fallback episode

At sampled endpoints HP1 is physically ON for a right-endpoint proxy of
**5.65 h** in three bursts: endpoint-supported intervals (0,14580],
(18900,23760], and (57960,58860] s. MBC ON commands occupy **5.25 h**.
The difference includes local shutdown dynamics and automatic fallback;
status is not inferred from the MBC command alone. On/off transitions total
six including initial start. Actual transitions can lie within sampling steps.

HP ON commands are 65.0, OFF 0.0, and nested selected/control setpoints follow
the Celsius-numeric contract. During ordinary algorithm selection the hot
controller rises from 20 degC to a maximum 63.442; after shutdown its reading
is not proof of active heat delivery. Source/cold and hot/sink condition-check
limits are 273.15-323.15 K and 273.15-353.15 K. Recorded inlet values remain
within both: T1 max **322.779283 K**, only **0.370717 K** below its upper limit;
T2 max 335.716904 K. No sampled inlet-limit violation is observed. The T1
reading becomes constant with effectively zero source flow in the last six
hours, so it is not an independent live measurement of the circulating HNLT
buffer temperature. Source/sink and controller sensors are different locations.
Final-six-hour cold/hot controller readings span 48.546-49.547 /
56.405-56.452 degC despite negligible HP thermal/electric output. Boiler
feed/return diagnostic ranges in that window are 63.732-73.818 /
52.301-60.762 degC. In OFF periods branch temperatures need not equal the
passive buffer sensors: no-flow/local thermal state is not delivered heat.

The critical authority sequence is saved, not hypothetical:

| Endpoint s | HNLT mid degC | HNLT/HP algorithm permission | MBC HP ON | HP selected ON | HP physical ON | MBC HEX ON / physical HEX ON |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 57960 | 52.375 | 1 | 0 | 0 | 0 | 1 / 1 |
| 58140 | 52.572 | 0 | 0 | 1 | 1 | 1 / 0 |
| 58320 | 50.587 | 0 | 0 | 1 | 1 | 1 / 0 |
| 58500 | 47.738 | 0 | 0 | 1 | 1 | 1 / 0 |
| 58680 | 46.260 | 1 | 0 | 0 | 1 | 1 / 1 |
| 59040 | 47.186 | 1 | 0 | 0 | 0 | 1 / 1 |

Three permission-OFF samples correspond to approximately nine minutes, not an
exact continuous-duration measurement. HNHT permission remains 1. Activation
entries remain separate from permission. The source explicitly drives both
coupled systems' permission by the AND of the two network permissions
(`ThermalNetworks/HNHT_HNLT.mo:86-92`). The HNLT/linkage RangeChecks use HNLT
mid temperature and restoration difference 5 K (`ControlHnlt.mo:27-33`,
`ControlHnhtHnltLinkage.mo:17-24`; matching XML parameter present). This explains
the observed switch to the automatic path; the exact internal hysteresis event
times are not logged. HVFA also switches to ON/loading during the withdrawal,
then OFF after recovery. The FMU is not obeying MBC OFF exclusively then.

Sampled hot-side energy is **61.308774 kWh**, compressor electricity
**27.073715 kWh**, ratio **2.2645**. Among physical-ON samples with P_el>0.1 kW,
instantaneous hot-meter/electricity ratios range **0.509-6.272**; minima occur
at startup/fallback start and maximum at 23760 s during shutdown dynamics.
They are not verified steady-state device COPs. Thermal meter WMZ342 is on
the HNHT hot-side system boundary, compressor P_el excludes external pumps,
and internal water/metal energy is not recorded. No independent cold-side
heat meter is saved. Do not claim conservation by setting source heat equal
to hot heat minus electricity, or clipping negative transient differences.

## 5. Boiler dispatch and switching

All **490** decisions have detailed `boiler_dispatch.csv` records. Counts and
durations below describe commanded step intervals, each exactly 180 s:

| Status / reason | Steps | Duration | Observation |
| --- | ---: | ---: | --- |
| fallback / reverse_zero_or_low_flow | 20 | 1.00 h | Always the first command of an ON burst. |
| lower_bound_clipped | 344 | 17.20 h | Production inverse below the existing 74-degC floor. |
| upper_bound_clipped | 0 | 0 | No upper-bound saturation. |
| normal | 1 | 0.05 h | t=5220 s; 74.101915 degC before action serialization. |
| off | 125 | 6.25 h | Boiler action OFF; no active inverse request. |

Fallback times are 0,22500,51300,53100,54900,56700,58500,60300,62100,63900,
66600,68400,70200,72000,73800,75600,77400,79200,81900,84600 s. All twenty
are isolated and coincide with the twenty ON-burst starts. Their measured
flow is **-1.90e-5 to 5.93e-31 m3/h**, below the existing 0.01-m3/h cutoff;
these are stopped-flow/very small reverse residuals, not sustained reverse
circulation under normal firing. No invalid-temperature/nonfinite-input
fallback is recorded. Valid clipped flow is 1.344-1.480 m3/h.

The unchanged mapping is `T_return + 3600*P_request/(4180*V_m3_h)`, clipped
to the current 59/74-degC building/production baseline and 82-degC ceiling
(`heating_network_utils/boiler_dispatch.py:33-84`). All active decisions are
production-mode; 364 active commands use fallback/floor 74 and one uses
74.101915 (normal float32 action serialization applies). There is no active
building-mode boiler command after the source-day switch. The existing
[quantity-temperature contract](coupled-mbc-quantity-sensitive-boiler.md)
already documents these limitations; the mapping was not changed.

Boiler physical ON matches all 365 ON command intervals at their subsequent
endpoints; 125 OFF intervals are also consistent. Forty sampled physical
status changes correspond to twenty ON bursts. After about 14 h many bursts
last 15 minutes, separated by market-step OFF intervals. HNHT upper drops
typically 4-7 K in the first post-OFF step, including the boundary event.
This is a repeated dispatch/mixing pattern, not an isolated join failure or
an unexplained numerical oscillation. Its physical/model fidelity and supply
quality remain open; correlation alone is not a counterfactual mechanism test.

| Quantity over 24.5 h | Value |
| --- | ---: |
| Allocated-power requests integrated over decisions | 385.694714 kWh |
| WMZ331 right-endpoint net delivered heat | 433.444474 kWh |
| Difference delivered minus requested | +47.749761 kWh |
| Boiler gas-input energy | 456.558020 kWh |
| Mean absolute endpoint power mismatch | 2.669676 kW |
| Maximum absolute endpoint power mismatch | 13.682407 kW |
| Intervals with absolute mismatch >5 kW | 105 / 490 |

Requests reach 25.083 kW; measured heat reaches 28.717 kW briefly although
gas power is capped at 26 kW. Thermal storage/transients and differing meter
locations mean this instantaneous comparison alone is not impossible
efficiency. Integrated heat remains below integrated gas. It is not a closed
device enthalpy balance or proof of validated conversion efficiency.
The final six hours contain 10 fallback, 55 lower-clip and 55 OFF decisions.

Conclusion: the documented boiler limitation is acceptable for a further
**diagnostic**, not demonstrated allocation tracking or publication-quality
thermal control. It causes systematic overdelivery and suppresses direct
forecast-to-temperature differentiation while clipped. Console warning
counts were not substituted for these detailed records.

## 6. Market checkpoint, economic trajectory and causality

- Economic horizon is **604800 s**, not 88200. Checkpoint is partial-week;
  no finalization, invented terminal price, cancelled accepted commitment or
  extra terminal control action.
- Each market has exactly **97** unique completed intervals [0,900],...,
  [86400,87300]. All 16 trader archives contain the initial time-0 record plus
  those 97 regularly completed records. Connected non-operator records have
  finite network-specific balancing energies and rates. No duplicate/gap.
- The 98th [87300,88200] period is physically complete but **pending**. Last
  accounted observation is 88020; final observation 88200 is saved separately.
  Do not price it offline or call this a finalized 98-period result.
- The 346 bidding-log rows are all regular `clearing` records; settlement
  data shares the normal 900-s clearing rows. Market/operator/trader state
  continues through midnight; archive continuity was checked for every trader,
  not inferred solely from the summary receipt.
- All **1038** saved consumer forecasts match the last completed historical
  minute (cutoff issue-60), maximum CSV floating-point difference 3.6e-15 kW.
  All **3978** history reads satisfy end<=as_of. The startup is the same
  approved Jan 7-14 pre-cutoff context, not physical warm-up or Oracle padding.
  No future-demand leakage is indicated.
- All **1730** price accesses carry
  `ASSUMED_EXOGENOUS_NOT_HISTORICALLY_VERIFIED`. The acknowledged policy is
  `assumed_exogenous_known_ahead_tariff_v1`, no publication timestamps. This
  remains an explicit assumption, not a historically verified causal tariff
  publication record. Endogenous clearing/balancing prices are not exposed
  as advance forecast observations.

Completed-period quantities below cover **24.25 h**, not the unfinalized
last 15 minutes. BUY/SELL include system operators; balancing follows the
existing log's non-operator quantities (operators have no corresponding
balancing entries). Positive/negative signs retain repository settlement
semantics, not heat-direction labels. Gross is the sum of absolute component/
period imbalances, not the absolute net.

| Network | Cleared BUY kWh | Cleared SELL kWh | Balancing + kWh | Balancing - kWh | Gross kWh | Signed net kWh |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| HNHT | 774.638 | 774.638 | 695.393 | -274.430 | 969.823 | 420.962 |
| HNLT | 2621.830 | 2621.830 | 1418.376 | -2264.180 | 3682.556 | -845.804 |

The high gross balancing is not evidence of duplicated settlements or a
closed physical energy residual. Structural components dominate: HNLT HVFA
signed/gross **+1174.422/1174.422 kWh**, OCTM **-2081.020/2081.020 kWh**;
HNHT HEX **+496.713/496.713 kWh**, VSI **-213.715/215.057 kWh**, HP
**+153.058/157.741 kWh**. Existing capacity bids, storage temperature proxies,
off-state/automatic dispatch and accepted future positions can differ greatly
from physical delivery. Their economics must not be attributed solely to
consumer forecast error. This audit verifies archive/price continuity, not
the desirability of that strategy or optimal economics.

## 7. Measurement boundaries and comparison to the corrected smoke

Thermal/electric readings in the episode are sampled **kW**, not cumulative
kWh; sampled integrations exclude row 0 and use `sum(P[1:])*180/3600`.
Applied scenario loads are signed injection (negative consumption) and use
interval-start ZOH. WMZ withdrawal measurements can be positive even where
the imposed load is negative. These are alternative descriptions, not additive
loads. HEX WMZ215 measures HNLT-side transfer from HNHT; HP WMZ342 measures
HNHT-side hot output; OCTM positive WMZ is HNLT withdrawal; HVFA x05/7x0 are
the network/storage sides of one heat exchanger. Do not sum both HVFA meters,
count HEX twice across combined networks, or count HP hot output as HNLT input.
See the [existing measurement audit](mbc-physical-energy-accounting.md) and
the prior smoke review for source connections and unit caveats.

Selected measured right-endpoint energies: HEX 498.305256, OCTM signed
178.842161, UFH 77.713626, ICTM 90.718685, HVFA network meter signed
123.626100, CHP1 52.413938 and CHP2 90.446948 kWh. Imposed UFH/ICTM energies
are -77.660532/-90.654688 kWh, showing close aggregate magnitude at the
different boundaries, not an exact first-law proof. Missing seven-segment
enthalpies, pipe/device thermal storage, independent HP source heat and
complete losses prevent a closed thermal energy balance. HVFA physical
volume remains 25 m3 versus its approximately 7-m3 agent capacity proxy.

The prior corrected smoke is
`S1_ORIGINAL_20261022T130310_600638Z_28e83f11` under the same result root.
Comparison was performed, not inferred from commit labels:

| Prefix comparison | Result |
| --- | --- |
| First 11 episode rows, all 171 columns | Exact numerical equality; maximum difference 0.0. |
| Ten decision vectors, all 16 actions | Exact equality. |
| First ten applied-input and boiler rows | Exact equality. |
| Initial physical state and effective FMU parameters | Exact equality. |
| First 90 history-access, 50 price-access and five eligibility rows | Exact equality. |
| First ten bidding-log rows | Exact values including NaNs; inferred pandas int/float column dtypes differ only because the longer file contains fractional later values. |
| Dataset/FMU/config/startup/market/effective StateConfig/prepared and effective agent hashes | Identical. |
| Runtime versions and initialization settings | Identical except intended episode duration 1800->88200 s. |
| Executable source | `git show 54e2c94` changes only the prior analysis document relative to 05fba4e; executor hashes match. |

No non-reproducible prefix discrepancy was found. There is no evidence of
reverting the corrected 65.0-degC HP contract or changing load scaling.

## 8. Remaining uncertainty and next-run recommendation

The boundary test meets the technical, source-mapping, causal-history and
intermediate-settlement objectives. Long-run behavior is bounded in these
24.5 hours, with no sampled HP inlet-limit breach or impossible absolute
temperature. Remaining scientific concerns are substantive:

- HNLT nominal high-band excursions and an observed automatic fallback must
  remain part of the reported controller boundary. Do not call this exclusive
  MBC control during the nine-minute permission withdrawal.
- Repeated HNHT undersupply/sawtooth response, boiler floor saturation and
  overdelivery are not resolved by numerical completion or unchanged KPI code.
- Recurrent passive-buffer inversions and the physical HVFA/agent-proxy
  capacity mismatch remain model/abstraction limitations, not corrected here.
- HP source-inlet margin became small; its later no-flow sensor plateau
  does not certify future operating margin for the remaining six source days.
- Gross structural balancing is large; consumer-only comparisons must remain
  separated from structural and automatic-dispatch effects.
- Thermal balance, external library/build identity and per-step native FMI
  readbacks remain incompletely observed. No closed balance is asserted.

**READY for a separately authorized 168-hour DIAGNOSTIC run.** The purpose
would be to expose the remaining six joins, temperature/permission margins,
control transitions and final-week settlement under the unchanged frozen
design. This is a readiness recommendation, not an execution instruction.
Do not disable protection, tune away these findings, regenerate inputs or
interpret a future numerical PASS as publication validation. Paper-reference
and forecast-comparison suitability require separate assessment of the
complete physical/economic results and the limitations above.

## 9. Offline checks and preservation

In-memory pandas/NumPy assertions verified lifecycle, all action values, finite
states, input/source mapping, all saved forecast points, settlement uniqueness,
all trader archive/rate completeness and nine artifact/source hashes. No new
analysis code or generated result artifacts were saved.

Existing isolated offline regressions:

```powershell
..\..\.venv\Scripts\python.exe -B -m pytest eta_factory_thermal_system_operation/tests/test_coupled_boiler_dispatch.py eta_factory_thermal_system_operation/tests/test_heating_networks_legacy_unit_adapter.py -q -p no:cacheprovider -k "not optional and not gate and not trace and not resume and not wrong_fmu_path"
```

Result: **67 passed, 10 deselected**, no failures. These selected tests use
pure logic/mocked adapters, with native FMU initialization/stepping forbidden
by the adapter fixture. No full suite or physical test was run. Ruff check
and formatter check, both `--no-cache`, passed for `replay_boundary.py`,
`replay_checkpoint.py`, `replay_history.py`, and `replay_smoke_runtime.py`.

Only this document was added. Final preservation checks compare content
receipts for all **547 tracked files, 2403 coupled result files, 42 data
files, 90 Modelica files and 24 files in this run**, including the old smoke
and historical reports in the broader receipts. Existing content is unchanged.
No commit, push, merge, branch change, staging or parent gitlink update.

[run]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261022T150032_793600Z_9d5ee96d/physical_smoke.json
[episode]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261022T150032_793600Z_9d5ee96d/smoke_000-01_episode.csv
[lifecycle]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261022T150032_793600Z_9d5ee96d/lifecycle.csv
[inputs]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261022T150032_793600Z_9d5ee96d/applied_inputs.csv
[boiler]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261022T150032_793600Z_9d5ee96d/boiler_dispatch.csv
[bids]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261022T150032_793600Z_9d5ee96d/bidding_log.csv
[checkpoint]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261022T150032_793600Z_9d5ee96d/market_checkpoint.json
