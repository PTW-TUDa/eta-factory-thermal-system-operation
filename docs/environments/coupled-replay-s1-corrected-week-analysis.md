# Corrected physical S1 week: scientific diagnostic review

Date: 2026-10-22. Branch: `feat/paper-scenario-replay-builder`.
HEAD and execution source: `e7ee5b27d76981b1a03d451c362495d36b3ae24a`.
Scope: saved results, source inspection and offline checks only. No physical
execution, model/data/controller changes, training, commit or push.

## 1. Executive decision

| Assessment | Result | Evidence / limitation |
| --- | --- | --- |
| TECHNICAL EXECUTION | PASS | 3360 transitions, 604800 s, 3361 finite states, one initialization/reset, no recorded solver failure or Python warning. |
| INTERFACE AND PROVENANCE | PASS | Correct legacy FMU, UFH/ICTM conversion and HP Celsius-numeric contract; source and configuration identities verified. Declared fingerprint/readback limitations remain. |
| MARKET AND CAUSALITY | PASS | 671 regular periods plus one existing-rule terminal settlement per network, no extra auction/action, all 7038 Persistence forecasts causal. Tariffs explicitly assumed known ahead. |
| PHYSICAL PLAUSIBILITY | OPEN | Bounded temperatures, but substantial stratification inversions, elevated HNLT operation, boiler mismatch and incomplete energy boundaries prevent physical validation. |
| MAS CONTROL AUTHORITY | OPEN | Correctly observed hybrid operation, not exclusive MAS authority: HNLT permission denied for 17.35 sample-hours in 20 episodes. |
| PAPER BASELINE READINESS | BLOCKED | Reproducible diagnostic reference exists; paper estimand, thermal acceptance and defensible metric/boundary interpretation still require decisions. No speculative production fix is justified by this audit. |

Key observations:

- The complete 24.5-hour prefix reproduces the corrected boundary diagnostic
  **exactly in all 171 episode columns**. This is not the older uncorrected week.
- Initial HNLT cooling stops after approximately 30-40 minutes. Later elevated
  temperatures persist: HNLT mid is above its nominal mode-dependent high band
  for **31.10 sample-hours**, while permission denial lasts **17.35 h**.
- HP selected ON occupies **21.25 h**, MBC-requested ON only **7.75 h**;
  **13.50 h** of selected ON occurs under automatic permission fallback.
- All **464** samples above the HP T1 envelope have zero electrical power and
  zero temperature-conditioned internal request. A remaining physical ON flag
  does not establish compressor operation or a bypassed temperature interlock.
- Boiler delivered/requested heat is **1441.102/1277.052 kWh**, with
  **214.361 kWh overdelivery** and **50.312 kWh underdelivery** at 180-s resolution.
- The official evaluator reproduces exactly, but its **87.69% overall efficiency**
  and **130.68-kWh stored energy** are existing HNHT-oriented bookkeeping
  quantities, not a validated coupled-network energy balance.

The run may be retained as an immutable **candidate hybrid-system comparator**.
BLOCKED concerns scientific claims and comparison design, not numerical failure
or a requirement to tune away every undesirable result.

## 2. Run identity and provenance

Run root **R**:

```text
eta_factory_thermal_system_operation/eta_heating_networks/results/replay_week/
S1_ORIGINAL_PERSISTENCE_20261022T164921_200712Z_8bccecd6
```

Primary evidence: [weekly_run.json][run], [episode CSV][episode],
`R/actions.csv`, `R/applied_inputs.csv`, `R/lifecycle.csv`,
`R/forecasts.csv`, `R/history_access.csv`, `R/price_access.csv`,
[bidding_log.csv][bids], [boiler_dispatch.csv][boiler],
[terminal_market_audit.json][terminal], [saved evaluation][evaluation],
and `R/thermal_quality.json`. The last file explicitly says operating quality
was NOT ASSESSED; this review does not silently relabel it.

Short Python paths below are relative to
`eta_factory_thermal_system_operation/eta_heating_networks/`; `utils/` paths
are relative to `eta_factory_thermal_system_operation/`. Modelica paths are
relative to `eta_factory_thermal_system_operation/simulation_models/ETAFactoryThemalSupplySystems/`.

- Initial Git working tree clean, matching recorded clean source. Dataset is
  S1 ORIGINAL, provider Persistence, seed 123, no warm-up, sampling 180 s,
  one integration step/sample, simulation `HeatingNetworks`, not live.
- Receipt status COMPLETE; actions at 0..604620 s, final observation 604800.
  All 53760 action entries match the logged decision vectors; all 3361 x 171
  exported numerical states are finite. Lifecycle increments exactly 180 s,
  one simulator identity, one reset and initialization, no day-boundary reset.
- Internal wall time **192.6409 s**, Python warnings `[]`, output errors `[]`.
  Runtime: Python 3.11.9, ETA-Ctrl 0.4.0, FMPy 0.3.26, NumPy 2.3.4,
  pandas 2.2.3. Recorded warnings are not a complete log of all solver events.
- FMU SHA256:
  `916f725579c6c726a53a638ddeede0431f952142170f2a0cdcbd21f9ca8b7b84`.
  Dataset SHA256:
  `59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4`.
  Original historical CSV SHA256:
  `9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048`.
- Bundle provenance hash:
  `af1ec49ad72699ec780d17d461c9b2219527970e53b6fe98825152622d1e8100`.
  Experiment config hash:
  `78a398fda02bb78ca75a1a94fd95216e9e6b1366c5c552094af2e21623043a5a`.
  Effective StateConfig hash:
  `b33eadf42af9123d30dc3c94e58449883980c22df48e4538650f0e64c45dd75a`.
  Executor `replay_week.py` hash:
  `be4d228cbd11d8017d65e4272a8abdf9c23829ea1314578dcd9790c0a3cf980f`.
- Existing read-only audit verified original/generated data, FMU, frozen
  source-day mapping, context mapping, base controller configuration, policy,
  metric inventory and all five recorded weekly executor-source hashes.
  Executable source has not changed since the corrected boundary experiment;
  commits 54e2c94 and e7ee5b2 add analysis documents only.

### Corrected unit contracts and evidence limits

`execution_provenance.units` records flag `MAS_LEGACY_UFH_ICTM_X1000=1`,
guarded FMU path/hash, **3360** runtime assembly calls and first effective
UFH/ICTM inputs **-5470.227241516113/-39003.72314453125 W**. These are the
archived -5.470227/-39.003723 kW values multiplied once by 1000. The preserved
adapter scales fresh inputs only for those channels; StateConfig scaling is
1 and `ThermalNetworks/HNLT_CN_simple.mo:93-94` connects them directly to W-valued
Q_flow. No cumulative conversion is indicated. Other input factors are 1.
Only the first effective FMI input pair is persisted; later calls are counted,
not independently captured native readbacks. Do not claim more than this.

HP contract is `verified-legacy-hp1-celsius-numeric-v1`: ON **65.0**, OFF 0.0,
with selected nested setpoints in Celsius numeric. Public K metadata is not
an applied +273.15 conversion. All eight algorithm-activation signals remain
1, independently of the permissions below. Historical uncorrected S1
`S1_ORIGINAL_PERSISTENCE_20261021T080805_324027Z_8a2b4dd2` is not pooled with
this run or relabeled as corrected evidence.

Provenance limitations: temporary prepared files were hashed but are no longer
independently recoverable; dependency/ignored-file fingerprinting explicitly
remains incomplete. The weekly nested provenance lacks the smoke's separately
recorded effective-agents hash, but the saved effective config is available
and byte-compared with the corrected boundary reference. Its SHA256 is
`8639659748192ca59bbe846a86f06cd7b041f5325c0854311b983413bb44cf7f`.
Repository Modelica files do not reproduce the external library/FMU build.
Inherited `validation_kind=weekly_preflight` and `market_endpoint_policy`
text about intermediate checkpoints are stale descriptive fields: the final
physical counters and SETTLED terminal receipt establish the actual completed
week. They should not be interpreted as overriding that evidence.

## 3. Sampling, measurement boundaries and weekly thermal statistics

Observation time is lifecycle elapsed seconds, not the episode's lagged
interval-start `hour`. Means and integrals use the 3360 post-step endpoints;
initial states are shown separately. Daily slices are `(24d,24(d+1)]` hours,
480 endpoints, without reinitialization. Durations are **sample-count proxies**,
not exact continuous excursion durations. They are descriptive diagnostics,
not newly approved safety or acceptance thresholds.

WMZ heat-flow signals and P_el/P_gas are instantaneous **kW**; energy is
`sum(P[1:])*180/3600`, not a sum of cumulative counters. Temperatures exported
as network/store states are degC; `_K` and HP conditionCheck channels are K.
Archived consumer profiles are signed injection, negative consumption.
Positive WMZ withdrawal can therefore correspond to a negative imposed load.
HEX WMZ215 measures HNLT-side transfer from HNHT; HP WMZ342 measures HNHT
hot-side delivery. OCTM positive WMZ is HNLT heat withdrawal. HVFA WMZx05
and WMZ7x0 are network/storage sides of one heat exchanger: never add both
as independent external loads. VSI is mode-dependent. No independent HP
source-heat meter or seven-segment tank enthalpy history is saved.

### Full-week storage temperatures

Extrema times are elapsed hours; ties use first occurrence. Columns map to
the existing `*_localState_f{Lower,Mid,Upper}Temperature` and
`HNLT_HVFASystem_localStorageState_*` episode names.

| Store/node, degC | Initial | Min @ h | Mean | Max @ h | Final |
| --- | ---: | --- | ---: | --- | ---: |
| HNHT lower | 50.000 | 46.851 @ 0.05 | 55.498 | 67.860 @ 109.65 | 51.954 |
| HNHT mid | 55.000 | 47.516 @ 130.90 | 55.880 | 68.679 @ 4.10 | 48.705 |
| HNHT upper | 60.000 | 47.042 @ 0.05 | 59.739 | 73.015 @ 4.45 | 56.302 |
| HNLT lower | 37.000 | 27.217 @ 0.45 | 47.747 | 56.900 @ 109.45 | 46.410 |
| HNLT mid | 40.000 | 27.647 @ 0.55 | 48.563 | 57.498 @ 96.65 | 47.732 |
| HNLT upper | 43.000 | 31.208 @ 0.60 | 49.409 | 59.586 @ 96.65 | 48.664 |
| VSI lower | 53.800 | 51.375 @ 0.10 | 63.564 | 68.017 @ 110.00 | 64.504 |
| VSI mid | 55.000 | 54.988 @ 0.15 | 65.556 | 69.168 @ 110.00 | 65.189 |
| VSI upper | 65.000 | 64.751 @ 94.35 | 68.650 | 72.647 @ 5.00 | 65.936 |
| HVFA lower | 25.000 | 25.000 @ 0 | 37.559 | 40.072 @ 150.05 | 40.072 |
| HVFA mid | 30.000 | 29.249 @ 1.65 | 37.765 | 40.165 @ 150.05 | 40.165 |
| HVFA upper | 35.000 | 28.470 @ 1.00 | 37.944 | 40.235 @ 149.40 | 40.221 |

The initial effective VSI lower parameter is 53.5 degC while its exported
sensor starts at 53.8; retain this documented parameter/sensor distinction.
The passive HNLT buffer is 1 m3 with seven segments; active HVFA is **25 m3**,
while its agent still uses a 29260-kJ/K, approximately 7-m3 temperature proxy.
This is a known calibration/abstraction limitation, not corrected here.

### Daily storage statistics

Each lower/mid/upper statistics cell is **minimum / mean / maximum**, degC.
Initial/final cells contain lower/mid/upper. Daily boundary observations can
already show next-day mode metadata; their physical temperatures are continuous
endpoints, not a restarted initial state.

| Day/store | Initial L/M/U | Lower min/mean/max | Mid min/mean/max | Upper min/mean/max | Final L/M/U |
| --- | --- | --- | --- | --- | --- |
| 1 HNHT | 50.00/55.00/60.00 | 46.85/56.64/61.99 | 54.31/58.37/68.68 | 47.04/64.68/73.01 | 60.76/54.60/69.26 |
| 1 HNLT | 37.00/40.00/43.00 | 27.22/42.70/53.06 | 27.65/42.56/52.57 | 31.21/44.66/54.76 | 50.61/49.69/52.26 |
| 1 VSI | 53.80/55.00/65.00 | 51.38/62.60/66.53 | 54.99/66.19/67.88 | 64.93/70.85/72.65 | 62.70/66.10/70.67 |
| 1 HVFA | 25.00/30.00/35.00 | 25.41/32.09/33.54 | 29.25/32.39/33.80 | 28.47/32.63/34.89 | 33.54/33.80/34.18 |
| 2 HNHT | 60.76/54.60/69.26 | 48.07/52.90/67.12 | 49.93/53.02/67.66 | 52.13/57.93/71.09 | 51.59/53.70/53.15 |
| 2 HNLT | 50.61/49.69/52.26 | 38.35/45.50/53.66 | 38.58/45.42/52.73 | 39.64/46.38/54.80 | 48.95/49.46/49.83 |
| 2 VSI | 62.70/66.10/70.67 | 60.97/61.82/62.69 | 64.24/65.15/66.09 | 68.65/69.65/70.67 | 60.97/64.24/68.65 |
| 2 HVFA | 33.54/33.80/34.18 | 33.54/36.62/38.01 | 33.80/36.80/38.18 | 34.18/36.98/38.33 | 38.01/38.18/38.33 |
| 3 HNHT | 51.59/53.70/53.15 | 51.46/57.61/66.87 | 52.75/57.94/67.21 | 53.10/60.98/71.73 | 61.23/57.33/69.58 |
| 3 HNLT | 48.95/49.46/49.83 | 45.87/50.20/54.12 | 46.56/50.01/53.27 | 46.35/51.08/55.36 | 53.10/51.74/54.48 |
| 3 VSI | 60.97/64.24/68.65 | 60.22/61.68/63.11 | 63.16/63.71/64.24 | 66.88/67.75/68.65 | 62.20/63.16/66.88 |
| 3 HVFA | 38.01/38.18/38.33 | 38.01/38.02/38.07 | 38.18/38.18/38.24 | 38.33/38.35/38.61 | 38.07/38.24/38.61 |
| 4 HNHT | 61.23/57.33/69.58 | 51.14/57.61/67.19 | 52.52/57.84/67.64 | 52.86/60.82/71.41 | 63.35/62.94/68.15 |
| 4 HNLT | 53.10/51.74/54.48 | 46.72/50.40/55.47 | 47.51/51.61/56.08 | 47.95/52.66/58.66 | 55.47/56.08/58.66 |
| 4 VSI | 62.20/63.16/66.88 | 57.78/61.70/64.39 | 61.70/62.68/66.33 | 64.75/65.79/67.65 | 64.39/66.33/67.65 |
| 4 HVFA | 38.07/38.24/38.61 | 38.07/38.07/38.07 | 38.24/38.24/38.24 | 38.61/38.61/38.61 | 38.07/38.24/38.61 |
| 5 HNHT | 63.35/62.94/68.15 | 51.81/59.29/67.86 | 52.91/59.59/67.71 | 53.26/62.48/72.53 | 57.60/58.25/61.27 |
| 5 HNLT | 55.47/56.08/58.66 | 39.69/51.45/56.90 | 45.80/52.81/57.50 | 41.17/53.43/59.59 | 45.64/51.08/46.26 |
| 5 VSI | 64.39/66.33/67.65 | 59.99/66.51/68.02 | 66.38/68.19/69.17 | 67.68/70.81/71.95 | 67.25/68.38/69.96 |
| 5 HVFA | 38.07/38.24/38.61 | 38.07/38.45/38.74 | 38.24/38.89/39.01 | 38.61/38.98/39.27 | 38.74/39.01/39.24 |
| 6 HNHT | 57.60/58.25/61.27 | 46.92/50.43/55.52 | 47.52/50.75/58.96 | 48.60/54.33/60.19 | 49.38/51.50/51.61 |
| 6 HNLT | 45.64/51.08/46.26 | 38.58/45.13/48.24 | 43.42/47.03/50.24 | 42.15/46.95/50.63 | 46.58/49.20/47.87 |
| 6 VSI | 67.25/68.38/69.96 | 65.22/66.21/67.24 | 66.32/67.32/68.38 | 67.83/68.87/69.95 | 65.22/66.32/67.83 |
| 6 HVFA | 38.74/39.01/39.24 | 38.74/39.63/39.94 | 39.01/39.72/40.03 | 39.22/39.83/40.20 | 39.94/40.03/40.20 |
| 7 HNHT | 49.38/51.50/51.61 | 46.98/54.00/65.04 | 47.64/53.65/64.90 | 48.98/56.95/66.94 | 51.95/48.70/56.30 |
| 7 HNLT | 46.58/49.20/47.87 | 39.96/48.85/56.19 | 45.30/50.50/57.48 | 43.38/50.70/58.39 | 46.41/47.73/48.66 |
| 7 VSI | 65.22/66.32/67.83 | 57.95/64.43/65.22 | 65.19/65.65/66.31 | 65.94/66.83/67.83 | 64.50/65.19/65.94 |
| 7 HVFA | 39.94/40.03/40.20 | 39.94/40.04/40.07 | 40.03/40.13/40.17 | 40.17/40.22/40.24 | 40.07/40.17/40.22 |

### Full-week sampled power statistics

All listed physical powers start at zero apart from numerical roundoff.
Small negatives are retained, not silently rectified. Powers are kW;
right-endpoint signed energy is kWh. Meter abbreviations identify the exact
component/WMZ columns in the episode.

| Power | Minimum @ h | Mean | Maximum @ h | Final | Signed energy |
| --- | --- | ---: | --- | ---: | ---: |
| CHP1 WMZ32x | -0.089 @ 0.05 | 0.892 | 12.662 @ 0.65 | approximately 0 | 149.918 |
| CHP2 WMZ32x | -0.000418 @ 6.30 | 1.411 | 16.335 @ 5.10 | approximately 0 | 237.033 |
| Boiler WMZ331 | -0.000130 @ 5.95 | 8.578 | 30.047 @ 89.05 | 11.905 | 1441.102 |
| HP hot WMZ342 | -4.683 @ 60.80 | 0.816 | 23.354 @ 26.40 | approximately 0 | 137.158 |
| HP electricity | 0 @ 0 | 0.341 | 8.961 @ 0.10 | 0 | 57.219 |
| HEX WMZ215 | approximately 0 @ 96.70 | 9.842 | 37.194 @ 4.95 | 9.327 | 1653.437 |
| VSI WMZ305 | -26.044 @ 105.20 | 1.065 | 26.291 @ 1.50 | approximately 0 | 178.890 |
| HVFA network WMZx05 | -1.268 @ 124.25 | 1.815 | 47.617 @ 96.70 | approximately 0 | 304.844 |
| OCTM WMZ235 | -8.025 @ 96.70 | 6.747 | 12.210 @ 97.50 | 8.107 | 1133.523 |
| UFH WMZxxx | -0.088 @ 28.05 | 0.472 | 10.315 @ 2.20 | approximately 0 | 79.265 |
| ICTM WMZxxx | -1.117 @ 70.35 | 0.605 | 39.058 @ 0.10 | approximately 0 | 101.561 |
| HNHT consumer WMZxxx | -0.360 @ 24.05 | 0.262 | 17.901 @ 118.35 | 0.419 | 43.941 |
| HNLT producer WMZxxx | -7.198 @ 15.85 | -0.435 | 0.222 @ 118.75 | 0.001 | -73.000 |

Daily power extrema/means are retained in Appendix A. In particular, UFH and
ICTM carry almost all of their weekly energy in the first few days: their
day-1 metered withdrawals are 77.714 and 90.719 kWh. Both are essentially
inactive on days 4-7. CMH is inactive. A weekly aggregate forecast comparison
can dilute the effect on those targets; active CMS/Compressor must not be
silently substituted as forecast targets without a declared sign/model contract.

### Band excursions and stratification

Source-defined nominal strategy bands come from
`Strategies/Strategy/Methods/SetTemperatures.mo:7-26`: HNHT 45-85 degC in
production, 40-85 otherwise; HNLT 10-50 / 25-55. These act on **mid** temperature
through hysteretic RangeCheck, not as abort limits on every node. HNHT mid
never leaves its applicable band. HNLT mid is never below its applicable lower
limit, but is above its upper nominal band for **31.10 sample-hours**.
Neither permission duration nor an upper-node excursion equals that metric.
SOC/pricing bands in the agent configuration are a separate abstraction.

| Day | HNLT above nominal high band, h | HNLT permission denied, h | HNHT inverted, h | HNLT inverted, h |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 5.30 | 0.15 | 12.55 | 15.70 |
| 2 | 2.10 | 1.10 | 16.05 | 15.80 |
| 3 | 8.30 | 6.70 | 14.75 | 12.10 |
| 4 | 5.00 | 3.05 | 14.30 | 11.30 |
| 5 | 8.10 | 5.35 | 13.20 | 12.35 |
| 6 | 0 | 0 | 11.45 | 13.15 |
| 7 | 2.30 | 1.00 | 15.10 | 10.45 |
| Week | 31.10 | 17.35 | 97.40 | 90.85 |

Inversion means lower>mid or mid>upper by more than 1e-6 K, a diagnostic
numerical tolerance, not an approved physical acceptance limit. HNHT maximum
inversion is **8.515 K at 210600 s**; HNLT maximum **13.433 K at 349200 s**.
VSI has none; HVFA inversion lasts 2.30 sample-hours early in day 1, maximum
2.480 K at 2880 s, then resolves. Thus passive-buffer inversion is recurrent
and the HNLT maximum substantially exceeds the 24.5-hour finding of 2.200 K.
It is not merely a harmless reset-row artifact. Mixing, sensor positions,
stratified-model equations and their effect on temperature proxies need
physical/model-author review; the observations alone do not prove a faulty
sensor or energy creation.

Initial HNLT minima remain at 27/33/36 minutes. Later it runs much warmer,
especially days 3-5. The largest HNLT upper step is **-9.837 K at 348120 s**,
coincident with permission withdrawal; at that event OCTM WMZ is -8.025 kW
and HVFA network transfer reaches 47.617 kW. Negative OCTM readings are material
transients (five samples below -1e-6 kW), not positive cooling by abs(). Their
internal boundary/mixing explanation is not resolved by the saved sensors.
HNHT has repeated boiler-related sawtooth response; its largest upper drop
is still the initial **-12.958 K at 180 s**. Boundedness is not thermal validation.

## 4. MAS authority and automatic-control episodes

Weekly sampled status totals distinguish commands from component state.
Transitions include initial start and are only resolved at 180-s endpoints.
HP's physical flag denotes its dynamic operating point; it is not proof of
electric compression during every flagged interval.

| Device | Requested ON h | Recorded component ON h | Component status changes |
| --- | ---: | ---: | ---: |
| CHP1 | 22.00 | 21.95 | 12 |
| CHP2 | 25.00 | 25.00 | 10 |
| Boiler, nested physical status | 83.50 | 79.85 | 293 |
| VSI | 26.00 | 26.00 | 12 |
| HVFA | 35.50 | 37.10 | 22 |
| OCTM | 168.00 | 168.00 | 1 |
| HEX | 168.00 | 150.70 | 41 |
| HP | 7.75 | 19.50 | 60 |

HNHT permission is granted for all 168 h. HNLT permission is granted for
**150.65 h (89.67%)**, denied for **17.35 h (10.33%)**. Coupled HP/HEX use the
AND of network permissions (`ThermalNetworks/HNHT_HNLT.mo:86-92`).
`consider_algorithm_permission=false` lets the Python episode continue; it
does not force the FMU to accept algorithm commands. Activation stays 1.

The 20 denial episodes below list first/last denied **sample**, recovery at the
next 180-s sample. Duration uses count x 180, not exact internal event time.

| First denied s | Last denied s | Sample-duration h | First recovery s |
| ---: | ---: | ---: | ---: |
| 58140 | 58500 | 0.15 | 58680 |
| 148860 | 152280 | 1.00 | 152460 |
| 155520 | 155700 | 0.10 | 155880 |
| 210960 | 214740 | 1.10 | 214920 |
| 218880 | 224460 | 1.60 | 224640 |
| 227340 | 230940 | 1.05 | 231120 |
| 234000 | 239400 | 1.55 | 239580 |
| 243900 | 247860 | 1.15 | 248040 |
| 253260 | 253980 | 0.25 | 254160 |
| 297900 | 301320 | 1.00 | 301500 |
| 304740 | 308340 | 1.05 | 308520 |
| 312120 | 315540 | 1.00 | 315720 |
| 348120 | 350640 | 0.75 | 350820 |
| 386460 | 389880 | 1.00 | 390060 |
| 394020 | 397800 | 1.10 | 397980 |
| 412200 | 416520 | 1.25 | 416700 |
| 419580 | 422280 | 0.80 | 422460 |
| 426240 | 427140 | 0.30 | 427320 |
| 431640 | 432000 | 0.15 | 432180 |
| 569340 | 572760 | 1.00 | 572940 |

These are high-temperature/hysteresis-related episodes, not low-temperature
failure. Production thresholds differ from building thresholds. HNLT/linkage
RangeChecks use mid temperature and restoration difference 5 K; exact internal
switching thresholds/times are not all logged. A later denied sample can lie
back inside the nominal band because hysteresis has not restored permission.

For all 347 denied endpoints HP MBC request is OFF. Its selected ON is 1 at
270 endpoints (**13.50 h**), 0 at 77. With permission granted, requested and
selected HP ON agree at every endpoint. During denial, HEX is physically OFF
at 346 samples despite MBC ON; one status sample remains ON. HVFA is commanded
OFF throughout denial but has physical ON at 32 samples. OCTM requested and
physical status remain ON at all 347; matching status cannot identify whether
the selected setpoint came from MBC or automatic control, since the necessary
selected OCTM diagnostic is absent. Do not infer exclusive authority from it.

HP electrical energy contemporaneous with permission denial is **7.965 kWh**,
versus 49.254 kWh during granted samples. This is a timing partition, not a
causal share: delayed thermal storage and coupling transmit effects beyond
the denial window. HNHT permission being continuously granted does not remove
the influence of HNLT automatic operation on HNHT energy/cost outcomes.
No inconsistent accepted-trade or settlement constraint was found during
these episodes. Large balancing is an outcome of non-delivery/structural
positions, not evidence of invalid clearing. The nominal temperature excursions
and HP power-protection evidence are reported separately; there is no basis
for certifying every unrecorded physical constraint or a real-plant envelope.

The correct study object is therefore **MBC with unchanged FMU-local automatic
protection and device regulation**. A comparative intervention can validly
change how often protection is needed, provided that policy is fixed and those
effects are reported. The result cannot be called 168 h of exclusive direct
MAS actuation, and no exact percentage of total outcomes is causally attributable
to MAS from this single run.

## 5. HP performance and protection

| Quantity | Saved-data result |
| --- | --- |
| MBC requested ON | 7.75 sample-hours |
| Top-level selected ON | 21.25 sample-hours |
| Physical dynamic ON status | 19.50 sample-hours |
| Physical ON during permission denial | 9.55 sample-hours |
| Hot-side WMZ signed energy | 137.158134 kWh |
| Hot-side magnitude integral | 149.004972 kWh; existing ledger convention, not net delivered heat |
| Compressor electricity | 57.218534 kWh |
| Signed hot/electricity energy ratio | 2.3971, apparent external-boundary ratio only |
| Active selected-65/physical-ON hot-controller mean absolute error | 4.651 K; descriptive conditional diagnostic |

Nested selected/controller temperature setpoints are 65.0 or 0.0, not 338.15.
Hot-controller temperature initial/min/mean/max/final is
20.000/20.000/57.044/67.194/50.619 degC; cold-controller values are
22.938/22.938/45.891/53.806/44.034 degC. Shutdown/coasting/local regulation
means command, selected setpoint and physical status are not interchangeable.

Current recorded condition-check limits are T1 **273.15-323.15 K** and T2
**273.15-353.15 K**. Do not reuse older FMU diagnosis limits. T1 reaches
**328.268835 K (55.118835 degC)** and exceeds its limit at 464 samples,
equivalent to 23.20 sample-hours; T2 has no outside samples. Of those 464:

- All have zero temperature-conditioned internal request **and zero P_el**.
- 140 retain physical ON status; 135 have positive upstream physical request.
  The status comparator follows a dynamic operating point, not directly the
  temperature-conditioned compression-power output. This does not prove an
  operating compressor outside its allowed envelope.
- 303 have source flow below 1e-8 kg/s in magnitude, a numerical no-flow
  diagnostic, not an invented safety limit. A stagnant sensor can retain an
  out-of-envelope value without current source heat transfer.

The protection boundary is thus observable and active. Internal request/status
alone would give a false failure diagnosis. Nevertheless, recurrent loss of
available HP operation changes feasibility and comparison sensitivity and must
remain an explicit outcome.

Instantaneous hot-meter/P_el ratios during physical ON and P_el>0.1 kW range
from **-1.584 to 14.075**, with extrema at 498240/215100 s. These highly transient
ratios must not be presented as device COP. Meter location, internal thermal
storage, bypass/flow transients and omitted pump electricity prevent a closed
device comparison. Signed heat is preserved; 1900 samples have hot-meter heat
below -1e-6 kW, many during small no-flow thermal residuals. Magnitude-based
settlement is an existing accounting convention, not proof of heat production.

## 6. Boiler dispatch, tracking and bias

All 3360 dispatch steps are saved. Classification follows the unchanged
`heating_network_utils/boiler_dispatch.py` and
[quantity-temperature contract](coupled-mbc-quantity-sensitive-boiler.md).

| Status / reason | Steps | Command-duration h | Contiguous episodes | Longest episode h |
| --- | ---: | ---: | ---: | ---: |
| fallback / reverse_zero_or_low_flow | 147 | 7.35 | 147 | 0.05 |
| lower_bound_clipped | 1141 | 57.05 | 86 | 12.80 |
| upper_bound_clipped | 0 | 0 | 0 | 0 |
| normal | 382 | 19.10 | 93 | 2.95 |
| off | 1690 | 84.50 | 146 | 8.00 |

All 147 fallbacks coincide with the first requested-ON step of a burst.
Flow is -1.90e-5..4.72e-26 m3/h, below the existing 0.01-m3/h cutoff, not
demonstrated sustained reverse firing flow. No nonfinite/invalid-temperature
fallback occurs. Lower clips use positive 1.344-1.480 m3/h flow. The rule
retains the 59/74-degC building/production floor and 82-degC ceiling; no change
is made here. Only the mapped temperature changes with quantity, not direct
burner modulation or delivered-energy tracking.

At all endpoints top-level/nested selected boiler ON and selected setpoint
match the MBC command exactly. The nested physical boiler is OFF at 73
requested-ON endpoints and never ON at requested-OFF endpoints: local
device regulation is distinct from interface selection. Physical burner ON
is **79.85 h**, compared with requested/top-level ON **83.50 h**.

| Metric | Value |
| --- | ---: |
| Requested energy, sum of 180-s allocation-derived powers | 1277.051929 kWh |
| Delivered signed WMZ energy, right endpoints | 1441.101920 kWh |
| Sum of positive 180-s delivered-minus-requested differences | 214.361497 kWh |
| Sum of negative 180-s differences, reported as magnitude | 50.311506 kWh |
| Net overdelivery | 164.049991 kWh, approximately 12.85% of request |
| Mean absolute endpoint power mismatch | 1.575435 kW |
| Maximum absolute endpoint power mismatch | 18.444772 kW |

| Day | Requested kWh | Delivered kWh | Overdelivery kWh | Underdelivery kWh |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 385.695 | 433.444 | 56.578 | 8.829 |
| 2 | 215.169 | 261.110 | 52.078 | 6.138 |
| 3 | 172.851 | 180.837 | 19.886 | 11.900 |
| 4 | 171.775 | 171.383 | 12.179 | 12.571 |
| 5 | 83.789 | 94.950 | 16.275 | 5.114 |
| 6 | 138.076 | 174.689 | 37.418 | 0.805 |
| 7 | 109.697 | 124.688 | 19.947 | 4.955 |

The 180-s over/under totals do not equal 900-s gross balancing: errors can
cancel within a settlement period. Existing boiler gross/signed balancing is
253.370/-164.050 kWh, consistent with its period accounting, not a defect.

Feed temperature is 39.219-76.978 degC, mean 63.998, final 58.905; return
38.906-66.429, mean 56.799, final 51.954. Peak WMZ heat is 30.047 kW while
nominal gas-power scale is 26 kW; transient stored heat and measurement
boundaries prevent instantaneous efficiency inference. No setpoint exceeds
the selected upper bound. HNHT sawtooth response and boiler switching remain
correlated; no counterfactual or closed device balance proves sole causation.

This is a demonstrated **fixed dispatch limitation**, not a proven interface
defect. It may remain unchanged in a comparative study, but floor saturation,
nonlinearity and overdelivery can mask/amplify forecast effects and bias a
simple interpretation of cost savings as better prediction. Preserve and report
them rather than tune the reference retrospectively.

## 7. Market, terminal settlement and official KPIs

The existing read-only `replay_week_analysis.load_week`, `audit_provenance`,
`audit_products_and_prices` and `audit_settlements` were called on **this exact
directory**, not their default older run. All pass. They reconstruct each
accepted allocation into 900-s delivery bins and each measured ledger under
the actual signed/magnitude/storage-proxy conventions.

- Each network has **671 regularly priced settlements plus one terminal
  settlement = 672 unique periods**, [0,900] through [603900,604800].
- Exactly one `terminal_settlement` row per network; no extra terminal bid,
  auction, action or physical step. Accepted post-horizon commitments are
  empty; none were cancelled to force closure.
- Terminal final observation is incorporated into measured energy and priced
  using the existing SystemOperator rule, both rate directions 0.3 EUR/kWh.
  Terminal BUY=SELL is 2.287666 kWh HNHT and 7.932055 kWh HNLT.
- Numeric physical-state digest matches the receipt:
  `6f57c4165373185b4e3f544e4f38dca9f968630ba9e2c932d0ba7ce933eae25a`.
  Maximum reconstructed measured-interval difference is **3.553e-15 kWh**.
  Cleared/settled allocations, balancing equations, prices, terminal records
  and period coverage are mutually consistent. This is ledger validation,
  not verification of a complete physical/cash-transfer balance.
- 1176 scheduled offer identities: **1173 eligible, three horizon exclusions**.
  The 7038 forecasts cover all six consumers and eligible product/lead pairs.
  Every point equals the last completed permitted source minute. All 14076
  history reads are causal; startup is the same Jan 7-14 pre-cutoff context.
- All **11730** tariff accesses satisfy the acknowledged known-ahead exogenous
  policy, complete delivery-window sampling, EUR/kWh units and no publication
  timestamp assertion. Historical publication availability is NOT VERIFIED.
  Endogenous clearing/balancing rates are not known-ahead consumer features.

| Network | Settled BUY=SELL, kWh | Balancing + kWh | Balancing - kWh | Gross kWh | Signed net kWh |
| --- | ---: | ---: | ---: | ---: | ---: |
| HNHT | 2856.704 | 2782.712 | -1161.467 | 3944.179 | 1621.244 |
| HNLT | 11946.656 | 4540.375 | -10686.260 | 15226.635 | -6145.885 |

BUY/SELL includes operators; balancing excludes their absent self-billing.
Gross is the sum of component/period absolute values, not absolute net.
Major structural gross quantities include HNLT OCTM **10103.077 kWh**, HVFA
**3404.453**; HNHT HEX **1653.437**, VSI **907.770**, HP **739.625**.
These reflect capacity positions, fixed strategies, heat-transfer accounting
and local regulation, not simply consumer forecast error. Existing HEX ledger
can record physical HNHT withdrawal without a corresponding HNHT BUY; that
structural market design is not a newly found missing-log error.

If the intervention remains StaticHeating/UFH/ICTM, their separate gross
balancing is **45.186 / 38.232 / 57.115 kWh**. Unchanged CMS/Compressor add
19.483/90.957 kWh on HNLT. Do not switch primary targets after observing which
group gives better results, or attribute structural gross balancing to ML.

### Existing evaluator results, independently reproduced

Calling the existing `EpisodeEvaluator(None, saved_episode, 180, 604800)`
without a save target reproduces the saved evaluation JSON **exactly**.
No formulas were changed. Stored rounding is retained below.

| Official field / quantity | Value | Interpretation |
| --- | ---: | --- |
| Electrical load / CHP production | 120.90 / 208.07 kWh | Modeled consumption and generation, not factory grid import/export. |
| Net modeled electrical energy | -87.171109 kWh | Signed episode electricity integral; not whole-factory export. |
| Gas energy | 2201.04 kWh | Input energy, not gas volume. |
| Thermal produced / consumed / stored | 1828.05 / 1697.38 / 130.68 kWh | Existing HNHT-oriented accounting; see caveat below. |
| Thermal / overall efficiency | 78.73 / 87.69% | Existing formula output, not validated coupled-system efficiency. |
| Electrical / gas / maintenance costs | -20.52 / 176.08 / 19.72 EUR | Existing tariff, remuneration and CHP-maintenance semantics. |
| Total cost / specific thermal cost | 175.28 EUR / 0.0959 EUR/kWh | Evaluator cost boundary, not balanced market payments or complete lifecycle cost. |
| CO2 electricity / gas / total | -17.48 / 445.58 / 428.10 kg | Existing net-electricity credit and gas calculation. |
| Specific CO2 | 0.2342 kg/kWh | Uses the evaluator thermal-production denominator. |
| HNHT heating RMSE | 4.10 K | One-sided undersupply error at upper sensor. |
| HNLT heating / cooling RMSE | 0.43 / 6.48 K | One-sided mid-temperature error to mode-dependent targets. |
| HNHT / HNLT exceeded-temperature metric | 0 / 17.35 h | Counts denied permission, not all nominal-band excursions. |
| CHP1 / CHP2 minimum-runtime violations | 2 / 0 | Existing wear metric. |
| Reported completion fraction | 99.97% | Legacy len(states)-2 counting artifact, not a missing transition. Actual execution is 3360/3360. |

**Metric-boundary caveat:** `heating_network_utils/evaluation.py:273-308`
defines thermal production as CHP1+CHP2+boiler, consumption as HNHT consumer
+HEX, and stored energy as their **difference**, not measured tank inventory.
HP thermal output is not included in that production sum, HEX is an internal
transfer in the combined system, and HNLT consumers are not its full delivery
boundary. The efficiency numerator consumes that residual identity. Therefore
neither the residual 130.68 kWh nor 87.69% establishes coupled-network energy
conservation or useful service efficiency. Preserve these official outputs for
reproduction, but do not publish them under a broader physical interpretation.

`evaluation.py:310-359` defines the reported exceeded-temperature duration from
permission bits and uses one-sided heating/cooling RMSE. The one-sided HNHT
mean endpoint undersupply diagnostic is **2.274 K**; it is not symmetric MAE.
No approved continuous thermal-performance acceptance threshold exists in
the saved inventory. Do not invent one to classify this run as physically PASS.

## 8. All six historical day transitions and prefix reproduction

The frozen source days are February 11, September 8, September 1, October 6,
June 2, May 5 and May 6, all 2025. Saved minute mapping, applied records and
synthetic lifecycle agree. Each last pre-join control row is original 23:57,
followed exactly by next source day 00:00; no intervening day or repeated/
skipped 180-s control interval. Physical endpoint states are not reset.

| Join s | Original source days | Ambient before->after, degC | Production before->after | Next-step HNHT upper change, K | Next-step HNLT mid change, K |
| ---: | --- | --- | --- | ---: | ---: |
| 86400 | Feb 11 -> Sep 8 | 4.320->12.800 | 1->0 | -7.745 | +0.320 |
| 172800 | Sep 8 -> Sep 1 | 14.480->15.126 | 0->0 | +1.702 | -0.177 |
| 259200 | Sep 1 -> Oct 6 | 16.320->9.920 | 1->0 | -6.927 | -0.004 |
| 345600 | Oct 6 -> Jun 2 | 10.240->14.640 | 0->0 | -0.695 | +0.127 |
| 432000 | Jun 2 -> May 5 | 14.160->6.400 | 1->0 | -1.681 | -0.836 |
| 518400 | May 5 -> May 6 | 7.920->7.760 | 0->0 | +0.157 | -0.058 |

Seasonal weather/mode changes are actual concatenated inputs. Largest HNHT
join transients coincide with production-to-building dispatch changes and
are comparable to earlier boiler switching, not an unexplained reset to
initial conditions. This supports interface/state continuity, not exact
substep physical continuity or real-world realism of every temperature jump.

At every join all six new 900-s forecasts retain cutoff **join-60**, the last
minute of the previous source day; they do not see the new source-day load
before completion. Earlier accepted products, regular settlements and state
archives continue through all six boundaries. Near 432000 the denial episode
crosses the join and recovers at 432180, further demonstrating no midnight
permission/state reinitialization. Market allocation reconstruction across all
672 bins confirms preservation rather than cancellation of accepted positions.

The first **88200 s / 491 rows**, all **171 columns**, exactly reproduce
`S1_ORIGINAL_FIRST_DAY_BOUNDARY_20261022T150032_793600Z_9d5ee96d`.
Maximum numerical difference is **0.0**. All first 490 action vectors,
initial physical states and FMU parameters also match. Prefixes of applied
inputs, boiler events, bidding log, price reads and eligibility rows are exact
(ignoring CSV-inferred int/float dtype). Config, StateConfig, prepared agents,
dataset, FMU, startup and policy identities match. The weekly runner changes
duration/terminal orchestration, not the validated controller prefix. No
non-reproducible discrepancy was found.

## 9. Scientific limitations and readiness conditions

### A. Resolve before interpreting comparative paper experiments

1. **Declare the estimand and authority boundary.** Either evaluate the complete
   fixed hybrid MBC+FMU-protection system, counting interventions as outcomes,
   or substantiate a narrower MAS-only claim with adequate selected-action
   observability. The present result cannot support exclusive MAS attribution.
   This is a design/claim decision, not permission to disable interlocks.
2. **Fix the interpretation of the primary energy/economic endpoint before
   seeing provider results.** Existing evaluator efficiencies must not be
   labeled global coupled efficiency. Agree the boundary and metric inventory
   or qualify those fields as bookkeeping, with explicit consumer-level and
   structural balancing separation. No historical KPI/result is rewritten here.
3. **Resolve physical acceptance/model-fidelity uncertainty with the model
   owner.** Inversions up to 13.43 K, high HNLT episodes and reverse WMZ
   transients require explanation, sensitivity evidence or an explicit accepted
   simulation-model limitation. Successful convergence is insufficient. No
   approved thermal acceptance rule currently supports marking this baseline
   physically validated. No definite implementation defect is inferred solely
   from the undesirable trajectories.

These conditions can be resolved partly by explicit scientific scope and
accepted limitations rather than code changes. The old unit/setpoint blockers
are resolved and must not be reported as still open.

### B. Fixed limitations that can remain, but must be measured

- Boiler floor/fallback, over/underdelivery and local burner regulation;
  do not retune them per forecast provider.
- FMU automatic protection, its activation frequency and energy/temperature
  consequences; deterministic protection is part of a valid hybrid experiment.
- 180-s endpoint quadrature, no measured full thermal balance, temperature-
  based storage ledgers, HVFA capacity-proxy mismatch, HP/HEX magnitude accounting
  and structural OCTM/HVFA/HEX positions. Report them without calling ledger
  residuals measured heat deficits.
- Assumed known-ahead tariffs, fixed synthetic ordering/cold start and sparse
  later UFH/ICTM activity. Keep design/targets fixed and report daily exposure.
- Existing evaluator completion-count/label artifacts and limited build/native
  readback provenance. Actual execution/ledger validity is established separately.

### C. Optional later improvements, not prerequisites by default

Additional internal temperature/selected-action logging, independent tank
enthalpy sensors, boiler optimization, alternative market products, HP dispatch
tuning, higher-resolution quadrature, extra networks and more sophisticated
forecasters. Each would create a new validated milestone, not retroactively
improve this reference. No such change is part of this task.

## 10. Recommended next research phase

Keep this run and its source as the **corrected reproducible diagnostic
reference**, but leave PAPER BASELINE READINESS **BLOCKED** pending the A-level
decisions. First approve a short comparison charter specifying hybrid-system
scope, physical/model acceptance, targeted consumers, tariff assumption and
primary component-level metrics. Review the existing inversion and HP/WMZ
boundary evidence with the FMU/model author; do not start by tuning markets.

After those decisions, the most informative first comparison is a paired S1
Persistence-versus-Oracle value-of-information experiment under identical
frozen configuration, initialization, scenario, protection and settlement
rules, with provider intervention only on preregistered consumers. Compare
prediction error, targeted consumer balancing, protection duration, boiler
delivery, physical service and costs; report structural balancing separately.
This establishes whether forecast information can materially influence the
fixed controller before investing in Ridge/training or expanding to S2/S3.
It requires a separate execution authorization. No new run was performed here.

## 11. Offline checks and preservation

The current-run read-only audits passed provenance/causality, product/price
coverage, six boundary mappings and all accepted/measured/terminal ledger
reconstructions. The official evaluator exactly matches saved JSON without
writing output. No `analyze()` entrypoint that creates result folders was used.

Existing offline test selection covered saved-week analysis, boiler and mocked
legacy-unit adapters: **76 passed, 1 failed, 10 deselected**. The failure is
`test_replay_week_analysis.py::test_all_saved_persistence_values_equal_last_completed_source_minute`:
its default fixture is the **older 2026-10-21 run**, and its recorded executor
hash no longer matches current `replay_week.py`. It fails source identity,
not a forecast-point comparison. Historical fixtures/hashes were not edited
or weakened. The corresponding current corrected-run provenance/point audit
passes independently. A separate invocation of that generic test selected the
current run through a process-local `audit.DEFAULT_RUN` override and returned
**1 passed in 6.56 s**. This did not update any fixture or file. The original
historical-source-hash failure remains disclosed, not repaired or suppressed.

Ruff check and formatter check (`--no-cache`) passed for `replay_week_analysis.py`,
`replay_week_runtime.py`, `replay_terminal.py` and
`heating_network_utils/evaluation.py`. No full suite or FMU test was executed.
Only this new document was written. Before/after content receipts cover all
**548 tracked files, 2427 coupled results, 42 data files, 90 Modelica files
and 24 files in this run**. Existing evidence remains unchanged. No staging,
commit, push, branch change or parent submodule-pin update.

## Appendix A. Daily sampled power ranges and averages

Every cell is **min / mean / max**, kW, over the 480 daily endpoints. Signed
negative values are preserved; -0.00 represents small signed residuals, not
a different operating mode. Weekly initial/final values and exact major
extrema times are given above. Daily energy for any mean is mean x 24 h;
rounding here is descriptive, not a replacement for full-precision integration.

| Day | CHP1 heat | CHP2 heat | Boiler heat | HP hot heat | HP electric | HEX heat |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | -0.09/2.18/12.66 | -0.00/3.77/16.33 | -0.00/18.06/28.72 | -0.67/2.55/21.14 | 0/1.13/8.96 | 0/20.63/37.19 |
| 2 | -0.00/-0.00/0 | -0.00/-0.00/0 | -0.00/10.88/29.52 | -3.10/0.49/23.35 | 0/0.20/8.95 | 0/11.13/17.79 |
| 3 | -0.00/-0.00/0 | -0.00/-0.00/0 | -0.00/7.53/26.75 | -4.68/0.30/13.62 | 0/0.15/5.58 | -0.00/6.49/18.61 |
| 4 | -0.00/0.72/11.17 | -0.00/2.29/15.07 | -0.00/7.14/30.05 | -2.87/-0.01/16.18 | 0/0.00/0.31 | 0/7.82/19.11 |
| 5 | -0.00/2.38/7.81 | -0.00/2.20/11.01 | -0.00/3.96/27.32 | -4.18/0.37/13.93 | 0/0.15/7.38 | -0.00/7.02/28.80 |
| 6 | -0.00/-0.00/0 | -0.00/-0.00/0 | -0.00/7.28/26.40 | -0.19/1.76/23.26 | 0/0.66/8.91 | 1.26/8.66/16.28 |
| 7 | -0.00/0.97/12.34 | -0.00/1.62/15.43 | -0.00/5.20/22.13 | -0.11/0.25/23.12 | 0/0.09/8.88 | 0/7.14/16.01 |

| Day | VSI WMZ | HVFA network WMZ | OCTM WMZ | UFH WMZ | ICTM WMZ | HNHT consumer WMZ | HNLT producer WMZ |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | -12.60/4.05/26.29 | -0.98/5.15/33.37 | -4.34/7.31/10.19 | -0.00/3.24/10.32 | -0.07/3.78/39.06 | 0/0.94/2.51 | -7.20/-0.97/0.02 |
| 2 | -0.00/-0.00/0 | -0.00/5.16/22.93 | 1.62/5.73/9.37 | -0.09/0.06/1.99 | -0.23/0.25/5.44 | -0.36/0.05/0.68 | -5.20/-0.45/0.01 |
| 3 | -1.14/0.27/11.35 | -0.00/0.25/29.91 | 0.52/6.15/9.04 | -0.00/0.00/0.32 | -1.12/0.20/1.36 | -0.00/-0.00/0 | -5.44/-0.45/0.15 |
| 4 | -18.26/1.46/21.82 | -0.00/0.00/0 | 4.99/7.99/11.33 | -0.00/-0.00/0 | -0.00/0.00/0 | -0.00/0.00/0 | -4.20/-0.41/0.01 |
| 5 | -26.04/1.42/23.23 | -0.00/0.78/47.62 | -8.03/6.55/12.21 | 0/0/0 | -0.00/-0.00/0 | -0.00/0.22/17.90 | -3.32/-0.28/0.22 |
| 6 | -0.00/-0.00/0 | -1.27/1.25/8.37 | 3.10/6.51/11.06 | 0/0/0 | -0.00/-0.00/-0.00 | -0.00/0.34/3.87 | -2.97/-0.26/0.03 |
| 7 | -25.17/0.26/6.89 | -0.25/0.11/6.60 | 4.83/7.00/8.98 | 0/0/0 | -0.00/-0.00/-0.00 | -0.00/0.28/3.86 | -1.27/-0.22/0.04 |

[run]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_week/S1_ORIGINAL_PERSISTENCE_20261022T164921_200712Z_8bccecd6/weekly_run.json
[episode]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_week/S1_ORIGINAL_PERSISTENCE_20261022T164921_200712Z_8bccecd6/week_000-01_episode.csv
[bids]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_week/S1_ORIGINAL_PERSISTENCE_20261022T164921_200712Z_8bccecd6/bidding_log.csv
[boiler]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_week/S1_ORIGINAL_PERSISTENCE_20261022T164921_200712Z_8bccecd6/boiler_dispatch.csv
[terminal]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_week/S1_ORIGINAL_PERSISTENCE_20261022T164921_200712Z_8bccecd6/terminal_market_audit.json
[evaluation]: ../../eta_factory_thermal_system_operation/eta_heating_networks/results/replay_week/S1_ORIGINAL_PERSISTENCE_20261022T164921_200712Z_8bccecd6/week_000-01_episode_evaluation.json
