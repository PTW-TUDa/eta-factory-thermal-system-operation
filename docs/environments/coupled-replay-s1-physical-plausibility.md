# Corrected S1 physical smoke: offline plausibility review

Review date: 2026-10-22. Branch: `feat/paper-scenario-replay-builder`.
Recorded and inspected HEAD: `05fba4e3d2317a703e241d8dae431d5ec64a2665`.
Only saved observations, configuration/source inspection and offline calculations
were used. No FMU was initialized, stepped or regenerated during this review.

## Executive assessment

| Gate | Assessment | Evidence and scope |
| --- | --- | --- |
| Technical execution | PASS | 10 complete transitions, 1800 s, 11 finite states, one initialization/reset, no recorded Python warnings or early termination. |
| Unit-interface validation | PASS | Verified legacy FMU identity; UFH/ICTM x1000 active at runtime; HP1 numeric setpoint 65.0 selected internally. This is not a blanket certification of all descriptive interface metadata. |
| Physical plausibility | OPEN | Cooling magnitude is energetically plausible, HP/HEX/boiler physically respond. A closed energy balance and satisfactory thermal service are not established; stratification inversions remain a model-validation question. |
| Boiler mapping | ACCEPTABLE | Matches the existing, explicitly selected `quantity_temperature` contract: one low-flow fallback and nine production-floor clips. Not an energy-tracking controller or proof of acceptable dispatch quality. |
| Provenance | PASS | Saved code/data/FMU/configuration identities are consistent and independently matched. Dependency/build provenance is limited as explicitly declared below. |
| Recommendation for 24.5-hour boundary execution | READY | For a separately authorized **diagnostic** 88200-s execution, not an approved paper reference or an instruction to execute. Retain the existing configuration and inspect recovery, limits and boundary continuity. |

Successful execution does not establish scientific validity. This 30-minute
cold-start smoke must not replace a validated reference experiment. No new
physical execution is part of this review.

## Evidence, provenance and time alignment

The run directory, denoted **R** below, is:

```text
eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/
S1_ORIGINAL_20261022T130310_600638Z_28e83f11
```

Primary evidence is [physical_smoke.json][run],
[smoke_000-01_episode.csv][episode], [lifecycle.csv][lifecycle],
[applied_inputs.csv][inputs], [boiler_dispatch.csv][boiler-log],
[bidding_log.csv][bids] and [market_checkpoint.json][checkpoint].
Short Python source paths below are relative to
`eta_factory_thermal_system_operation/eta_heating_networks/`, except explicit
`utils/` paths, which are relative to `eta_factory_thermal_system_operation/`.
Modelica paths are relative to
`eta_factory_thermal_system_operation/simulation_models/ETAFactoryThemalSupplySystems/`:
`HeatPump1System.mo` and `HeatExchanger1System.mo` are in
`Systems/HNHT_HNLT/`, `HVFAStorageSystem.mo` in `Systems/HNLT/`, and
`VSIStorageSystem.mo` in `Systems/HNHT/`. The inspected XML is
`eta_heating_networks/environment/eta_heating_networks.fmu!/modelDescription.xml`
under `eta_factory_thermal_system_operation/`.
In the episode, CSV line 1 is the header, line 2 the reset observation and
lines 3-12 the ten physical endpoints. Lifecycle time, not `hour`, timestamps
these endpoints at 0, 180, ..., 1800 s. All 171 columns of all 11 exported
rows are finite; runtime checks also checked state/action finiteness before
the CSV's postprocessing. All 16 command channels at the ten subsequent
endpoints equal the corresponding saved decision vectors exactly.

- Seed 123, no warm-up, 180-s sampling, one integration step per sample,
  simulation environment `HeatingNetworks`, no live environment.
- `environment_reset_calls = simulator_initialization_calls = 1`;
  simulator identity `2359642318032` is constant across all 11 lifecycle rows.
  `terminate_step` is false throughout. Completion time was 5.3746051 s.
- The executor logs a completed local FMI simulation, not merely a dry-run
  configuration. The small runtime logs contain no recorded solver failure;
  zero Python warnings is not a statement about every unlogged solver event.
- Original observations start on **2025-02-11 00:00 UTC**. The synthetic
  scenario clock starts at **2025-01-14 00:00 UTC**. These are intentionally
  different. The archived `hour` input starts at 1.0 (Berlin local time);
  the actual time-of-day input is synthetic UTC, beginning at 0.0.
- The episode's `hour` values are `0, 0, 0.05, ..., 0.45`: simulation writes
  the interval-start clock, not the endpoint clock. Do not use it as the
  observation timestamp. See `eta_heating_networks_sim.py:180`.
- The reset raw state has no `absolute_temperature_error`. CSV export uses
  `bfill()` (`eta_heating_networks_sim.py:386`), so its initial 22.957878 K
  is copied from the first endpoint. The true initial HNHT upper temperature
  is 60.0 degC; with the production target 70 degC, initial error is **10 K**.
  The initial action columns are likewise not evidence of native pre-step
  action readbacks. Raw initial states and physical status distinguish this.

The following saved SHA256 identities were independently rehashed successfully:

| Artifact | SHA256 |
| --- | --- |
| Generated ORIGINAL/S1.csv | `59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4` |
| Original historical scenario CSV | `9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048` |
| ORIGINAL/provenance.json | `af1ec49ad72699ec780d17d461c9b2219527970e53b6fe98825152622d1e8100` |
| eta_heating_networks.fmu | `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84` |
| MBC config.json | `78a398fda02bb78ca75a1a94fd95216e9e6b1366c5c552094af2e21623043a5a` |
| replay_smoke_runtime.py | `315b3bd27f9960ef40dd2a42e9eb4e5614ce8439da3235a6a360622d60eb676f` |
| Saved effective_agents_config.json | `8639659748192ca59bbe846a86f06cd7b041f5325c0854311b983413bb44cf7f` |

Startup-policy and market-policy hashes also match their current source files.
The run's `dirty=true` refers only to the generated temporary
`.eftso-coupled-forecast-nn89psr2/` directory. Its tracked patch hash is the
empty-patch SHA256 and no untracked source is recorded. It is not evidence
of an unknown production-code patch. Generated StateConfig/prepared-agent
hashes were recorded separately, but those temporary files are no longer
available for independent byte-for-byte rehashing. Effective agents were saved.
The receipt explicitly declares `full_source_fingerprint_available=false`:
dependencies/ignored files are outside its source fingerprint. FMU XML reports
Dymola 2026x/Cvode, generated `2026-10-07T09:48:11Z`; the inspected repository
Modelica sources are explanatory evidence, not an independently reproduced
build of that binary or a lock of the external thermal library.

## Input scaling and causal market operation

The ten interval-start input rows match 36 common non-`hour` columns of the
generated scenario exactly. UFH, ICTM, StaticHeating, CMH, CMS, Compressor and
ambient temperature also match the original historical timestamps exactly.
The archived values themselves are unchanged, in kW for thermal loads.

`execution_provenance.units` records `MAS_LEGACY_UFH_ICTM_X1000=1`, verified
FMU path/hash, ten runtime assembly calls, and initial effective FMI values
**-5470.227241516113 W** (UFH) and **-39003.72314453125 W** (ICTM).
Only these two inputs receive x1000; other factors remain 1.0. See
`environment/eta_heating_networks_sim.py:152` and
`experiments/mbc/replay_execution.py` for the guarded conversion/runtime trace.
Only the first effective FMI values are persisted; there is no independent
native input readback series for all ten steps. Later assembly follows the
same inspected path and is counted, not fabricated as an additional trace.

All six consumers use `persistence`, `last-completed-60s-v1`, status `ok`.
Thirty saved forecasts retain product duration/lead identity. At issue 0,
the last completed observation is at -60 s; at issue 900, it is at 840 s.
All thirty forecast points reproduce those last completed source observations
to within 3.6e-15 kW (CSV floating-point representation).
All 90 `history_access.csv` intervals satisfy `start < end <= as_of`.
The approved startup context is 10080 minutes from 2025-01-07 to
2025-01-14 exclusive, not adjacent February evaluation values or physical
warm-up. Its final UFH/ICTM values are -8.311086/-21.527760 kW, explaining why
the first forecasts differ from actual initial -5.470227/-39.003723 kW.
`replay_history.py:121-169` reveals completed observations only and rejects
Oracle target access. No future-load leakage is indicated by this evidence.

Five unique product opportunities remain eligible against the **604800-s
economic horizon**, not artificially truncated to this smoke's 1800 s.
Each network has five clearing rows; cleared BUY/SELL totals agree per row.
The rows at t=900 additionally carry the sole completed settlement [0,900]
for each market, with no duplicate interval. The final [900,1800] interval
is physically complete but **pending normal priced settlement**: last
accounted observation 1620, final physical observation 1800 saved separately.
The checkpoint declares no week finalization, invented terminal price, extra
decision or cancelled commitments. It is not a native FMU restart state.
Do not report two financially settled periods or whole-run balancing totals.

Fifty price-access records identify the explicit assumed known-ahead exogenous
tariff policy, `ASSUMED_EXOGENOUS_NOT_HISTORICALLY_VERIFIED`, with no verified
publication timestamps. This is an assumption, not proof of historical tariff
availability. Forecast causality is assessed separately from that assumption.

## Measurement boundaries, units and integration

These are **instantaneous sampled powers**, not interval/cumulative energy.
Power-to-energy calculations below use the repository's right-endpoint rule
`E_kWh = sum(P_endpoint[1:]) * 180 / 3600`; the initialization row adds no
energy. This reproduces sampled evaluation semantics, not the unrecorded
continuous FMU integral. Trapezoidal estimates are shown as sensitivity only.
Archived scenario loads use interval-start zero-order hold when imposed.

The StateConfig has no unit column and many FMU `sensorState.fHeatFlowRate`
aliases have no explicit XML unit. The kW interpretation follows the typed
interface contracts and common HeatMeter implementation, and is cross-checked
against independently typed boiler SI flow/temperatures: at 1800 s,
`4180 * V_m3_s * (T_feed_K - T_return_K) = 24.712062 kW`, compared with
WMZ331 **24.626521 kW**. The 0.35% difference is compatible with differing
water-property approximations (FMU meter cp=4184 J/(kg K)); it is not a factor
1000 discrepancy. Pump powers are scaled W->kW by StateConfig; HP system
electricity is already kW through `HeatPump1System.mo:48-51,114-115`.

| Recorded signal suffix / group | Physical boundary and sign; restrictions |
| --- | --- |
| CHP1/CHP2 WMZ32x, boiler WMZ331 | Positive heat supplied to HNHT; a tiny/brief negative startup reading must not be converted to positive by abs(). |
| HNHT_Consumer WMZxxx | Positive HNHT consumer withdrawal, not another producer. |
| HEX1 WMZ215 | HNLT-side heat addition from HNHT. `HeatExchanger1System.mo` places the meter on side 2; `ThermalNetworks/HNHT_HNLT.mo` connects side 1 to HNHT and side 2 to HNLT. Positive here corresponds to HNHT->HNLT transfer, not two independently measured equal heat flows. |
| HP1 WMZ342 | HNHT hot-side output; `HeatPump1System.mo:63-69` connects the meter between port_a2 and the hot outlet temperature. HNLT side 1 is the heat source. No independent source-side heat meter is recorded. |
| HP1 P_el | CompressionChiller electrical input, positive consumption; not all system pumps. PU242 is separately recorded. Different thermal/electrical boundaries and storage transients limit COP interpretation. |
| UFH/ICTM WMZxxx | Positive hydronic heat withdrawal. Their imposed scenario powers are negative heat extraction, converted kW->W at the legacy FMU boundary. Imposed loads and these heat-meter readings are alternative descriptions, not additive loads. |
| OCTM WMZ235 | Positive withdrawal from HNLT to the outside cooling circuit, not HNLT production. Confirmed by the flow connections in `HNLT.mo:287-288` and agent `physical_heat_flow_direction=withdrawal_positive`. |
| HVFA WMZx05 / WMZ7x0 | Network-side / storage-side of the same HEX5, respectively (`HVFAStorageSystem.mo:66-90`). Signed temperature-difference meters; both are negative in this run. Do not sum them, take abs() as a new load, or infer market BUY/SELL from raw sign. The saved series lacks their individual flow/temperature diagnostics to independently close this bidirectional boundary. The rough check below retains the network-meter magnitude only as a +/- sensitivity. |
| VSI WMZ305 | Signed, mode-dependent storage interface, not an independent generator. Loading flag is 1 throughout operation; the raw heat flow changes from -12.597 kW at 180 s to +20.778 kW at 1800 s. A commanded loading mode does not prove positive charging during startup. No VSI term is added to an HNLT balance. |
| HNLT_Producer WMZxxx | Combined CMS/Compressor physical branch, effectively zero here (roundoff about 1e-22 kW). Their archived loads and CMH are zero. |

Sources: `experiments/mbc/state_variables.csv:49-80`,
`heating_network_utils/mbc_interface.py:228-445`, the saved effective agent
configuration, and [physical-energy accounting](mbc-physical-energy-accounting.md).
The accounting layer uses temperature proxies for stores/operators, not these
WMZ signals. Its HEX equal-side approximation and HP source estimate
`max(E_hot-E_el,0)` are accounting conventions, **not independent thermodynamic
measurements** and not a way to prove energy conservation.

## Complete recorded buffer trajectories

Temperatures below are degC. Time is reconstructed from `lifecycle.csv`.

| Minute | HNHT lower | HNHT mid | HNHT upper | HNLT lower | HNLT mid | HNLT upper |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 50.000 | 55.000 | 60.000 | 37.000 | 40.000 | 43.000 |
| 3 | 46.851 | 55.034 | 47.042 | 33.076 | 38.358 | 38.602 |
| 6 | 48.948 | 55.422 | 53.614 | 31.847 | 35.953 | 37.483 |
| 9 | 50.318 | 55.300 | 58.178 | 30.683 | 33.796 | 36.564 |
| 12 | 51.092 | 54.775 | 60.508 | 30.020 | 32.179 | 35.495 |
| 15 | 51.554 | 54.602 | 61.894 | 29.245 | 31.032 | 34.449 |
| 18 | 51.725 | 55.216 | 62.620 | 28.447 | 30.132 | 33.538 |
| 21 | 51.781 | 56.498 | 62.966 | 27.785 | 29.324 | 32.787 |
| 24 | 51.834 | 58.085 | 63.128 | 27.486 | 28.603 | 32.204 |
| 27 | 51.958 | 59.614 | 63.241 | 27.217 | 28.046 | 31.710 |
| 30 | 52.298 | 60.861 | 63.404 | 27.733 | 27.688 | 31.465 |

HNHT upper drops 12.958 K during the first 180 s, then recovers. Initial
nonstorage HNHT temperature is 45 degC, below the initialized buffer top
60 degC; cold branches and seven-segment stratification make a rapid local
sensor change plausible, but are not a measured energy balance. There is
an upper/mid inversion of 7.991 K at minute 3. The HNHT 70-degC production
target remains unmet at minute 30: upper error 6.596 K.

HNLT lower/mid/upper changes are **-9.267/-12.312/-11.535 K**. Lower temperature
reaches 27.217 degC at minute 27, then rises 0.515 K; mid/upper still decline.
At minute 30, mid is 0.044 K below lower. Therefore neither a fully stable
operating point nor strict monotone stratification has been demonstrated.
All three remain above the HNLT operator's configured 25-degC lower limit;
that model/pricing parameter is not a certified plant protection threshold.

VSI lower/mid/upper change from **53.8/55/65** to
**53.725/56.034/64.949 degC**; the lower minimum is 51.375 at minute 6.
The effective VSI lower initialization parameter is 326.65 K (53.5 degC),
whereas its exported initial lower sensor is 53.8 degC. Retain both values:
the saved artifacts do not establish that this stratified-store sensor must
equal that parameter directly. This 0.3-K initialization/sensor distinction
is not corrected or silently treated as an identical state.
HVFA changes from **25/30/35** to **28.611/31.628/30.386 degC**: strong
redistribution and a final mid/upper inversion of **1.243 K**.
FMU XML identifies passive HNLT `V=1 m3`, `n_Seg=7`, mixing time constant
`bufferStorage4Port_Physical.tau=3600 s`; the active HVFA is **25 m3**, not
the passive buffer. Do not treat its three sensor averages as total stored
enthalpy. Its agent's unchanged 29260-kJ/K proxy represents approximately
7 m3 and is a documented calibration limitation, not the 25-m3 physical mass.

The inversions warrant follow-up model/stratification scrutiny; they do not
by themselves prove a sensor fault or energy creation. No independent seven-
segment state history, buoyancy/mixing equation trace or raw real-plant
temperature measurements are available in this smoke.

## Complete principal power trajectories

All powers in kW. Approximately 1e-67 startup values are printed as zero.

| Minute | HP hot | HP electric | HEX to HNLT | UFH withdrawal | ICTM withdrawal | OCTM withdrawal | Boiler to HNHT |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| 3 | 6.494 | 7.241 | 12.884 | 5.205 | 38.754 | 0.626 | 0.122 |
| 6 | 19.293 | 8.961 | 19.979 | 5.052 | 39.058 | 3.026 | 16.084 |
| 9 | 21.135 | 8.631 | 25.648 | 8.521 | 38.254 | 3.638 | 21.466 |
| 12 | 20.221 | 8.123 | 28.614 | 7.496 | 36.033 | 3.434 | 23.401 |
| 15 | 19.523 | 7.861 | 30.716 | 6.633 | 35.001 | 3.297 | 24.165 |
| 18 | 19.304 | 7.728 | 32.188 | 5.653 | 34.496 | 3.366 | 24.652 |
| 21 | 19.234 | 7.674 | 33.157 | 5.243 | 33.102 | 3.536 | 24.899 |
| 24 | 19.130 | 7.658 | 33.601 | 5.095 | 29.239 | 3.779 | 24.958 |
| 27 | 18.947 | 7.642 | 33.966 | 5.235 | 26.377 | 3.920 | 24.888 |
| 30 | 18.483 | 7.600 | 33.609 | 5.229 | 16.874 | 4.356 | 24.627 |

| Other observed quantity | Observed range / final | Right-endpoint energy, kWh |
| --- | --- | ---: |
| CHP1 heat | -0.089 to 12.576 kW / 12.576 | 4.177321 |
| CHP2 heat | approximately 0 to 16.298 kW / 16.298 | 5.852744 |
| HNHT consumer heat withdrawal | 0 to 1.534 kW / 0.666 | 0.495545 |
| VSI raw heat meter | -12.597 to 20.778 kW / 20.778 | 6.344419 signed |
| HVFA network WMZx05 | -0.981 to 0 kW / -0.078 | -0.303353 signed |
| HVFA storage WMZ7x0 | -0.989 to 0 kW / -0.129 | -0.231019 signed |
| CHP1 electricity | generation, final -6.000 kW | -2.760409 |
| CHP2 electricity | generation, final -8.499 kW | -3.910579 |
| CHP1/CHP2/boiler gas input | final 22.199/30.098/26.000 kW | 10.213512 / 13.848050 / 12.673230 |

All eight controlled device status channels are OFF at reset and ON at every
recorded endpoint thereafter. No sampled cycling is present; intra-step
switching cannot be counted from 180-s samples. Commands are constant across
all ten decisions: HP 65, HEX 38, CHP1/CHP2/boiler 74, OCTM 34 degC; VSI loading
1, HVFA loading 0. Status ON is not proof of full rated power or delivery.
Ambient is about 4 degC, making simultaneous OCTM heat rejection and HP source
withdrawal physically possible, although not evidence of optimal operation.

## HNLT cooling: order of magnitude, not closed balance

For water, assume rho approximately 1000 kg/m3 and cp approximately
4.18 kJ/(kg K), consistent with the repository's capacity approximation:

```text
C_buffer = rho * V * cp / 3600 = 1.161111 kWh/K for V=1 m3
three-sensor mean: 40.000000 -> 28.961768 degC
Delta E_three_sensor_proxy = -11.038232 * C_buffer = -12.816614 kWh
repository upper/lower proxy: 40.000000 -> 29.598549 degC
Delta E_upper_lower_proxy = -12.077241 kWh
```

The second expression follows `SystemOperatorAgent._update_physical_energy`
(`utils/mbc_utils/components/system_operator.py:24-42`); its market-energy sign
is reversed relative to stored-energy change. **Neither is a seven-segment
enthalpy integral.** Only three exported sensors are saved; the four other
segment temperatures, exact mass distribution, boundary enthalpies and heat
loss history are unavailable. Differences between proxies are not residuals
that can be assigned to a particular loss mechanism.

For scale, initial UFH+ICTM imposed load is 44.474 kW. An isolated 1-m3 buffer
would lose about 38.3 K/h at that load. Actual imposed ZOH energies over the
ten intervals are UFH **3.020757** and ICTM **16.411283 kWh**, total
**19.432040 kWh**, equivalent to 16.74 K without replenishment. The observed
9-12 K local cooling therefore does not require a power/unit failure.

The following deliberately approximate cross-check uses each network boundary
once and distinguishes measurements from assumptions:

| Contribution | Right-endpoint kWh | Trapezoidal kWh |
| --- | ---: | ---: |
| HEX measured HNLT supply | +14.218053 | +13.377823 |
| UFH hydronic withdrawal | -2.968100 | -2.837381 |
| ICTM hydronic withdrawal | -16.359436 | -15.937598 |
| OCTM hydronic withdrawal | -1.648982 | -1.540085 |
| HP hot-side measured output | 9.088245 | 8.626173 |
| HP measured compressor electricity | 3.956070 | 3.766061 |
| HP **inferred** source withdrawal: E_hot-E_el | -5.132175 | -4.860113 |

Using that inferred HP source term gives a deficit **-11.890641 kWh** before
HVFA, about **-11.59 to -12.19 kWh** if the magnitude of its network meter
(0.303353 kWh) is included with either orientation. This is close in scale
to the two temperature proxies, not proof of energy conservation. In
particular, HP cold-side energy is not independently measured; HP/HEX internal
water/metal/piping storage and losses, interconnecting pipe storage, pump heat
and exact tank segment enthalpies are not resolved. Coarse quadrature also
matters. No term is fitted to force closure.

Do not add imposed UFH/ICTM loads to their WMZ withdrawals, both HVFA meters
to one network balance, or HEX supply twice across the combined networks.
Do not count HP hot output as direct HNLT supply. A quantitative closed
buffer balance remains **OPEN** with the existing saved observations.

## HP1 activation, controller and apparent COP

All ten commands and runtime first-FMI trace use **65.0 degC numeric**, not
338.15. `diagnostic_HP_internal_heatPump_selectSetPoint_fSetPoint` and
`diagnostic_HP_internal_controlChiller_fSetPoint` are 65.0 throughout.
Algorithm permission is active; top-level and nested selected ON are active
during operation, with nested physical status 0 at reset and 1 thereafter.
There is no evidence of the historical 273.15 offset in this run. Public
`Unit.KELVIN` metadata is not an applied conversion: see
`action_maps.py:139,199` and the saved unit-contract receipt.

The heat-pump controller temperature rises **20.000 -> 49.608 -> 55.147 ->
58.036 degC** at minutes 0/3/6/30; error to 65 falls from 45 to 6.964 K.
The cold-side controller temperature rises from 22.938 to 33.099 at minute 3,
then falls to 27.003. The physical normalized operating point reaches 0.948
at minute 6 and ends at 0.710; these fractions are not temperature setpoints.

The separately located condition-check inlet sensors remain within their
recorded limits: T1 **293.15-311.980 K**, envelope 273.15-323.15 K; T2
**299.478-325.449 K**, envelope 273.15-353.15 K. They are not the same locations
as controller outlet temperatures. No sampled temperature-interlock lockout
is indicated. Source mass flow is about 0.590 kg/s and sink flow about
0.773 kg/s during operation; neither is zero.

Hot-side heat reaches 21.135 kW and ends at 18.483; electricity reaches
8.961 kW and ends at 7.600. The endpoint ratio WMZ342/P_el is **0.897** at
minute 3, **2.153** at minute 6, about **2.45-2.51** at minutes 9-24,
and **2.432** at minute 30. Ratio of right-endpoint energies is **2.297**;
trapezoidal ratio is about **2.290**. These are explicitly *apparent external
hot-meter/compressor-electricity ratios*, not independently verified device
COPs. PU242 adds 0.013344 kWh separately; the recorded P_el boundary does not
include all auxiliary pumps. The hot meter is separated from the internal
compressor by circulating fluid, bypass and thermal volumes.

The initial ratio below 1 is a flagged startup observation, not proof of an
impossible steady-state HP: energy may initially accumulate inside the device
and connected water. Its instantaneous E_hot-P_el inference would even give
negative source power at minute 3. Do not clip that observation and claim a
closed balance. Internal storage/source-side measurement is absent; the
observed rise and later ratios are consistent with startup operation but do
not resolve the exact transient first-law balance.

## Boiler: exact request-to-action explanation

`boiler_dispatch_mode=quantity_temperature` is explicitly selected in the
saved receipt. [The existing boiler contract][boiler-doc] specifies the
simulation-only inverse mapping, production floor 74 degC and ceiling 82 degC;
see `boiler_dispatch.py:33-84` and `action_maps.py:159-177`.

```text
P_request = (allocated_sell - allocated_buy) / 0.25 h
T_inverse_C = T_return_C + 3600 * P_request_kW / (4180 * V_m3_h)
T_written_C = clip(T_inverse_C, 74, 82) in production mode
```

| Decision time, s | Requested kW | Return degC | Flow m3/h | Inverse degC | Written degC | Recorded status |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 0 | 10.482432 | 38.906250 | -1.373424e-67 | unavailable | 74 | fallback: reverse_zero_or_low_flow |
| 180 | 10.482432 | 46.851149 | 1.354197 | 53.517779 | 74 | lower_bound_clipped |
| 360 | 10.482432 | 48.947699 | 1.354272 | 55.613961 | 74 | lower_bound_clipped |
| 540 | 10.482432 | 50.318422 | 1.354272 | 56.984684 | 74 | lower_bound_clipped |
| 720 | 10.482432 | 51.092464 | 1.353876 | 57.760673 | 74 | lower_bound_clipped |
| 900 | 25.065982 | 51.554315 | 1.350420 | 67.540401 | 74 | lower_bound_clipped |
| 1080 | 25.065982 | 51.724898 | 1.349527 | 67.721559 | 74 | lower_bound_clipped |
| 1260 | 25.065982 | 51.781187 | 1.349195 | 67.781787 | 74 | lower_bound_clipped |
| 1440 | 25.065982 | 51.833688 | 1.348995 | 67.836660 | 74 | lower_bound_clipped |
| 1620 | 25.065982 | 51.958520 | 1.348709 | 67.964881 | 74 | lower_bound_clipped |

The initial flow is numerical zero, not evidence of material reverse
circulation. The existing cutoff is 0.01 m3/h; a finite inverse cannot be
inferred from that reset sample. Nine subsequent valid-flow inverses all
lie below 74. Production mode remains 1, so all ten setpoints legitimately
equal 74 despite the changed request. No upper clipping occurs.

At all ten physical endpoints, top-level/nested selected setpoints equal 74,
and nested burner status is ON. At reset, selected boiler temperature is the
pre-command automatic 59 degC. At minute 30 the actual feed/return is
**68.087/52.298 degC**, not 74/52.298: commanded temperature is not instantaneous
delivered power. Physical output rises from 0.122 kW at minute 3 to a maximum
24.958, ending 24.627 kW. Gas input reaches the configured 26-kW scale.

| Physical interval | Allocated SELL/request, kWh | Right-endpoint delivered, kWh | Difference, kWh |
| --- | ---: | ---: | ---: |
| [0,900] | 2.620608 | 4.261896 | +1.641288 |
| [900,1800] | 6.266495 | 6.201181 | -0.065315 |
| Total | 8.887103 | 10.463076 | +1.575973 |

The second row is physical integration, **not** a completed priced settlement.
Trapezoidal delivered total is 9.847413 kWh, illustrating startup sampling
sensitivity. The first endpoint of each physical interval belongs to the
preceding decision; boiler-dispatch observations are controller float32,
whereas the episode preserves higher precision. Do not shift rows or demand
bitwise equality between those different observation representations.

Classification: **documented controller limitation, not demonstrated interface
defect**. The floor and fallback are intentional and unit-tested. This is
acceptable for the declared diagnostic configuration, not proof of optimal
dispatch or accurate allocation tracking. Direct quantity/forecast-to-boiler
temperature sensitivity is suppressed by the floor for every decision in
this window. The mapping was not changed for this review.

## Remaining uncertainty and next diagnostic gate

No recorded temperature is impossible in absolute terms after respecting
degC/K channels; no nonfinite state, explosive trajectory or sampled HP
inlet-limit violation is found. That does **not** establish thermal service:
HNHT has a substantial cold-start dip and ends below its production target;
HNLT is still cooling at its upper/mid sensors and is below its production
target of 37 degC by the end. Operator targets/pricing bands and actual hard
interlocks are different concepts. The canonical buffer rows' low/high space
metadata (273.15/373.15) must not be read as degC hard safety thresholds;
their abort-condition fields are empty. Passing existing abort checks alone
does not certify a temperature operating envelope.

The 1-m3 buffer capacity, high initial load and measured replenishment make
the HNLT drop plausible in scale. Remaining questions are exact segment/
boundary energy conservation, inversion/mixing realism, long-run temperature
recovery and whether boiler floor saturation masks intended comparison
effects. A 30-minute transient cannot settle those questions or validate
an eventual weekly/paper result.

Recommendation: **READY for a separately approved 24.5-hour boundary diagnostic**,
with unchanged scientific inputs and control. Assess the entire thermal
trajectory, HP source-inlet margin, any continuing HNLT cooling, HNHT target
recovery, boiler clipping and all boundary lifecycle/accounting evidence.
Do not infer an acceptable result before that evidence exists, or approve
full-week/reference/forecast comparisons merely from this smoke. No extra
instrumentation, configuration change or physical execution is authorized
by this report.

## Offline verification and preservation

Existing pure offline boiler regressions were run without cache/bytecode writes:

```powershell
..\..\.venv\Scripts\python.exe -B -m pytest eta_factory_thermal_system_operation/tests/test_coupled_boiler_dispatch.py -q -p no:cacheprovider -k "not optional and not gate and not trace and not resume"
```

Result: **31 passed, 9 deselected**, no failures. Selected tests exercise pure
mapping/accounting/helper logic, not native FMU execution. No full suite or
physical test was run. Separate in-memory pandas/NumPy assertions checked
finite states, lifecycle/step identity, all 160 action values, unique market
settlements and the nine saved artifact/source hashes above. Source-input
comparisons were exact. Calculations read CSVs with their actual separators
and decimal conventions; no historical field was repaired or rewritten.

Ruff `check --no-cache` and `format --check --no-cache` passed for
`replay_smoke_runtime.py`, `eta_heating_networks_sim.py`, `boiler_dispatch.py`
and `test_coupled_boiler_dispatch.py`. Only this report was added. Final
whitespace and before/after content-hash checks cover all 17 run artifacts,
all 2379 coupled result files, 42 data files, 90 Modelica files and 546 tracked
files. Existing content is unchanged. No commit, push, branch change or parent
gitlink update was performed.

[run]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_20261022T130310_600638Z_28e83f11/physical_smoke.json
[episode]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_20261022T130310_600638Z_28e83f11/smoke_000-01_episode.csv
[lifecycle]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_20261022T130310_600638Z_28e83f11/lifecycle.csv
[inputs]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_20261022T130310_600638Z_28e83f11/applied_inputs.csv
[boiler-log]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_20261022T130310_600638Z_28e83f11/boiler_dispatch.csv
[bids]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_20261022T130310_600638Z_28e83f11/bidding_log.csv
[checkpoint]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_physical_smoke/S1_ORIGINAL_20261022T130310_600638Z_28e83f11/market_checkpoint.json
[boiler-doc]: coupled-mbc-quantity-sensitive-boiler.md
