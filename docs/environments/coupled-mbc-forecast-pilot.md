# Coupled HNHT/HNLT forecast comparison

## Scope and audit

Reference: `511a1b9`, corrected 24 h accounting baseline
`sim_mbc_hnht_hnlt_accounting_20261008_corrected_v1`, 2024-11-01 UTC.
No market, physical-control, accounting, FMU, price, initial-state or tuning changes.
Only three exogenous consumer providers are varied, at the existing ConsumerAgent
forecast -> sign conversion -> demand_prescribed -> demand_pricing boundary.

All six configured consumers currently use `legacy_scenario_window`: future
scenario access, short-product `max(mean, p95) * 1.05`, long-product mean.
This is already privileged future knowledge, not a deployable causal baseline.
The shared ForecastProvider and data-source contracts work unchanged for coupled
consumers. The quantity model still subtracts cleared BUY energy from residual demand.

Selected: StaticHeatingSystem, UnderfloorHeatingSystem, InnerCapillaryTubeMatsSystem.
Static Heating is variable but only about 0.35 kWh/day; HNHT conclusions are weak.
CentralMachineHeatingSystem and CentralMachineSupplySystem are zero in this window.
CompressorSystem is active (positive injection), but deferred: the existing Ridge
provider clips negative-for-consumption output to <= 0. Do not silently use this
model on Compressor or change its physical/market role to accommodate a forecaster.
All controllable/structural components stay outside the forecast intervention.

## Provider semantics

- `current`: canonical configuration verbatim, including heuristics and future access.
- `persistence`: existing last fully completed 60 s observation before issue, constant
  across each horizon; no future observations.
- `ridge`: existing standardized Ridge runtime, separate artifact per selected agent
  and separate direct model per horizon; existing persistence fallback is retained,
  but the comparison rejects any fallback result instead of hiding it.
- `oracle`: existing exact arithmetic future-window mean, non-deployable diagnostic.

Products: (900 s, lead 0), (3600 s, lead 0/3600/7200 s).
The final horizon reaches issue + 3 h. Targets are half-open source windows.
Every forecast pair is logged in raw signed scenario kW; negative withdrawal is
converted to positive market BUY demand without changing the underlying role.

Ridge training: 2024-10-18 inclusive to 2024-11-01 exclusive; 15 min issue stride,
alpha=1, existing eleven load/observed-weather/calendar features. Seven-day lag
history is available before training. All target windows must end by evaluation
start. Feature scalers are fitted on training examples only. No random split or
future weather. The earlier static-heating artifact is NOT reused: its February
2025 cutoff is after this November 2024 evaluation window.

## Execution

```powershell
poetry run python -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_comparison --series-name EXP-2026-10-09-coupled-forecast-v3 --execute
```

Omit `--execute` for an audit/manifest-only run, using a different fresh series name.
The runner refuses an existing result directory. B0 runs first; the complete
episode, official evaluation JSON and market/forecast/settlement log must reproduce
the reference at absolute tolerance 1e-12 before any F1/F2/F3 simulation starts.
Each run is isolated in a sequential simulation subprocess, never live mode.
The evaluator also accepts `--forecast-provider`, repeated `--forecast-agent`, and
`--ridge-model-dir`; default remains `current`, without canonical config edits.
`--results-subdir` supplies the nested result path separately: ETA-Ctrl 0.4
requires separator-free series names. The comparison uses B0/F1/F2/F3 as series
under the experiment's `per_run` directory. A previous v1 startup failed at this
ETA-Ctrl name validation before any simulation; its artifacts remain untouched.
The v2 B0 episode completed and reproduced the reference exactly, but the original
gate implementation then failed while subtracting boolean CSV columns. The gate
now compares numeric differences after conversion to float, covered by a regression
test. v2 is preserved; v3 executes the complete runner with the corrected gate.

Artifacts: candidate_audit.json, manifest.json, baseline_gate.json, models/*.json,
per-run command/config/episode/evaluation/bidding/forecast records, comparison.json,
report.md. Source/config/FMU and model hashes are persisted. Generated results are
local, not committed. The versioned runner and tests reproduce the protocol.
Temporary provider configurations are removed and all four MBC environment
variables restored on success or failure. Canonical JSON files remain unchanged.

The source includes an off-minute timestamp in February 2025, outside this pilot.
Cadence validation covers the required 21 preceding days (training plus lags) and
27 h from evaluation start (24 h decisions plus maximum forecast horizon), not
irrelevant later source data. The source is not repaired or resampled.

## Metric boundaries

Forecast MAE/RMSE are reported per agent and aggregated only within identical
(duration, lead) horizons. Truth is the raw scenario mean, not the residual bid.
The unchanged 180 s physical integration can differ from the 60 s source mean.
No pooling across horizons is used to claim a single universal forecast score.

Settlement metrics use completed 900 s periods, including the terminal interval,
without double-counting forward products. For each network, BUY and SELL are
positive magnitudes. B = (SELL - BUY) - (physical injection - withdrawal).
Gross balancing is sum(abs(B)) per component and period, not abs(daily net B).
Market-wide cleared BUY/SELL include the buffer-based system operators. Gross
component balancing follows the existing logger and excludes those operators.
Forecast-consumer balancing uses the SAME selected three agents in all variants,
including B0. Structural agents and unchanged consumers are separately identified.

Official saved cost/CO2/energy/security KPIs and rounding are reused unchanged.
Temperature MAE uses the existing RMSE one-sided deficit/excess error and full
episode scope; it is a supplementary metric, not a changed KPI definition.
Runtime is physical ON duration at 180 s, excluding reset, not mean ON-period length.
HP runtime uses physical compressor status, not the top-level requested status.
One-day evidence is a pilot, not a causal generalization or proof of ML superiority.

## Validated pilot results (2026-10-09)

Results: `eta_heating_networks/results/EXP-2026-10-09-coupled-forecast-v3/`.
All four 24 h runs completed: 481 rows, 164 columns, 96 settled intervals per
network and 504 forecast/target pairs per variant. No selected-provider fallbacks.
B0 reproduced the reference episode and market log with maximum difference 0.0;
official evaluation JSON was identical. ALL variants' physical episode data are
also exactly identical to B0, including actions, physical states and consumption.

| Variant | MAE 900/0 kW | RMSE 900/0 kW | Selected-consumer abs. B kWh | Change vs B0 |
|---|---:|---:|---:|---:|
| B0 current | 0.339176 | 0.595304 | 24.179865 | 0.00% |
| F1 persistence | 0.337430 | 0.643239 | 27.624719 | +14.25% |
| F2 Ridge | 0.190103 | 0.437542 | 16.145446 | -33.23% |
| F3 Oracle | 0.000000 | 0.000000 | 4.680294 | -80.64% |

Scores above are the 900 s / lead 0 horizon only. All four horizon identities and
per-agent scores are retained in `comparison.json` and `forecast_records.csv`.
Ridge has lower aggregated MAE/RMSE than Persistence at every tested horizon;
B0 already has zero error on all 3600 s horizons. No cross-horizon score is used.

| Variant | HNHT selected B | HNLT selected B | HNHT structural B | HNLT structural B |
|---|---:|---:|---:|---:|
| B0 | 0.177896 | 24.001969 | 1410.348985 | 5091.020898 |
| F1 | 0.564487 | 27.060232 | 1418.575048 | 5115.005057 |
| F2 | 0.548168 | 15.597278 | 1418.089070 | 5113.906094 |
| F3 | 0.204903 | 4.475391 | 1410.348985 | 5115.116423 |

All quantities in this table are component/period absolute balancing in kWh.
Unchanged Compressor balancing remains separate at 19.649253 kWh in all variants.

Common official KPIs: total costs 55.79 EUR; CO2 110.43 kg; electrical consumption
156.32 kWh; gas 438.72 kWh; HNHT RMSE 0.41 K; HNLT heating RMSE 3.12 K; cooling
excess RMSE 0 K. Supplementary one-sided MAE: 0.039375 / 2.272831 / 0 K.
Physical runtimes: HP 12.85 h; CHP1 6 h; CHP2 15 h; boiler 13 h; HEX/HVFA/OCTM
24 h; VSI 15 h. All changes in these physical/system metrics are zero.

### Interpretation

1. Better forecasts reduce selected-consumer balancing in aggregate here: Ridge
   is 41.55% below Persistence, Oracle 80.64% below B0. This is not a universal
   monotonic relation. Static Heating's Oracle B is slightly ABOVE its B0 B;
   Ridge's UFH B exceeds Persistence's, while ICTM provides the largest benefit.
2. Lower forecast error does NOT reduce total system balancing versus B0.
   HNHT/HNLT gross B changes are +0.575%/+0.282% for Ridge and
   +0.0019%/+0.0890% for Oracle. Counterparty/structural allocations shift as
   consumer allocations improve, without a physical energy change.
3. Costs do not change, including the underlying identical physical episode.
4. CO2 does not change; no emissions-saving claim is supported by this pilot.
5. Temperature quality does not change. Cooling excess is zero, not evidence of
   a representative cooling-mode comparison; this is a heating-window pilot.
6. No physical component dispatch changes, although bids and market allocations do.
7. Oracle materially improves local balancing, NOT energy/system KPIs. It is an
   upper-bound information diagnostic, not an optimized-dispatch upper bound.
8. Downstream allocation-to-action sensitivity, rather than lack of a better
   forecaster alone, is the likely physical-KPI limitation in this window. The
   unchanged `MBCComponentActionAdapter` selects ON/OFF and fixed mode-dependent
   temperature setpoints; different cleared magnitudes need not change them.
   The evidence proves invariance in these four runs, not invariance for every
   scenario or a demonstrated defect requiring a controller change.

F1/F2 are causal for the SELECTED providers, not proof that the entire controller
is deployable without future information: unchanged consumers such as Compressor
retain the privileged current heuristic for a fair fixed intervention.

The final market-total review changed only post-hoc summaries to include system
operators in BUY/SELL. Simulations were NOT repeated or modified for this review.
`analysis_provenance.json` records the final analysis code/artifact hashes while
`manifest.json` retains the implementation/input hashes used for execution.
`refresh_saved_analysis(root)` can rederive the summaries from saved logs after
verifying input hashes, without changing episode, KPI or market-log artifacts.
