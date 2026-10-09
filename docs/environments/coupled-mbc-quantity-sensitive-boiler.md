# Coupled MBC quantity-sensitive Boiler mechanism test

## Scope

Implementation date: 2026-10-09. Validated starting milestone: `66ee28c` on
`feat/forecast-provider-adapter`. This is a reversible **simulation-only mechanism
test**, not controller optimization or a live-deployment authorization.
See the [forecast pilot](coupled-mbc-forecast-pilot.md) and the
[bid-to-action audit](coupled-mbc-bid-to-action-audit.md) for the preceding evidence.

No market clearing, bid generation, forecast model, accounting, other component
mapping, FMU/Modelica asset or live configuration is changed. Feedback can still
change subsequent bids, allocations and other physical responses; this is not
the same as changing those algorithms.

## Configuration and mechanism

The coupled controller accepts `boiler_dispatch_mode` through the existing
ETA-Ctrl `settings.agent` configuration. Allowed values:

- `fixed_temperature` (default/C0): the unchanged 59/74 degC mapping.
- `quantity_temperature` (explicit C1): bounded inverse heat-balance mapping.

The evaluation CLI exposes `--boiler-dispatch-mode` with these exact choices.
Invalid values fail rather than silently selecting a policy. C1 is rejected
unless the unwrapped environment is the coupled `HeatingNetworks` simulation
class. No live configuration enables it. `--boiler-diagnostics` optionally adds
read-only observations to C0; C1 always enables them.

The current `TraderAgent.set_actions()` already returns

```text
P_req_kW = abs(cleared SELL_kWh - cleared BUY_kWh) * 3600 / trading_time_s
T_return_C = T_return_K - 273.15
V_m3_h = V_m3_s * 3600
T_inverse_C = T_return_C + 3600 * P_req_kW / (4180 * V_m3_h)
T_written_C = clip(T_inverse_C, T_baseline_C, 82)
```

`T_baseline_C` is 59 in building mode and 74 in production mode. The factor 4180
is the existing HNHT-MPC volumetric heat-capacity approximation in kJ/(m3 K), not
a new calibrated FMU parameter. The requested power is average power over the
900 s allocated delivery period, not a guarantee of instantaneous delivery.

C1 changes only the Boiler temperature while the existing agent requests ON.
The ON/OFF command is not altered; an OFF command still writes zero temperature.
Pump/valve sequencing, temperature regulation, permission selection and physical
interlocks remain inside the unchanged FMU. No direct modulation, pulse-width
control, minimum-runtime policy, or energy-tracking dispatch is introduced.

## SI observations and diagnostics

The canonical `state_variables.csv` remains unchanged. For instrumented runs,
`evaluate.forecast_environment()` appends the existing schema's read-only rows
to a temporary state file, which is removed when evaluation exits. Only the
return temperature and volume flow become additional agent observations; no
new action or external input is added.

| Python name | FMU variable | Unit |
|---|---|---|
| `diagnostic_CB_return_temperature_K` | `HNHT.CondensingBoilerSystem.WMZ331.heatMeter_Physical.T_Return.T` | K |
| `diagnostic_CB_volume_flow_m3_s` | `HNHT.CondensingBoilerSystem.WMZ331.heatMeter_Physical.volumeFlowRate.V_flow` | m3/s |
| `diagnostic_CB_feed_temperature_K` | `HNHT.CondensingBoilerSystem.temperature.T` | K |
| `diagnostic_CB_selected_on` | `HNHT.CondensingBoilerSystem.selectControlMode.bSetStatusOn` | Boolean |
| `diagnostic_CB_selected_setpoint_C` | `HNHT.CondensingBoilerSystem.selectSetPoint.fSetPoint` | degC |
| `diagnostic_CB_nested_selected_on` | `HNHT.CondensingBoilerSystem.CondensingBoiler.selectControlMode.bSetStatusOn` | Boolean |
| `diagnostic_CB_nested_selected_setpoint_C` | `HNHT.CondensingBoilerSystem.CondensingBoiler.selectSetPoint.fSetPoint` | degC |
| `diagnostic_CB_physical_on` | `HNHT.CondensingBoilerSystem.CondensingBoiler.bStatusOn` | Boolean |

SI units are verified against typed physical outputs in the existing FMU XML.
Selected temperatures use the existing Boiler controller's degC interface.
The older `setPointState.fOperatingPoint` is a temperature alias, **not** a
normalized load fraction. Top-level system status is not substituted for the
new nested physical Boiler status when reporting burner runtime.

An active C1 command records `normal`, `lower_bound_clipped`,
`upper_bound_clipped`, or `fallback`. OFF and C0 commands have their own statuses.
Fallback retains the baseline temperature for missing/invalid/non-finite
inputs, return temperature outside the FMU's 0-80 degC inlet envelope, negative
power request, reverse/zero flow, flow below 0.01 m3/h, or a non-finite inverse.
The low-flow threshold matches the existing MPC translation; it is not claimed
to be a certified minimum pump flow. No epsilon or invented flow is substituted.
Fallback reasons are recorded in the command CSV and emitted as warnings.

## Prespecified comparison and gates

Results directory: `eta_heating_networks/results/EXP-2026-10-09-coupled-boiler-mechanism-v2/`.
Historical pilot and audit results are retained unchanged.

The earlier `v1` attempt retained a successful B0 gate but stopped before its
first instrumented run because ETA-Ctrl requires the temporary StateConfig to
be inside the project root. The temporary file now satisfies that requirement.
In `v2`, the completed B0 and instrumented Persistence runs were retained during
an analysis-only continuation. The original source hashes remain in the
manifest; `analysis_revisions` records the corrected post-hoc analysis. No
completed simulation artifacts or historical reference results were replaced.

1. Run C0/current without extra observations. Require the full episode, written
   actions, market/forecast log and official evaluation JSON to reproduce the
   saved pilot B0 with absolute tolerance 1e-12.
2. Run instrumented C0 for Persistence, Ridge and Oracle. Only the eight named
   readback columns may be added; every original value and official KPI must
   reproduce the corresponding historical forecast variant.
3. Only after those gates, run C1 for the same three providers. Retain the same
   2024-11-01 UTC 24 h window, 180 s control cadence, initial conditions, seed,
   market setup and existing chronologically trained Ridge artifacts.
4. Require identical forecast scores between C0/C1 for each provider, correct
   market-energy-to-power conversion, and agreement between post-hoc endpoint
   integration and the existing 96 Boiler settlement records.
5. Verify mapped temperature after ETA-Ctrl's float32 cast equals the recorded
   action and selected top-level/nested temperature. Verify selected ON equals
   written ON, without equating selected ON with immediate physical status.

The existing official KPI formulas are reused. Power integration uses the
right endpoint of each 180 s interval, excluding reset, as existing settlement
does. Delivery error is physical injection minus absolute net allocated energy;
positive means overdelivery. Relative error is undefined for zero requests.

The episode stores float64 sensor values, while normal controller observations
are cast to float32. Settlement receives those float32 values except for the
terminal sample, which the existing evaluator reconstructs directly from the
episode CSV. The analysis replays this precision boundary when checking the
ledger; it separately retains the float64 physical-energy integral and its
small precision difference. This does not change accounting or KPI formulas.

## Evidence levels and interpretation

- Level 1: forecast MAE/RMSE, retained per agent/product/lead identity.
- Level 2: component market allocation and requested kW.
- Level 3: written and FMU-selected Boiler temperature.
- Level 4: physical Boiler heat flow, energy, status and fuel consumption.
- Level 5: existing system costs, CO2, electricity/gas and temperature KPIs.

Paired comparison CSVs retain 480 transitions and 96 periods. Period counts mean
at least one qualifying transition in that period. Changed forecast exposure
is assigned to each forecast's **delivery window**, including lead time and
forward products, rather than its issue period. Chain associations are not
exclusive bilateral consumer-to-Boiler causal matches.

The primary gate additionally requires that the different power requests yield
different temperatures in a fixed-observation replay. This distinguishes direct
mapping sensitivity from differences produced only by divergent temperature/
flow histories. Comparisons separately count unchanged allocation, lower/upper
clipping and fallback. Saturated pairs do not demonstrate physical insensitivity.

Reaching Level 4 does not require lower cost or prove exact energy tracking.
Broader benchmarking requires more prespecified active windows and review of
saturation, low-flow behavior, transient heat balance and supply quality. Real
write permissions, allowable setpoint rates and complete PLC protections remain
**UNKNOWN**. No real-system deployability claim is made.

## Reproduction

Run from the EFTSO root with a **fresh** result name:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.boiler_comparison --series-name EXP-NEW-coupled-boiler-mechanism --execute
```

Without `--execute`, the runner only preregisters commands and source/model/
reference hashes. `manifest.json`, `baseline_gate.json`, `diagnostic_gates.json`,
`comparison.json`, `report.md`, paired/representative CSVs, and each run's episode,
official evaluation, market log, command diagnostics and period energy errors
retain the machine-readable evidence. Rollback is the default
`fixed_temperature` option; no FMU or market migration is involved.

For an interrupted, partially completed series, `--execute --resume` reuses
only complete runs with identical commands and unchanged runtime/input hashes.
It refuses incomplete run directories, modified runtime inputs, changed
reference artifacts and already completed experiments. Original provenance
and completed raw simulation artifacts remain intact.

## Outcome

**QUANTITY-SENSITIVE BOILER MECHANISM VALIDATED**, for this prespecified
simulation window only. Seven complete 24 h episodes were evaluated: one
unmodified B0 gate and six C0/C1 provider comparisons. Each contains 481 episode
rows, 480 control transitions and 96 completed settlements per network.

### Regression and readback gates

B0 and all three instrumented C0 variants reproduce their historical episode
columns and complete bidding/settlement logs with **maximum difference 0**.
Every corresponding official evaluation JSON is identical. The only additional
episode columns are the eight authorized Boiler readbacks. C0/C1 forecast scores
are identical within each provider, for every selected agent and horizon.

In all six instrumented runs, mapped temperature after the existing float32
action cast equals the written action, the selected system setpoint and the
selected nested Boiler setpoint. Selected system ON equals written ON.
CSV readback analysis uses round-trip float parsing: the ordinary parser had
introduced a 7.1e-15 degC difference in two otherwise identical C1 values.
The fix was analysis-only and retained the completed C1 simulation unchanged.

### Forecast and dispatch comparison

F1 = Persistence, F2 = Ridge, F3 = Oracle. The compact forecast score below
aggregates the same three selected consumers **within the 900 s / lead-zero
product only** (288 forecasts). Per-agent scores and all horizons remain in
`comparison.json` and `per_run/*/forecast_records.csv`.
Boiler BUY allocation is zero throughout; SELL allocation equals requested
energy in this window. Mean power is averaged over all 24 h, including OFF.

| Run | Forecast MAE/RMSE kW | SELL/request kWh | Mean request kW | Delivered kWh | Physical Boiler h | Boiler gas kWh |
|---|---:|---:|---:|---:|---:|---:|
| C0 F1 | 0.337430 / 0.643239 | 154.0302 | 6.4179 | 130.6114 | 9.05 | 136.1878 |
| C1 F1 | 0.337430 / 0.643239 | 205.2380 | 8.5516 | 244.9353 | 16.90 | 253.0324 |
| C0 F2 | 0.190103 / 0.437542 | 153.7204 | 6.4050 | 130.6114 | 9.05 | 136.1878 |
| C1 F2 | 0.190103 / 0.437542 | 205.0823 | 8.5451 | 244.7139 | 16.90 | 252.8138 |
| C0 F3 | 0 / 0 | 149.7671 | 6.2403 | 130.6114 | 9.05 | 136.1878 |
| C1 F3 | 0 / 0 | 199.3889 | 8.3079 | 235.4754 | 16.60 | 243.2059 |

Physical Boiler runtime uses the nested burner status. The unchanged existing
system-level Boiler runtime reports 13.00 h for C0, 17.00 h for C1 F1/F2 and
16.75 h for C1 F3. These are different status signals, not conflicting estimates
or a revision of an official KPI.

| Product duration / lead s | F1 MAE/RMSE kW | F2 MAE/RMSE kW | F3 MAE/RMSE kW | Forecasts per provider |
|---|---:|---:|---:|---:|
| 900 / 0 | 0.337430 / 0.643239 | 0.190103 / 0.437542 | 0 / 0 | 288 |
| 3600 / 0 | 0.395582 / 0.671604 | 0.278108 / 0.483451 | 0 / 0 | 72 |
| 3600 / 3600 | 0.628782 / 1.088124 | 0.437351 / 0.786194 | 0 / 0 | 72 |
| 3600 / 7200 | 0.820184 / 1.377621 | 0.503418 / 0.884139 | 0 / 0 | 72 |

### System KPIs and balancing

Costs, CO2, electricity, gas, efficiency and temperature RMSE retain existing
official formulas and rounding. Temperature RMSE is the repository's one-sided
supply-error metric, not a newly defined symmetric setpoint-tracking metric.
The unchanged supply-limit KPIs report zero violated hours on both networks
in every run. This does not establish protection under untested scenarios.

| Run | HNHT/HNLT heat RMSE K | Electricity consumption/production kWh | Total gas kWh | Overall efficiency % | Cost EUR | CO2 kg |
|---|---:|---:|---:|---:|---:|---:|
| C0 F1/F2/F3 | 0.41 / 3.12 | 156.32 / 84.61 | 438.72 | 61.47 | 55.79 | 110.43 |
| C1 F1 | 0.41 / 2.72 | 108.33 / 60.37 | 469.23 | 71.21 | 51.40 | 109.32 |
| C1 F2 | 0.42 / 2.72 | 108.32 / 60.37 | 469.03 | 71.20 | 51.38 | 109.27 |
| C1 F3 | 0.39 / 2.59 | 109.95 / 71.91 | 500.74 | 71.14 | 52.43 | 112.87 |

Balancing is summed as the absolute component imbalance **per settled period**,
not the absolute net daily imbalance. Existing sign convention remains
`B = (SELL - BUY) - (physical injection - withdrawal)`. Forecast-relevant
consumers are StaticHeating on HNHT and UnderfloorHeating/InnerCapillaryTubeMats
on HNLT. Structural balancing excludes these consumers and the unchanged
Compressor consumer; the latter contributes 19.6493 kWh on HNLT in every run.
System operators follow the existing exclusion from component balancing.
Network BUY/SELL and signed balancing totals remain in `comparison.json`.

| Run | Selected-consumer abs B kWh | HNHT/HNLT gross B kWh | HNHT/HNLT structural B kWh |
|---|---:|---:|---:|
| C0 F1 | 27.6247 | 1419.1395 / 5161.7145 | 1418.5750 / 5115.0051 |
| C1 F1 | 27.6943 | 1078.4251 / 5163.2188 | 1077.7910 / 5116.5093 |
| C0 F2 | 16.1454 | 1418.6372 / 5149.1526 | 1418.0891 / 5113.9061 |
| C1 F2 | 16.0097 | 1078.0794 / 5150.8951 | 1077.6669 / 5115.6486 |
| C0 F3 | 4.6803 | 1410.5539 / 5139.2411 | 1410.3490 / 5115.1164 |
| C1 F3 | 4.6976 | 1265.8920 / 5060.4416 | 1265.6697 / 5036.3170 |

### Primary mechanism gate

Each cell below is the number of **96 delivery periods** with at least one
qualifying 180 s transition. The primary gate additionally requires changed
forecast exposure and quantity sensitivity under the same-observation replay.
This is stricter than merely counting changed actions in diverging trajectories.

| C1 provider pair | Allocation differs | Requested kW differs | Written/selected temperature differs | Physical kW differs | Full primary chain |
|---|---:|---:|---:|---:|---:|
| F1 vs F2 | 68 (70.83%) | 68 (70.83%) | 18 (18.75%) | 85 (88.54%) | 18 (18.75%) |
| F1 vs F3 | 75 (78.13%) | 75 (78.13%) | 32 (33.33%) | 87 (90.63%) | 17 (17.71%) |
| F2 vs F3 | 75 (78.13%) | 75 (78.13%) | 32 (33.33%) | 87 (90.63%) | 17 (17.71%) |

At the **480-transition** level the full primary chains occur 86, 83 and 83
times, respectively (17.92%, 17.29%, 17.29%). Physical differences can persist
after equal commands because of prior state divergence. Period counts overlap
and do not represent independent statistical observations.

Representative command at 02:03 UTC in delivery period 02:00-02:15, with
physical response measured at the following endpoint (02:06):

| Provider | Boiler SELL kWh | P request kW | Written/selected degC | Physical heat kW |
|---|---:|---:|---:|---:|
| F1 | 3.461486 | 13.845943 | 61.847435 | 13.216687 |
| F2 | 3.453471 | 13.813885 | 61.826885 | 13.177209 |
| F3 | 3.449731 | 13.798923 | 61.817295 | 13.158320 |

For the 02:00 lead-zero product, F1 vs F2 forecasts differ, for example,
StaticHeating -0.047020 vs -0.056193 kW and InnerCapillaryTubeMats -0.496970 vs
-1.042072 kW. Negative values denote consumer withdrawal. This is a validated
paired shared-market chain, **not** an exclusive bilateral explanation attributing
the Boiler trade to one of those consumers. The same-observation replay also
confirms that the different requests change the local Boiler temperature mapping.
For F1/F2, 85 of the 86 primary-chain transitions exceed 0.01 kW physical
difference; the finding is not just CSV parsing noise.

### Clipping and loss of sensitivity

Counts use active commanded-ON transitions, not physical burner runtime.

| C1 provider | Active transitions | Normal | Lower clipped | Upper clipped | Fallback | Active temperature range degC |
|---|---:|---:|---:|---:|---:|---:|
| F1 | 340 | 86 (25.29%) | 250 (73.53%) | 0 | 4 (1.18%) | 59-70.0558 |
| F2 | 340 | 86 (25.29%) | 250 (73.53%) | 0 | 4 (1.18%) | 59-70.0039 |
| F3 | 335 | 105 (31.34%) | 225 (67.16%) | 0 | 5 (1.49%) | 59-72.2810 |

All observed fallbacks are reverse/zero/low-flow cases during startup or
re-activation. Missing/non-finite/out-of-envelope guards are covered by tests,
not claimed to have occurred in the runs. Upper clipping is likewise tested
but not exercised in this window.

F1/F2 lose direct differentiation at equal lower bounds in 250 transitions
(51 periods), at equal fallback temperatures in four transitions (four periods),
and at identical allocations in 140 transitions (28 periods). F1/F3 and F2/F3
each have 213 equal-lower-bound transitions (43 periods), two equal-fallback
transitions (two periods), and 105 equal-allocation transitions (21 periods).
No pair loses differentiation at the 82 degC upper bound. Period categories can
overlap when a single delivery period contains both startup and normal control.

### Energy consistency

Physical energy is the net measured Boiler injection integrated at the existing
180 s right endpoints. It is not clipped to positive values or replaced by the
requested quantity. The analysis reproduces the existing controller settlement
precision to maximum **8.9e-16 kWh** in every run. The separate float64 episode
integral differs from that ledger by at most 1.52e-7 kWh per period.

| Provider | Sum absolute period error C0/C1 kWh | Signed daily error C0/C1 kWh | Mean absolute relative error in changed-response periods C0/C1 |
|---|---:|---:|---:|
| F1 | 79.5692 / 45.8431 | -23.4188 / +39.6973 | 52.24% / 23.26% |
| F2 | 79.2325 / 45.7650 | -23.1090 / +39.6317 | 52.21% / 23.22% |
| F3 | 75.3061 / 47.3676 | -19.1557 / +36.0865 | 51.80% / 24.89% |

Each C0/C1 comparison has changed physical response in 88 periods. Relative
errors exclude periods with zero requested energy. Absolute-error sums over
these 88 periods are 79.5690/45.8429, 79.2323/45.7647 and 75.3059/47.3674 kWh,
respectively. All period errors, including zero-request intervals, remain in
`per_run/*/boiler_periods.csv`.

For F1 at 02:00, the unchanged 3.461486 kWh request yields 1.382944 kWh in C0
and 2.424656 kWh in C1: underdelivery changes from -60.05% to -29.95%.
Across the day, C1 still **overdelivers net** by 36-40 kWh. Its lower summed
absolute mismatch is measured against its own, feedback-dependent allocations;
this is not a fixed-request open-loop energy-tracking benchmark.

### Interpretation and next boundary

The intervention reaches evidence levels 1-4: forecast differences propagate
through allocation, quantitative request, selected actuation and physical heat.
Level-5 KPIs also differ, but their direction is not uniformly favorable.
All C1 variants cost less than their C0 counterpart on this day. F3 nevertheless
has the highest C1 cost and CO2, despite perfect forecasts; its CO2 also exceeds
C0. Total gas rises in every C1 variant while electrical consumption falls.
Forecast accuracy therefore does not guarantee better system dispatch.

The mechanism is suitable for **broader prespecified simulation benchmarking**,
with unchanged defaults and separate C0 controls. It is not an optimized
controller or a validated exact-energy dispatch. Required next evidence is more
active seasonal/production windows, robustness to flow/transients, saturation
and supply quality. ON/OFF logic and every other component mapping are unchanged,
but their trajectories can change through closed-loop feedback. No conclusion
about live write permissions, permissible rates or complete PLC protection is
drawn; these remain UNKNOWN.

This runner fixes the 2024-11-01 window, whose 481 production-mode samples are
all zero; its same-observation replay consequently uses the 59 degC baseline.
A fresh series name alone does not select another window. Broader benchmarking
must preregister new timing and update the replay to the actual 59/74 degC mode
before evaluating production windows. The 74 degC lower bound is unit-tested,
not experimentally demonstrated by this single building-mode day.

### Validation and changed files

- New focused tests: **40 passed**.
- Relevant forecast/MBC/market/consumer/accounting/architecture subset:
  **185 passed**.
- Full repository test suite: **808 passed, 0 failed, 0 skipped**; one existing
  external `wetterdienst` Pydantic deprecation warning.
- Ruff over the complete Python package: passed.
- Ruff format check over the complete Python package: **250 files formatted**.
- `git diff --check`: passed; only the existing LF/CRLF advisory on the logging
  test file, not a whitespace failure.
- No commit, staging or push. HEAD remains `66ee28c`.

Exact modified/new source and documentation paths (relative to the repository):

```text
eta_factory_thermal_system_operation/eta_heating_networks/controller/mbc_controller.py
eta_factory_thermal_system_operation/eta_heating_networks/experiments/mbc/evaluate.py
eta_factory_thermal_system_operation/eta_heating_networks/experiments/mbc/boiler_comparison.py
eta_factory_thermal_system_operation/eta_heating_networks/heating_network_utils/action_maps.py
eta_factory_thermal_system_operation/eta_heating_networks/heating_network_utils/boiler_dispatch.py
eta_factory_thermal_system_operation/tests/test_coupled_boiler_dispatch.py
eta_factory_thermal_system_operation/tests/test_hnht_hnlt_mbc_logging.py
docs/environments/coupled-mbc-quantity-sensitive-boiler.md
```

Canonical StateConfig/configuration, shared MBC, HNHT-only benchmark, scenarios,
forecast providers/models, FMU/Modelica assets, live files and the private parent
repository remain unchanged. Generated evidence stays inside the new ignored
result directories and is not staged for Git.
