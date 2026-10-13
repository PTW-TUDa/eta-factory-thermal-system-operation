# EFTSO visualization architecture and data availability audit

Audit date: 2026-10-13. Branch: `feat/forecast-provider-adapter`.
Inspected HEAD: `1df0fb78369411ab9933036bf6b4cee7668ed1ec`.
The initial working tree was clean. This is an audit and proposed design, not an
implemented visualization package. No production code, configuration, FMU,
scenario, result artifact, controller, metric, or live-system file was changed.
No simulation, commit, push, or remote tracking upload was performed.

## 1. Executive recommendation

Build a small, offline Matplotlib layer under `utils/visualization/`, using
explicit data and lightweight typed metadata. Keep native episode, market,
forecast and training files; normalize only the selected views needed by a
figure. Put HNHT/HNLT column mappings and experiment selection in the use cases,
not in shared plot functions. Reuse the existing evaluation result dataclasses
and existing metric definitions rather than creating a second evaluation engine.

The first implementation should produce forecast/horizon comparisons,
network-specific allocation and balancing, a synchronized decision-chain figure,
dispatch/temperatures, and the existing C0/C1 Boiler mechanism comparison.
An interactive explorer and RL training adapters can follow later.

The most important findings are:

- Much of the required data already exists. The completed forecast v3 experiment
  has B0/F1/F2/F3 episodes, market logs, forecast records, official KPIs and
  provenance. The bid-to-action v4 audit and Boiler v2 comparison add decision
  traces and mechanism evidence.
- Existing renderers are mainly large diagnostic Matplotlib figures, not a
  consistent publication API. There is no centralized style file, Plotly/
  Seaborn implementation, animation system or standalone dashboard in the
  searched project sources.
- The inherited bidding plotter does not filter `market_id` or `record_type`.
  It is not safe to apply unchanged to coupled logs: HNHT/HNLT and terminal
  settlement records can be mixed. Its normalization also mutates its input.
- REQUESTED, WRITTEN, SELECTED and PHYSICAL must remain distinct. The v4 audit
  reconstructs requests offline; they are not raw saved controller requests.
  Runtime selector observations are complete for HP and, in the Boiler
  experiment, CB, but not for all components.
- Individual order prices, full order books, bilateral matching and calibrated
  SOC are not present in the inspected pilot artifacts. Do not synthesize them
  from aggregate price bounds, temperatures or allocations.
- B0 is a future-informed heuristic, not a causal baseline. Better forecasts
  in the completed C0 pilot change market quantities and consumer balancing,
  but all four physical episodes are identical. A figure should reveal this
  boundary, not imply a physical benefit that was not observed.
- Coupled MBC is not RL. Existing RL recorders, dataset plots, W&B callbacks,
  TensorBoard settings and IQL critic diagnostics are separate capabilities.
  No local NPZ, IQL history, TensorBoard event or `progress.csv` artifact was
  found beneath `eta_factory_thermal_system_operation/` during this audit.

Related validated documentation, rather than duplicated experiment protocols:
[forecast pilot](coupled-mbc-forecast-pilot.md),
[bid-to-action audit](coupled-mbc-bid-to-action-audit.md),
[quantity-sensitive Boiler](coupled-mbc-quantity-sensitive-boiler.md),
[market logging](hnht-hnlt-mbc-market-logging.md), and
[physical accounting](mbc-physical-energy-accounting.md).

## 2. Existing visualization infrastructure

Paths in this section are relative to `eta_factory_thermal_system_operation/`.
Dependencies: M = Matplotlib; P = pandas; N = NumPy. Reusability concerns the
plotting idea/helper, not importing an entire use-case module into shared code.

| ID | File and implementation | Input / controller coverage | Output | Reuse and limitations | Quality / dependencies |
|---|---|---|---|---|---|
| R1 | `eta_hnht_only/hnht_utils/render.py`: `MetricRender.render_hnht_only_evaluation_metrics` | Nested metric dictionaries containing value/unit; any HNHT controller | A4 PDF KPI tables | Generic table rendering can move; name/path are HNHT-specific | Report, M |
| R2 | Same: `Plotter.render_hnht_only_sim_episode` / `render_hnht_only_live_episode` | HNHT episode DataFrame, start/duration/sampling; RBC/MPC/MBC/RL episodes with the required columns | Large multipanel status, temperatures, powers, prices, rewards/costs, consumer loads | Extract small panels; hard-coded HNHT columns, fixed colors, global Agg setup; live renderer is not a permission to run live | Debug, M/P/N |
| R3 | Same: `render_hnht_only_real2sim`, `render_minimal_hnht_only_real2sim` | Paired real/simulation episodes | Detailed or compact status and buffer/VSI temperature comparisons | Compact composition is a useful paper template; observation names and typography are use-case-specific | Compact version paper-oriented, M/P/N; Calibri settings |
| R4 | Same: `ComparisonPlotter.render_bar_plot` | Nested evaluation dictionaries and metric selection | Grouped variant KPI bars | Reuse bars/labels; remove fixed `conventional` baseline, validate units, preserve unavailable values | Potential paper basis, M/N, 300 dpi |
| R5 | `eta_heating_networks/heating_network_utils/render.py`: `MetricRender`, `Plotter.render_heating_networks_sim_episode`, `_plot_status`, `_plot_binary_signals`, `_plot_temperatures` | Coupled episode/start/duration/sampling | 13-panel status, storage/network temperatures, permission/mode, net electric/gas power, price and heat meters | Useful panel primitives, but hard-coded network/component groups, old HNHT metric-table name and reconstructed timestamps | Debug, M/P/N, 150 dpi |
| R6 | `eta_hnht_only/evaluation/plot_bidding_log.py`: `plot_bidding_log`, `_plot_four_row_global`, `_plot_four_row_agent`, `_plot_stacked` | Aggregate bidding CSV; product/lead filter | Clearing price, submitted/matched volumes, supplier stacks, per-agent bid/allocation/share PNGs | Strong basis after market/record filters and copy-safe normalization; no raw price/order visualization | Debug/report, M/P/N, 150 dpi; dual axis in agent share panel |
| R7 | Same: `resolve_mbc_bidding_log_csv`, `maybe_render_mbc_bidding_plots_after_episode` | Result path/run info/environment variable | Locate log and create global/agent plots after episode | Reuse result resolution concept. Coupled callback can run before terminal reconstruction is appended; final offline postprocessing is safer | Artifact integration, P/M |
| R8 | `eta_hnht_only/evaluation/evaluate_episode_over_time.py`: `calculate_metrics_over_time`, `plot_metrics_over_time` | Episode CSV + run info; metric-over-time CSV | Prefix metrics, episode traces/means, CV, tables in PDF | Reuse finite-value and ensemble ideas; separate metric calculation. HNHT evaluator, initial-state scenario code, very large pages and dual CV axis are not generic | Diagnostic report, M/P/N; module also imports EtaCtrl |
| R9 | Both use cases' `data/plot_scenario_data.py`: `load_timeseries`, `plot_dataframe`, `select_last_days` | Semicolon/decimal-comma scenario CSV with `Time (UTC)` | Per-column time-series PDF | Functions substantially duplicated; generic time-series selection is reusable; titles are raw columns, units not explicitly mapped | Data QA, M/P |
| R10 | `eta_hnht_only/data/validation/validate_volume_flow_hex1.py`: `FleximPlotter.render_flexim_comparison` | Episode plus FLEXIM measurements | Status, flow and heat-meter comparisons, invalid-period shading | Reuse measured-vs-sim panels/shading; legacy dot-named observations and a module-level correction factor bind this to its original test | Debug/validation, M/P/N |
| R11 | `utils/fmu_parameter_identification/fmu_parameter_identification.py`: `_plot_predictions`, `_plot_results`, `_plot_simulation_results` | Output arrays, real observations, fit/simulation metrics | Before/after or simulation-vs-real output panels with RMSE annotations | Reuse generic comparison rendering only; do not import optimization/FMU execution into a plotting adapter | Validation, M/N, 300 dpi; generic but missing per-axis units |
| R12 | `eta_hnht_only/experiments/rl/qrdqn/inspect_dataset.py`: `plot_actions`, `plot_observations`, `_plot_sample` | NPZ/replay Dataset with actions and named observations | Discrete counts or continuous histograms, multipage observation PDF | These plotting helpers are mostly generic and handle empty actions; deterministic downsampling. File loading may support pickle: never load untrusted pickle | Dataset QA, M/N, 180 dpi |
| R13 | `eta_hnht_only/experiments/rl/iql/analyze_dataset.py`: `summarize_dataset`, `_plot_actions`, `_plot_observations`, `_plot_episodes` | `OfflineDataset` | Action/observation/episode length and return distributions, JSON/PDF | Generic distributions reusable; decoded 81-action CHP/CB/VSI labels require HNHT action-map adapter. Dataset frequencies are not policy probabilities | Dataset QA, M/N |
| R14 | `eta_hnht_only/experiments/rl/iql/data_sources/real_world/plot_eneffco_data.py`: `create_eneffco_report`, `create_catalog_report`, `missing_intervals`, `_plot_column` | DatetimeIndex data, signal catalog units/notes, raw/cleaned data, error masks | Per-signal PDF, missing/outlier intervals and transition-exclusion summary | Best existing unit-aware data-quality pattern; extract generic pieces, keep catalog/parser in adapter. Dense series rasterized inside PDF | Data QA, M/P/N; tested helpers |
| R15 | `utils/evaluation_utils/results.py`: `EpisodeResult`, `EvaluationResult`, `MetricSummary`, `aggregate_metrics`, `metrics_with_nulls` | Durable local metric records and context | JSON reports, mean/population std/count/excluded | Reuse these contracts. `flatten_metrics` alone drops unit metadata; retain native metric leaves when plotting | Generic non-plot infrastructure |
| R16 | `utils/evaluation_utils/runner.py`: `EvaluationRunner`, `EvaluationOutput`, `EvaluationCallback` | Explicit EtaCtrl experiment + scenario | Saved results before optional callbacks; independent plot/CSV switches | Existing callback ownership is suitable; offline plotting must also accept saved `EvaluationResult.load()` without constructing EtaCtrl | Generic orchestration, EtaCtrl |
| R17 | `utils/evaluation_utils/wandb_reporting.py`; `utils/rl_utils/wandb_functions.py` | EvaluationResult / environment episode summaries / SB3 callback | Tracking tables, summaries and training/evaluation reporting | Optional tracking integration, not a local plotting requirement. Keep credentials/run creation outside plotting | W&B/SB3/TensorBoard; remote service optional |
| R18 | `utils/rl_utils/trajectory_recorder.py`; `utils/rl_utils/iql/training.py`, `trainer.py`, `callbacks.py` | Transitions or IQL train/evaluation metrics | NPZ transitions, checkpoint/history JSON, optional W&B | Shared schemas and local history can feed future RL plots; no coupled MBC dependency | Data/logging infrastructure, N/Torch/RL stack |
| R19 | Coupled `experiments/mbc/forecast_metrics.py`, `forecast_comparison.py`, `bid_to_action_audit.py`, `boiler_comparison.py` | Completed pilot episodes/logs/provenance | Forecast tables, JSON/Markdown reports, replay and mechanism CSVs | Existing metric/reconstruction semantics are valuable. These are analysis sources, not already implemented forecast/chain plot functions | Offline analysis plus explicit simulation runners |
| R20 | `eta_hnht_only/hnht_utils/evaluation.py` and coupled `heating_network_utils/evaluation.py`: `EpisodeEvaluator` | Episode DataFrame and sampling/duration; controllers share existing use-case definitions | Nested official KPI and sim-to-real JSON, not figures | Reuse saved value/unit semantics; keep evaluation independent of rendering. HNHT historical unavailable-KPI sentinels are explicitly listed | Metric backend, P/N and shared metric helpers |

Broad source searches included `plot`, `render`, `figure`, `savefig`, Matplotlib,
Plotly, Seaborn, animation, rewards, episodes, markets, forecasts and evaluation.
No dedicated MPC or RBC plotter was found beyond their common episode renderer.
`generate_live_scenario.py` imports Matplotlib date helpers, and IQL `sweep.py`
sets Agg; neither is a separate plotting implementation. No notebook or shared
`.mplstyle` was found in the tracked project inventory.

The lockfile contains Matplotlib 3.10.6 and pandas 2.2.3, but neither is a direct
project dependency in the inspected `pyproject.toml`. Formalizing shared plotting
should declare its direct dependencies in a later implementation change; this
audit does not change dependencies. No Plotly or Seaborn lockfile package exists.

## 3. Evidence sets and comparability

All result paths below are under `eta_heating_networks/results/`.

| Evidence | Directory / artifacts | Meaning and comparability |
|---|---|---|
| E | `EXP-2026-10-09-coupled-forecast-v3/per_run/{B0,F1,F2,F3}/baseline_000-01_episode.csv` | 481 rows: reset + 480 transitions at 180 s. F2 has 163 data columns plus CSV index. All four physical episodes are identical in the validated C0 comparison |
| F | Same per-run `forecast_records.csv`; root `comparison.json`, `candidate_audit.json`, model/config JSON | 504 selected-agent/product/issue records per variant. Three agents, each 96 short-product + 24 each of three hourly horizons |
| M | Same per-run `baseline_bidding_log.csv` | 338 rows: 168 clearing + one terminal reconstruction per network. 96 completed settlement periods per network. F2 has 253 columns |
| K | Same per-run `baseline_000-01_episode_evaluation.json`; root `comparison.json` | Official saved cost/energy/CO2/security/wear metrics with units and rounding; supplementary pilot metrics are identifiable separately |
| A | `bid_to_action_audit_20261009_v4/` | B0/F2/F3 action traces, forecast/component comparisons, allocation sources, representative chains, action contract, sensitivity, summary and provenance. 3,840 component-step rows per trace = 8 x 480 |
| B | `EXP-2026-10-09-coupled-boiler-mechanism-v2/` | C0/C1 for F1/F2/F3, extra CB readbacks, `baseline_boiler_dispatch.csv`, `boiler_trace.csv`, `boiler_periods.csv`, paired comparison CSVs and diagnostic gates |
| H | Existing HNHT-only result directories and holdout scripts | Different use case/configuration and windows. Useful for adapter design; not additional coupled scenarios or automatically comparable to coupled KPIs |
| R | RL recorders/training/reporting code | Capability evidence only: no local training/trajectory artifacts found in the scanned package tree. Remote W&B history was not fetched |

The forecast manifest records status `complete`, evaluation start
`2024-11-01T00:00:00+00:00`, 24 h, sampling 180 s, model/source/FMU hashes and
the original implementation at `511a1b9` with its recorded WIP hashes. Artifact
provenance must remain tied to that run, not relabeled as produced by the current
HEAD. Read saved v4 audit results with their recorded replay provenance; do not
silently regenerate them with a changed action adapter.

Older uninstrumented/accounting-pre-correction directories and failed/partial
forecast v1/v2 directories remain present. Directory existence is not proof of
completion or comparability. Use gates, manifests, expected transitions and
source hashes to build an explicit experiment cohort.

## 4. Time, sign and stage contracts

### 4.1 Time alignment

1. Physical episode row 0 is reset. Transition i uses row i, writes an action
   and returns row i+1. Assign observation endpoint `i * dt` by row ordinal,
   and action interval `[i * dt, (i+1) * dt)` using the preceding observation.
   Validate the reset convention before applying this adapter to another run.
2. The legacy episode `hour` is clock-of-day, not a reliable elapsed axis. In
   this episode its first values are 0, 0, 0.05, 0.10 and the final value is
   23.95 despite 480 completed transitions. Never use it as the join key.
3. Market `time` is elapsed seconds. `scenario_time` and forecast `issued_at_s`
   use the scenario-origin seconds; the first issue is 7,178,400 s, not 0.
   Convert using the recorded scenario offset, then add evaluation-start UTC.
4. Forecast identity is `(variant, network, agent, issued_at_s,
   product_duration_s, lead_time_s)`. The half-open target is
   `[issue + lead, issue + lead + duration)`. Preserve both issue and delivery
   views. The three hourly leads are 0, 3,600 and 7,200 s; maximum reach is 3 h.
5. A 3,600 s trade is a full-product quantity. Existing accounting distributes
   it across four 900 s delivery slots. Sum allocated portions at delivery time,
   not overlapping full-product bids and current-period settlement together.
6. Settlement fields on a short-product clearing row describe the PREVIOUS
   900 s interval. Select non-null settlement bounds and key by
   `(variant, market_id, settlement_start_s, settlement_end_s)`; there is no
   separate `record_type=settlement` in this log. Include the final
   `terminal_reconstruction` row for each network, but not as another clearing.
7. Command time t and physical endpoint t+180 s are paired but not simultaneous
   measurements. Label interval powers/readbacks accordingly. Use explicit
   phase offsets, never an unexplained nearest-timestamp merge.
8. Forecast truth is a 60 s scenario-window arithmetic mean. Physical and
   settlement energy use 180 s endpoint samples. Oracle can have zero raw
   forecast error and nonzero balancing without a plotting or forecast defect.

For sample-derived diagnostics, exclude reset from interval integration; preserve
the existing evaluator's scope when displaying official KPIs. The current
evaluator also reports `completed_fraction=99.79` for these complete episodes:
do not discard them on that percentage alone or alter the KPI here. The current
status renderer constructs an extra mesh endpoint; a future adapter should use
480 intervals, not turn 481 state observations into 481 operating intervals.

### 4.2 Market and physical semantics

- BUY/SELL columns are positive magnitude kWh, not signed heat meters.
  Trader `cleared_energy_pos` means SELL and `_neg` means BUY.
- Ordinary component balancing is
  `(SELL - BUY) - (physical injection - withdrawal)` in kWh. A positive balance
  is an injection shortfall / excess withdrawal relative to the market position.
  Negative balance is the converse. Gross balance is the sum of absolute
  component-period balances, not the absolute daily net.
- Use market-specific HP/HEX billing. HP supplies HNHT and withdraws HNLT heat;
  HEX withdraws HNHT and supplies HNLT. Their settlement logs repeat both
  real-energy fields on each connected-market row. Select the relevant side;
  those repetitions are not independent measurements of two networks.
- HP sink energy is integrated heat-meter magnitude; source energy in existing
  accounting is `max(sink heat energy - electric energy, 0)`. This is an
  accounting-derived quantity, not a separately logged physical source meter.
  HEX uses equal transferred magnitudes for the two market sides; do not turn
  this accounting assumption into measured heat-loss evidence.
- VSI/HVFA and the passive buffer system operators use the existing thermal
  energy proxy `C / 3600 * delta((T_upper + T_lower) / 2)`, with C in kJ/K.
  Increasing temperature means charging/market withdrawal. Their settlement
  energy is not an integrated WMZ heat-meter measurement. A separate meter plot
  can characterize transfer, but must not be relabeled as the logged storage
  accounting quantity. Configured capacity/model calibration remains a limitation.
- `settled_balancing_price_*` and `interval_balancing_price_*` are EUR/kWh.
  Although their internal source is named `cost_balancing_energy_*`, Trader
  billing divides cost by energy; HP/HEX store the selected price directly.
  A monetary balancing amount would be energy x price, not the price column.
  Final reconstruction has unavailable prices; do not fill them with zero or
  claim a complete settlement-cost total from it.
- Clearing prices are EUR/kWh and are NaN for no matched quantity. A missing
  price does not mean free heat. Do not zero-fill it.
- Raw consumer forecast kW uses the scenario sign; selected consumers withdraw
  heat with negative raw values. `predicted_market_demand_kw` is positive BUY
  demand after conversion. Compressor is a signed injection consumer and is
  excluded from this initial consumption-oriented forecast intervention.
- Electrical/gas observations are instantaneous kW, not cumulative kWh.
  Electrical generation can be negative; gas consumption is positive. Respect
  the recorded `physical_measurements` mapping for meter polarity, particularly
  storage and OCTM. Do not infer a sign from the class name `converter`.
- Temperature commands have mixed units: HP written setpoint is K; most other
  thermal component setpoints are degC. Requests in kW are not equivalent to
  written temperature values. Boolean command/status is yet another quantity.

State-variable CSVs do not contain a dedicated unit column in this setup. Derive
units from FMU/Modelica metadata, scaling, configuration contracts and existing
evaluation conventions. Attach that evidence to SignalSpec rather than guessing
units from a column name.

## 5. Data availability matrix

Resolution: S = 180 s state/transition; P = 900 s settlement; H = product issue
(900 or 3,600 s, separate lead); T = training step/episode, not wall-clock.
Comparison: Y = directly with matching manifest/identity; J = needs join,
conversion or phase alignment; N = absent/not applicable. Stage `derived` is
explicit analysis, not a physical sensor. NaN entries must retain their meaning.

| Semantic signal | Exact column/key or explicit column rule | Unit / resolution | Source / experiments | Stage / network | Comparison / missing semantics |
|---|---|---|---|---|---|
| Actual forecast target | `actual_raw_kw` | kW / H | F | Scenario-window truth / agent network | Y; unavailable truth cannot be replaced by 0 |
| Raw point forecast | `predicted_raw_kw` | kW / H | F | Forecast / network | Y; preserve withdrawal sign |
| Converted market demand | `predicted_market_demand_kw`; `forecast_market_demand_kw_<agent>` | kW / H | F/M | Agent input / network | J; raw and market signs differ |
| Forecast error | `error_kw`; `mae_kw`, `rmse_kw` in `forecast_scores` | kW / H | F/root comparison | Derived / agent/horizon | Y only within identical duration/lead |
| Forecast metadata | `provider`, `model_version`, `status`, `information_cutoff_s` | text/s / H | F | Forecast provenance | Y; fallback/status is not a numeric score |
| Issue/target identity | `issued_at_s`, `target_start_s`, `target_end_s`, `product_duration_s`, `lead_time_s` | s / H | F | Decision/delivery clocks | J, scenario-origin offset required |
| Uncertainty | No quantile/variance columns in pilot forecast records | absent | F | Forecast | N; point models do not justify prediction bands |
| Exact residual-model input/output | Not persisted as distinct intermediate fields | kW/kWh / H | Shared Consumer trade code | Internal decision | N; bids alone do not identify clamp/allocation intermediates |
| Submitted BUY/SELL | `buy_bid_<agent>`, `sell_bid_<agent>` | kWh / H | M; clearing rows | Submitted product / market_id | Y; filter connected agents and product identity |
| Cleared BUY/SELL | `cleared_buy_<agent>`, `cleared_sell_<agent>` | kWh / H | M; clearing rows | Market allocation / market_id | Y; nonnegative magnitudes |
| Total submitted supply/demand | `total_sell_qty`, `total_buy_qty` | kWh / H | M | Market | Y; not actual system consumption |
| Total matches | `total_cleared_qty`, `total_cleared_buy_qty`, `total_cleared_sell_qty` | kWh / H | M | Market | Y; BUY/SELL sides are not additive physical delivery |
| Clearing price | `clearing_price` | EUR/kWh / H | M | Market | Y; NaN on no trade |
| Aggregate price bounds / counts | `max_buy_price`, `min_sell_price`, `n_buy_orders`, `n_sell_orders` | EUR/kWh/count / H | M | Market | Y; do not infer agent prices or complete curves |
| Raw orders / bilateral trades | Not persisted; live-in-memory order book exists | absent | Shared Market | Market decision | N; per-order ID/price/MAR/counterparty need logging |
| Settlement identity | `settlement_start_s`, `settlement_end_s`, `settlement_status`, `record_type`, `market_id` | s/text / P | M | Completed delivery period / network | J; non-settlement rows intentionally blank |
| Delivered-period cleared volumes | `settled_buy_<agent>`, `settled_sell_<agent>` | kWh / P | M | Allocation ledger / network | J; already distributed forward products |
| Physical ledger magnitudes | `settled_real_energy_pos_<agent>`, `settled_real_energy_neg_<agent>` | kWh / P | M | Integrated/derived physical ledger | J; HP/HEX require relevant network side |
| Signed component balance | `settled_balancing_energy_<agent>` | kWh / P | M | Billing / network | Y after period filter; terminal energy is available |
| Signed market balance | `settled_balancing_positive`, `settled_balancing_negative` | kWh / P | M | Aggregate billing / network | Y; negative sum remains negative |
| Balancing price | `settled_balancing_price_<agent>` | EUR/kWh / P | M | Billing / network | J; final `reconstructed_no_price` unavailable |
| Selected vs structural balancing | `forecast_consumer_balancing_kwh`, `structural_balancing_kwh`, `unchanged_consumer_balancing_kwh`, `component_balancing_absolute_kwh` | kWh / run | K comparison markets | Derived fixed cohorts / network | Y; operators included in cleared totals but excluded from component gross balance |
| Allocations by source product | `allocation_sources.csv`: `market`, `component`, `side`, `issue_s`, `duration_s`, `lead_s`, `delivery_s`, `allocated_slot_kwh` | kWh / P | A | Reconstructed delivery ledger / network | J; cannot claim bilateral matching |
| Local requested actions | `requested_on`, `requested_power_kw`, `requested_loading` | Boolean/kW / S | A `action_trace_*` | REQUESTED, replayed | J; normal episode does not save raw requests |
| Original Boiler requests/mapping | `requested_power_kw`, `mapped_temperature_c`, `inverse_temperature_c`, `reason`, `status` | kW/degC/text / S | B dispatch CSV | REQUESTED/adapter decision | Y within C0/C1; not automatically available for all components |
| Written actions | `written_on`, `written_setpoint`, `written_loading`; native `<prefix>_control_bSetStatusOnAlgorithm`, `<prefix>_setSetPoint_fSetPointAlgorithm`, storage `<prefix>_localSetParameters_bLoadingAlgorithm` | Boolean/K or degC / S | E/A/B | WRITTEN / component | J; row i+1 / float32 cast, mixed setpoint units |
| Algorithm mode | `<prefix>_control_bAlgorithmModeActivated` for all eight components | Boolean / S | E/A/B | Selection prerequisite | Y; activation is not permission or actual operation |
| Network permission | `Strategy_localState_bAlgorithmPermission_HNHT`, `_HNLT` | Boolean / S | E | Interlock/permission / network | Y; not a command |
| HP selected top-level ON | `diagnostic_HP_internal_top_selectControlMode_bSetStatusOn` | Boolean / S | E/B/A | SELECTED | J; differs from compressor physical status |
| HP nested selected ON/T | `diagnostic_HP_internal_heatPump_selectControlMode_bSetStatusOn`, `diagnostic_HP_internal_heatPump_selectSetPoint_fSetPoint`; A `nested_selected_on`, `selected_setpoint` | Boolean/K / S | E/A/B | SELECTED | J; annotate nested level |
| HP physical ON / operating point | `diagnostic_HP_internal_physical_bStatusOn`, `_physical_fOperatingPoint` | Boolean/fraction / S | E/A/B | PHYSICAL | J; delayed OFF/ON is possible |
| HP flow sequence / interlocks | `diagnostic_HP_internal_*`: systemFlowControl, automatic/algorithm component commands, source/sink mass-flow, temperatures, limits | Boolean, kg/s, K or s / S | E/B | Internal/physical diagnostics | J; units from FMU/model and scaling evidence per signal, not one unit for prefix |
| CB selected and physical readbacks | `diagnostic_CB_selected_on`, `_selected_setpoint_C`, `_nested_selected_on`, `_nested_selected_setpoint_C`, `_physical_on` | Boolean/degC / S | B only | SELECTED / PHYSICAL | J; missing in F is genuinely unavailable, not 0 |
| CB inverse-control inputs | `diagnostic_CB_return_temperature_K`, `_volume_flow_m3_s`, `_feed_temperature_K` | K/m3/s / S | B | PHYSICAL/input | J; display conversion only |
| VSI selected ON | `HNHT_VSIStorageSystem_controlState_bStatusOn`; A `selected_on` | Boolean / S | E/A | SELECTED by FMU valueReference alias evidence | J; not general inference from status |
| HVFA selected loading | `HNLT_HVFASystem_bLoading`; A `selected_loading` | Boolean / S | E/A | SELECTED loading alias | J; selected ON/T still missing |
| Other selected commands | No full runtime selected ON/setpoint for CHP1/2, OCTM, HEX, or HVFA ON in F/A | absent | E/A | SELECTED | N; never substitute written values or physical status |
| System ON/status | `<prefix>_controlState_bStatusOn`; CHP `<prefix>_CHP_bStatusOn` | Boolean / S | E | Control/system state or component state | J; CB system ON is not burner ON |
| Component thermal powers | WMZ heat-flow columns in next table | kW / S | E | PHYSICAL / meter network | Y; integrate endpoint samples only when needed |
| Component electrical powers | `HNHT_CHP{1,2}System_P_el`, `HNHT_HNLT_HeatPump1System_P_el`, pump `*_P_el` | kW / S | E | PHYSICAL | Y; generation negative, consumption positive |
| Gas powers | `HNHT_CHP{1,2}System_P_gas`, `HNHT_CondensingBoilerSystem_P_gas` | kW / S | E | PHYSICAL | Y; not interval/cumulative energy |
| Net system powers | `electricity_consumption`, `gas_consumption`; `eta_without_hnht_hnlt_electric_power` separately | kW / S | E | Modeled system net / exogenous factory input | Y; scope must be labeled |
| Network temperatures | `HNHT_localState_f{Lower,Mid,Upper}Temperature`, `HNLT_localState_f{Lower,Mid,Upper}Temperature` | degC / S | E | PHYSICAL / network | Y; targets depend on production and heating mode |
| Storage temperatures | `HNHT_VSIStorageSystem_VSIStorage_localState_f{Lower,Mid,Upper}Temperature`, `HNLT_HVFASystem_localStorageState_f{Lower,Mid,Upper}Temperature` | degC / S | E | PHYSICAL / storage | Y; temperature profile, not calibrated SOC |
| Storage/buffer energy proxy | Configured `heat_capacity` and upper/lower temperatures; resulting `settled_real_energy_*` | kWh / P | M/E plus saved agent config | Derived temperature-change energy / network | J; C/3600 times mean upper/lower temperature change, not meter integration or true SOC |
| Storage direction | `HNHT_VSIStorageSystem_localState_bLoading`, `HNLT_HVFASystem_bLoading` plus ON | Boolean / S | E | State/selected direction | J; do not call ON-with-zero-flow energy transfer |
| Production/heating mode | `bProductionModeActivated`, `bHeatingModeActivated` | Boolean / S | E | Exogenous operating condition | Y; derive targets using existing evaluator |
| Temperature error | `absolute_temperature_error`; saved `security_of_supply.*_rmse`; pilot `*_mae_k` | K / S or run | E/K | Existing one-sided deficit/excess metric | J; not symmetric tracking RMSE |
| Prices/remuneration | `price_electricity_00h`, `price_gas_00h`, `feed_in_tariff`, `chp_remuneration_self_consumption` | EUR/kWh / S | E | Exogenous economic inputs | Y; market clearing price is separate |
| Emission factors | `electricity_CO2_intensity_gCO2_per_kWh`, `gas_CO2_intensity_gCO2_per_kWh` | gCO2/kWh / S | E | Exogenous factors | Y; convert g to kg explicitly |
| Official costs/CO2/energy | K `costs.*`, `CO2_emissions.*`, `energy_efficiency.*` value/unit leaves | EUR, kgCO2, kWh, % / run | K | Official aggregate | Y; preserve evaluation scope/rounding |
| Runtime/security | K `wear_and_tear.*`, `security_of_supply.*`; pilot `*_runtime_h` | h/count/% / run | K | Existing KPI or supplementary duration | J; mean run length differs from total runtime |
| First collapse / variant deltas | A `first_stage`, `collapse_location`, `allocation_changed`, `request_changed`, `written_changed`, `forecast_delta_kw`, `max_allocation_delta_kwh` | text/Boolean/kW/kWh / H or S | A | Derived comparison | Y for B0/F2/F3; keep forecast and component cohorts separate |
| Boiler delivery/error | B `boiler_periods.csv`: `requested_energy_kwh`, `delivered_kwh`, `delivery_error_kwh`, `absolute_error_kwh`, `relative_error` | kWh/fraction / P | B | Derived request/delivery | Y; relative error NaN when request is zero |
| Real SOC | No calibrated SOC field in inspected pilot episodes | absent | E | Physical/estimated state | N; a temperature proxy needs an explicit label/model |
| Edge-case event schedule | No matched coupled fault/degradation scenario/event artifact among completed F/A/B cohorts | absent | F/A/B | Event provenance | N; observed clipping/status is not proof of an injected outage |
| RL transitions | Recorder NPZ `actions`, `rewards`, `terminated`, `truncated`, `observations::<name>`, `next_observations::<name>`, metadata | action unit/reward / transition | R code; no local artifact | RL request/state, not automatically FMU selected | N locally; recorder provides no universal UTC timestamp |
| RL training metrics | IQL `*.history.json`: `step`, losses, `policy_entropy`, `q/*`; SB3 TensorBoard when configured | dimensionless/reward / T | R code; no local artifact | Training | N locally; depends on algorithm/logger |

### 5.1 Component physical evidence and selection boundaries

All heat/power columns below are instantaneous kW. Network direction follows the
validated accounting, not raw-meter sign alone. Native prefixes are shown in full
where the meter identity matters; `prefix` in status/action rules is the system
prefix associated with that row.

| Component | Thermal meter / physical side | Market/physical interpretation | Electrical/gas / selector availability |
|---|---|---|---|
| CHP1 | `HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate` | HNHT injection; SELL magnitude | `HNHT_CHP1System_P_el`, `_P_gas`; CHP physical status saved, selected ON/T not saved |
| CHP2 | `HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate` | HNHT injection; SELL | Equivalent CHP2 powers; selected ON/T not saved |
| CB | `HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate` | HNHT injection; requested kW vs delivered kW distinguishable in B | `_P_gas`; physical burner and selected setpoints only in B diagnostic episodes |
| VSI | `HNHT_VSIStorageSystem_WMZ305_sensorState_fHeatFlowRate` | HNHT charge/withdraw vs discharge/injection using loading semantics | PU305/PU306 electric powers; selected ON alias available, no calibrated SOC |
| HP1 | `HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate` | HNHT sink delivery; HNLT source withdrawal derived in accounting | `HNHT_HNLT_HeatPump1System_P_el`, PU242 power; selected top/nested commands and physical compressor saved |
| HEX1 | `HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate` | HNLT-side meter; HNHT -> HNLT transfer; BUY HNHT / SELL HNLT, asymmetric allocation-driven activation | PU215/PU315 power; normal coupled episodes lack full selected ON/T readback |
| HVFA | `HNLT_HVFASystem_WMZ7x0_sensorState_fHeatFlowRate` and `_WMZx05_sensorState_fHeatFlowRate` | Storage-side and network-side meters; use configured accounting input and polarity, not interchangeable signs | PU7x0/PUx05 powers; loading selection alias saved, selected ON not saved |
| OCTM | `HNLT_OuterCapillaryTubeMats_WMZ235_sensorState_fHeatFlowRate` | Structural HNLT BUY/withdrawal in this setup although class is converter | PU235/PU600 powers; selected ON/T not saved |

Consumer truth inputs: `fHeatFlowRate_StaticHeating`,
`fHeatFlowRate_UnderfloorHeating`, `fHeatFlowRate_InnerCapillaryTubeMats`.
Other signed consumer inputs include `fHeatFlowRate_Compressor`,
`fHeatFlowRate_CentralMachineSupply_HNLT` and
`fHeatFlowRate_CentralMachineHeating_HNHT`. Physical aggregate consumer/producer
meters also exist, but should not be summed with their constituent meters.
`HNLT_CN_...` in UFH/ICTM meter names is a physical model naming convention;
the current experiment has HNHT and HNLT markets, not a CN market.

## 6. Complete plot catalogue and gap analysis

Priority: MUST = MUST HAVE; HIGH = HIGH VALUE; OPT = OPTIONAL; DEBUG = DEBUG ONLY.
Availability: A = data directly present; B = offline transformation/alignment;
C = missing data/logging; D = inappropriate for this interpretation.
`C-data` denotes missing local artifacts supported by an existing recorder,
not necessarily a need to add logging code. A/B are data-readiness classifications,
not claims that the proposed shared plotting function already exists.

Every row specifies the scientific/engineering value, data source, existing
implementation/reusability, confirmed gap, and recommended shared utility.
The utility names are proposals, not code added by this audit.

### 6.1 Forecast / ML

| ID | Visualization and value | Priority | Availability / source | Existing reuse | Gap / caution | Shared utility |
|---|---|---|---|---|---|---|
| 1 | Actual vs forecast: expose provider accuracy and peaks | MUST | B, F | R9 time-series layout | Plot product-window means at delivery, not point truth at issue | `plot_forecast_timeline` |
| 2 | Forecast error timeline: locate failures | HIGH | A, F `error_kw` | R9 | Filter agent/duration/lead; signed error label | `plot_forecast_error` |
| 3 | Residual distribution: expose bias/tails | HIGH | B, F | R12/13 histograms | Separate horizons; temporal samples are not independent repeats | `plot_distribution` |
| 4 | MAE/RMSE by agent/horizon/product/scenario | MUST | B, F/K | R4 metric bars | Coupled pilot currently one scenario; scenario generalization needs more runs | `plot_kpi_comparison` |
| 5 | Forecast error vs balancing: market relevance | MUST | B, F/M | New join; R4 axes | Start with 900/0 target and same consumer/network settlement; longer targets overlap | `plot_forecast_balance_relation` |
| 6 | Forecast error vs allocation mismatch | HIGH | B, F/M/A | A analysis tables | Define demand coverage mismatch explicitly; not a newly invented official allocation-error KPI | `plot_relation` |
| 7 | Forecast quality across scenarios | HIGH | C-data for coupled; H has separate holdouts | R4 | Need matched coupled multi-window/scenario results; do not pool HNHT-only | `plot_scenario_heatmap` |
| 8 | Predictive uncertainty bands / calibration | OPT | C, no quantile logs | No current forecast band plot | Requires genuine probabilistic output/truth; otherwise omit, not fabricated std bands | `plot_forecast_uncertainty` |
| 9 | Agent x lead/product error heatmap | MUST | B, F scores | New | Distinct duration/lead labels and comparable score units | `plot_forecast_horizon_heatmap` |

### 6.2 Agents and markets

| ID | Visualization and value | Priority | Availability / source | Existing reuse | Gap / caution | Shared utility |
|---|---|---|---|---|---|---|
| 10 | Submitted BUY per agent | MUST | A, M | R6 | Filter clearing/market/product; disconnected fields are not observations | `plot_agent_bids` |
| 11 | Submitted SELL per agent | HIGH | A, M | R6 | Same filters; positive magnitude | `plot_agent_bids` |
| 12 | Cleared BUY/SELL | MUST | A, M | R6 | Do not sum both sides as delivered energy | `plot_agent_allocation` |
| 13 | Total supply vs demand | MUST | A, M | R6 | Product kWh at issue, not physical production | `plot_market_timeline` |
| 14 | Matched quantity | HIGH | A, M | R6 | No terminal row as match event | `plot_market_timeline` |
| 15 | Clearing price | HIGH | A, M | R6 | EUR/kWh; gaps represent no trade | `plot_market_timeline` |
| 16 | Individual agent bid-price history | HIGH | C | Only aggregate max/min in M | Need per-order price/side/agent/product, not inferred prices | `plot_agent_bid_prices` |
| 17 | Submitted vs cleared allocation | MUST | B, M | R6 | Same issue/product identity, forward delivery separately | `plot_agent_allocation` |
| 18 | Supplier allocation stack | HIGH | B, M | R6 `_plot_stacked` | Network-connected suppliers; colors stable by component | `plot_allocation_stack` |
| 19 | Consumer allocation stack | HIGH | B, M | R6 consumer bids, not full cleared stack | Keep bids and allocations explicitly labeled | `plot_allocation_stack` |
| 20 | Unmatched supply/demand | HIGH | B, M | R6 volumes | Submitted minus cleared per side; MAR rejects still unmatched | `plot_market_timeline` |
| 21 | Positive/negative balancing per period | MUST | A, M | R6 layout only | Settlement bounds, including final reconstruction | `plot_market_balance` |
| 22 | Component balancing | MUST | B, M/K | R4/R6 | Signed and gross separate; selected/structural cohorts explicit | `plot_component_balance` |
| 23 | Cumulative balancing | HIGH | B, M | Generic time-series | Show signed and cumulative absolute separately | `plot_cumulative_balance` |
| 24 | HNHT vs HNLT market comparison | MUST | B, M/K | R6 panels | Facets, not mixed rows; HP/HEX side distinguished | `plot_market_comparison` |
| 25 | 900/0 and 3600/0/3600/7200 product views | MUST | B, M/A | R6 existing product filter | Product quantity vs allocated slot must be separate axes/views | `plot_market_products` |
| 26 | Full merit order / bid stack | HIGH | C | No persisted raw order book | Need price-quantity-MAR order records; aggregate bounds insufficient | `plot_bid_stack` |
| 27 | Selected clearing snapshot | HIGH | B for volumes; C for full clearing curve | R6 aggregates | Current snapshot can show submitted/cleared bars, not exact auction order sequence | `plot_clearing_snapshot` |

### 6.3 Forecast -> market -> action -> physics

| ID | Visualization and value | Priority | Availability / source | Existing reuse | Gap / caution | Shared utility |
|---|---|---|---|---|---|---|
| 28 | Synchronized end-to-end timeline | MUST | B, F/M/A/B; C for complete residual/selector path on all assets | R5/R6 panel primitives | CB B and HP have selection evidence; label replay requests, no false bilateral causal link | `plot_bid_to_action_timeline` |
| 29 | Energy Sankey through forecast/bid/T-action | OPT | D as conserved energy Sankey; B as trace diagram | None | kW, kWh, degC and Boolean are not a conserved flow; use linked stage panels/diagram | `plot_decision_trace` |
| 30 | Paired variant difference timeline | MUST | B, F/M/A/B | R3 paired comparison idea | Verify identical clocks/cohorts; C0 physical deltas genuinely zero | `plot_variant_difference` |
| 31 | First collapse point distribution/timeline | MUST | A/B, A | Existing A classification | Separate 504 forecast-pairs from 3840 component-steps; no physical cause inferred without differing written actions | `plot_chain_collapse` |
| 32 | E-allocation -> requested P -> written T -> delivered P scatter | HIGH | B, A/B | R4 axes; A tables | Distinct units/steps; color operating mode and clipping; not a single linear conserved relation | `plot_action_transfer` |
| 33 | C0 vs C1 Boiler mechanism timeline | MUST | B, B | R3/R5 small panels | Comparison changes action adapter deliberately; do not merge with pure provider effect | `plot_bid_to_action_timeline` |
| 34 | Requested vs delivered Boiler interval energy | MUST | A, B periods | R4 bars/scatter | Use existing 900 s aggregation and reset convention | `plot_requested_vs_delivered` |
| 35 | Cumulative requested/delivered energy | HIGH | B, B | Generic time-series | Plot physical and request energy, not cumulative setpoint | `plot_requested_vs_delivered` |

### 6.4 Physical plant and dispatch

| ID | Visualization and value | Priority | Availability / source | Existing reuse | Gap / caution | Shared utility |
|---|---|---|---|---|---|---|
| 36 | Component thermal power | MUST | A, E | R2/R5 heat-meter panels | Identify physical meter side and sign; no duplicate constituent/aggregate sum | `plot_component_power` |
| 37 | Component electrical power | HIGH | A, E | R2/R5 | Negative generation and positive loads separate | `plot_component_power` |
| 38 | Gas power / integrated consumption | HIGH | A/B, E/K | R2/R5 | kW native, kWh integrated; reuse official totals for KPI bars | `plot_component_power` |
| 39 | ON/OFF state timeline | MUST | A, E/B | R2/R5 status heatmap | System status vs actual compressor/burner explicitly labeled | `plot_component_dispatch` |
| 40 | Eight-component dispatch Gantt/heatmap | MUST | B, E | R5 status groups | Boolean state, loading direction and physical activity not conflated | `plot_component_dispatch` |
| 41 | HP sink/source heat flow | HIGH | B for accounting-derived source energy; C for independent physical source meter | R5 sink panel | Derive source with existing energy accounting; do not label as measured source power | `plot_coupled_transfer` |
| 42 | HEX transfer between networks | HIGH | B, E/M | R5 heat meter | Measured HNLT transfer + market-side allocations available; two measured sides/losses require logging | `plot_coupled_transfer` |
| 43 | Boiler requested vs actual power | MUST | B, A/B | R5 physical + B request | Pair t request with endpoint/interval physics | `plot_requested_vs_delivered` |
| 44 | Component runtime accumulation | HIGH | B, E/B | R2/R5 | Exclude reset; runtime h not mean cycle duration, status evidence specified | `plot_runtime` |

### 6.5 Networks

| ID | Visualization and value | Priority | Availability / source | Existing reuse | Gap / caution | Shared utility |
|---|---|---|---|---|---|---|
| 45 | HNHT layer temperatures | MUST | A, E | R2/R5 | Upper/mid/lower, degC; initialization retained | `plot_network_temperatures` |
| 46 | HNLT temperatures with heat/cool mode | MUST | A/B, E | R5 | Mode-dependent target and metric; no CN claim | `plot_network_temperatures` |
| 47 | Setpoint/required temperature vs actual | HIGH | B, E/B | R2/R5 | Network supply requirement differs from component written/selected T | `plot_network_temperatures` |
| 48 | Temperature error over time | HIGH | A/B, E | R2 error panel | Existing one-sided error; symmetric tracking only as separately declared diagnostic | `plot_temperature_error` |
| 49 | Acceptable/required band | HIGH | B for documented targets; C for unlogged full interlock band | R5 + evaluator | Do not describe industrial supply requirements as occupant comfort without evidence | `plot_network_temperatures` |
| 50 | Storage temperature / SOC proxy | HIGH | A for temperatures; B for declared proxy | R2/R5 | True SOC absent; avoid percent scale without calibrated reference/capacity | `plot_storage_state` |
| 51 | Network production vs consumption | HIGH | B, E/M | R5 meters | Explicit boundary and storage/coupler treatment; not global sum of repeated HP/HEX ledgers | `plot_network_energy` |
| 52 | Net thermal balance | HIGH | B for boundary-defined measured/accounting diagnostic | Existing accounting | A residual is not proof of energy conservation: storage/loss meters incomplete | `plot_network_energy` |

### 6.6 Storage

| ID | Visualization and value | Priority | Availability / source | Existing reuse | Gap / caution | Shared utility |
|---|---|---|---|---|---|---|
| 53 | Charge/idle/discharge state | HIGH | B, E | R2/R5 status | Derive command state using ON/loading; add measured-flow evidence separately | `plot_storage_state` |
| 54 | Layer temperatures / calibrated SOC | HIGH | A temperatures; C true SOC | R2/R5 | Temperature is available; SOC needs validated model/logging | `plot_storage_state` |
| 55 | Allocation vs storage direction | HIGH | B, M/A/E | R6/R5 | Current delivered slot BUY/SELL, not full future bid at issue | `plot_storage_allocation` |
| 56 | Market qty vs physical storage response | HIGH | B, M/E | Existing accounting + R5 | Meter polarity/configuration and physical lag explicit | `plot_requested_vs_delivered` |
| 57 | Storage boundary hits | OPT | B for explicitly configured temperature thresholds; C for full internal limit events | R14 event shading | Logging a temperature does not supply unknown SOC/energy limits | `plot_boundary_events` |

### 6.7 KPIs

| ID | Visualization and value | Priority | Availability / source | Existing reuse | Gap / caution | Shared utility |
|---|---|---|---|---|---|---|
| 58 | Costs by variant/scenario | MUST | A/B, K | R4 | Official costs, not settlement-price sum; future scenarios need matched artifacts | `plot_kpi_comparison` |
| 59 | CO2 by variant/scenario | MUST | A/B, K | R4 | kgCO2 vs intensity separate; scope unchanged | `plot_kpi_comparison` |
| 60 | Electricity use / production | HIGH | A/B, K | R4 | Official consumption/production vs modeled net identified | `plot_kpi_comparison` |
| 61 | Gas use | HIGH | A/B, K | R4 | kWh official total, not raw P_gas sum | `plot_kpi_comparison` |
| 62 | Temperature RMSE | MUST | A/B, K | R4 | HNHT, HNLT heating and cooling one-sided errors separate | `plot_kpi_comparison` |
| 63 | Consumer / structural / total balancing | MUST | A/B, K/M | R4 | Gross, signed and selected cohort labels; no cancellation hiding | `plot_kpi_comparison` |
| 64 | Requested-delivered energy mismatch | HIGH | A/B, B | R4 | Existing Boiler diagnostic, not a universal official system KPI | `plot_kpi_comparison` |
| 65 | Component runtime comparison | HIGH | B, K/E/B | R4 | Duration vs mean runtime and physical-vs-system status explicit | `plot_kpi_comparison` |
| 66 | Constraints / permission / minimum-runtime violations | HIGH | A/B, K/E | R4/R5 | Official permission-based KPI does not enumerate all physical safety interlocks | `plot_constraint_summary` |
| 67 | Normalized multi-KPI comparison | OPT | B, K | R4 | Declare reference, polarity and zero-reference handling; raw-unit small multiples preferred over radar | `plot_normalized_kpis` |

### 6.8 Scenarios and robustness

| ID | Visualization and value | Priority | Availability / source | Existing reuse | Gap / caution | Shared utility |
|---|---|---|---|---|---|---|
| 68 | Variant x scenario KPI heatmap | HIGH | B for H cohorts; C-data for coupled scenarios | R4/R15 | Coupled pilot provides one scenario, not robustness evidence | `plot_scenario_heatmap` |
| 69 | Standard vs edge-case degradation | HIGH | C-data for coupled | Generic KPI panels | Need matched edge-case run/event provenance | `plot_scenario_degradation` |
| 70 | Relative change from baseline | HIGH | B, F/B/K | R4 | Same scenario, denominator zero -> unavailable, not infinite improvement | `plot_kpi_delta` |
| 71 | Robustness degradation curve | HIGH | C-data | None specific | Need controlled degradation levels/runs; C0/C1 is a mechanism intervention, not robustness sweep | `plot_robustness_curve` |
| 72 | Scenario ranking per KPI | OPT | C-data for coupled; B matched H cohorts | R4 | Rank only within declared KPI/direction, show ties and sample counts | `plot_scenario_ranking` |
| 73 | Edge-case recovery timeline | HIGH | C-data/log | R14 interval shading | Requires event time and explicit recovery criterion; no invented outage | `plot_event_timeline` |
| 74 | Events over normal trajectories | HIGH | B for observed mode/clipping events; C for injected faults | R14/R5 | Distinguish observed crossing from experimentally injected event | `plot_event_timeline` |

### 6.9 RL, separately from MBC

No current local RL artifact was found in the scoped scan. The classifications
below separate code-supported recording from actually available files. Training
plots are not part of the coupled MBC forecast pilot.

| ID | Visualization and value | Priority | Availability / source | Existing reuse | Gap / caution | Shared utility |
|---|---|---|---|---|---|---|
| 75 | Training episode reward | HIGH for RL | C-data; SB3 TensorBoard/W&B capability | R17; R13 return distribution is not a learning curve | Need actual exported training steps/episode returns; IQL offline updates are not online episodes | `plot_training_curve` |
| 76 | Evaluation reward vs training step | HIGH for RL | C-data; evaluation callbacks/results | R15/R17/R18 | Need checkpoint-step association and evaluation artifacts, not training reward substitute | `plot_training_curve` |
| 77 | RL action trajectories | HIGH for RL | C-data; recorder can save actions | R12/R18 | Decode action units/map via use-case adapter; sequence index not universal UTC | `plot_action_timeline` |
| 78 | Policy/action distribution | HIGH for RL | C-data for empirical action counts; C-log for full policy probabilities | R12/R13 | Dataset/action histogram is not state-conditioned policy distribution | `plot_action_distribution` |
| 79 | RL state-action timeline | HIGH for RL | C-data; paired NPZ obs/actions/next obs supported | R18 | Preserve transition alignment and names, controller actions vs selected FMU actions | `plot_state_action_timeline` |
| 80 | Exploration statistics | OPT for online RL | C-data/log, algorithm-specific | SB3 logger; IQL `policy_entropy` exists | Entropy is not epsilon; offline IQL has no environment exploration trajectory | `plot_training_curve` |
| 81 | Q/critic diagnostics | DEBUG | C-data for IQL aggregates; C-log for state-wise Q curves | IQL trainer logs `q/predicted_mean/std`, `q/target_mean/std`, `q/td_error_mean/max` | Existing histories can support aggregate curves; PPO has no Q head; no invented state-wise Q values | `plot_training_diagnostics` |
| 82 | Training constraint violations | HIGH for RL | C-data/log | R17 environment episode summaries | Existing KPI summaries can support episode-level counts if recorded; full transition interlocks need state logs | `plot_constraint_summary` |
| 83 | RL vs MBC vs RBC benchmark | HIGH | C-data for matched cohort | R4/R15/R16 | Need same use case/scenario/initialization/KPI; do not compare HNHT-only RL with coupled MBC as equivalent | `plot_kpi_comparison` |
| 84 | RL selected action vs physical response | DEBUG | C-data/log | R2 episode renderer + R18 | Raw action NPZ is insufficient for FMU selectors; require episode readbacks/mapping and clocks | `plot_bid_to_action_timeline` |

## 7. Best paper figure set

Nine candidates are sufficient; they should not all be generated as one oversized
overview. Existing methodological graphics belong to the paper repository, which
was not inspected or changed here. Real-system and edge-case panels below are
planned figures, not evidence already available in these simulation artifacts.

| Figure | Scientific question / exact inputs | Layout / window / comparison | Paper placement / readiness |
|---|---|---|---|
| P-F1 Development process and evaluation boundary | How are requirements, market/agent design, technical instantiation, virtual verification and field evaluation linked? Use the validated process-model graphic, add no unsupported result claims | One conceptual vector figure; phase outputs and virtual/field evidence boundary, no time axis | Methods; reuse existing methodological figure, not generated from logs |
| P-F2 Forecast interface and accuracy | What information is injected and how accurate is it? F `actual_raw_kw`, `predicted_raw_kw`, provider/cutoff/duration/lead plus MAE/RMSE | 2x2: representative UFH/ICTM forecast timelines and horizon-error heatmaps. Full 24 h context + prespecified 4-6 h variable-demand zoom; B0/F1/F2/F3 | Methods/Results; B-ready. Label B0 privileged heuristic, F3 oracle |
| P-F3 Central synchronized decision chain | Where does improved information stop changing the system? F forecast/actual; M agent bid/cleared and settlement; A requested power, written setpoint, selected HP signals, physical heat | 5-6 vertically aligned panels: forecast, bid/allocation, balancing, requested kW, written/selected T, physical kW. Separate scales, delivery-aligned 4-6 h window, B0/F2/F3. Consumer-to-supplier association is network/period, not exclusive matching | Results; B-ready with partial-selector limits. Use existing representative chains, not arbitrary best-case selection |
| P-F4 Forecast-relevant vs structural balancing | Does information quality improve consumer balancing without hiding structural mismatch? K markets `forecast_consumer_balancing_kwh`, `structural_balancing_kwh`, `unchanged_consumer_balancing_kwh`; M per-component signed periods | Two network facets, consumer gross-balance bars by provider; separate structural panel/log scale only if clearly labeled, optionally cumulative selected balance over 24 h | Results; A/B-ready. HNHT small demand limits generalization |
| P-F5 Allocation-to-action bottleneck | Is a forecast difference lost at bidding, clearing, local request or temperature/binary adapter? A `first_stage`, `collapse_location`, change flags, `sensitivity.csv` | Separate forecast-pair and component-period count panels, plus E->P and P->T scatter for CB/HP with mode labels. Whole 24 h audit, F2/F3 vs B0 | Results/Discussion; A/B-ready. Label offline replay/counterfactual, not new physical runs |
| P-F6 Boiler C0/C1 mechanism | Does quantity-sensitive actuation transmit changed allocations to physical heat? B trace: requested power, written/selected degC, physical heat; periods: requested/delivered energy/error | Four aligned panels plus interval-energy scatter; prespecified representative 4-6 h and 24 h cumulative inset; compare C0_F2/C1_F2 and optionally C1_F1/C1_F3 | Results; B-ready. Controller-adapter intervention distinguished from forecast-only change |
| P-F7 Network feasibility and dispatch | Is operation physically plausible and supply adequate? E eight component states/meters; HNHT upper and HNLT mid temperatures; evaluator mode-dependent requirements; HP physical ON | Three panels: 480-interval dispatch heatmap, HNHT temperature/requirement, HNLT temperature/mode requirements; 24 h. C0 variants identical: show one shared trace, not four redundant lines | Results; B-ready. Use physical/system-state labels rather than claiming every ON means energy transfer |
| P-F8 System KPIs and robustness | Do information/actuation changes improve costs/CO2/security, and survive edge cases? K official costs/CO2/RMSE; later matched scenario metrics and event provenance | Raw-unit KPI small multiples for current standard scenario; future variant x scenario degradation heatmap. Fixed scenarios/degradation levels and uncertainty across independent runs | Results/Discussion; standard KPIs A-ready, coupled robustness C-data. Show current zero physical/KPI deltas honestly |
| P-F9 Simulation-to-real validation | Does the selected standard-scenario controller transfer? Future paired episodes with measured temperatures/powers/status and known time/initialization alignment | 3-4 small panels, matched real/sim window; observed errors + operational context. Adapt R3 compact comparison | Results; missing paired real-system standard run. Do not infer validation from simulation or execute live for this audit |

The central chain and C0/C1 mechanism are stronger than an undifferentiated KPI
dashboard: they explain why forecast accuracy can improve without changing the
physical episode, and when a deliberate actuation intervention changes that
relationship. A one-day pilot does not establish universal ML superiority.

The existing coupled evaluator also retains legacy HNHT-centric thermal
production/consumption and efficiency formulas. Preserve and label those official
metrics as defined; do not present them as a newly closed whole-HNHT/HNLT energy
balance. More complete physical network-boundary diagnostics would be additional
declared analyses, not a silent replacement of the official KPIs.

## 8. Confirmed missing data and minimal future observability

| Missing evidence | Plots blocked | Minimal future addition / ownership | Not an acceptable substitute |
|---|---|---|---|
| Full individual submitted orders and bilateral executed trades | 16, 26, full 27; detailed causal matching | Optional market observer saves immutable order/trade records: market, agent, order ID, issue/product/lead, side, kWh, EUR/kWh, MAR, executed quantity/price. Keep observer separate from clearing | max-buy/min-sell bounds, allocation stacks, guessed counterparties |
| Exact residual demand intermediates | Complete 28; model-level attribution | Optional consumer decision diagnostics: raw forecast, sign-converted demand, existing cleared coverage, allocation factor, pre/post-clamp residual, final quantity, identity/units | Final submitted bid treated as the unclipped residual |
| Runtime raw local request and adapter mapping for every controlled asset | Full original runtime 28/32/84 | Optional use-case controller diagnostic request/adapted/written rows; reuse Boiler format where suitable | Unlabeled offline replay presented as saved telemetry |
| Selected ON/setpoint for CHP1/2, HEX, OCTM; selected HVFA ON and missing store setpoint semantics | Full 28/84 and selector failures | Simulation-only optional StateConfig readbacks verified against FMU XML; no new actions/permissions | Copying written action into a `selected` column or inferring selection from system ON |
| Independent HP source physical heat meter; HEX two-sided meters/losses | Fully measured 41/42/52 | Optional existing-FMU observation if available; otherwise recognize model-boundary limitation without changing physics | Existing accounting-derived source/equal HEX magnitudes labeled independent sensors |
| Calibrated storage energy/SOC and all internal limit-event signals | True SOC 50/54/57 | Validate capacity/reference-temperature model and units first; optional observation if FMU already exposes it | Three temperature layers mapped silently to 0-100% |
| Predictive quantiles/variance with calibration truth | 8 | A genuinely probabilistic provider plus quantile metadata and offline calibration | Replicate-run std or residual std labeled forecast confidence |
| Matched coupled scenario/edge-case runs and event manifest | 7, 68-69, 71-74 | Future experiment coordinator declares event type/start/end/severity/recovery definition and persists it | Manual outage labels inferred from normal HP OFF periods |
| Local RL histories/trajectories/checkpoint evaluations | 75-83 | Retrieve trusted existing exports or enable existing recorders on future RL runs; additional algorithm-specific logging only where absent | Claiming current coupled MBC uses RL or inventing missing Q/policy values |
| Paired current real/sim evidence | P-F9 | Future explicitly authorized experiment and measured-data adapter | Historical plotting capability treated as current real-system validation |

These are proposed future changes, not authorization to alter current logging,
controllers, FMUs or live configurations. The first publication layer can be
implemented without adding any of them by declaring unsupported panels explicitly.

## 9. Shared architecture

The proposed path follows existing `utils/evaluation_utils`, `utils/mbc_utils`,
`utils/rl_utils` and `utils/mpc_utils` conventions, including typed dataclasses,
explicit use-case entry points and externally owned callbacks. Avoid moving
entire HNHT render/evaluator modules or importing EtaCtrl into the plot core.

Proposed boundaries, not files created by this audit:

```text
eta_factory_thermal_system_operation/
  utils/visualization/
    __init__.py
    contracts.py       # RunContext, SignalSpec, thin PlotData bundle
    validation.py      # units, identity, phases, required/optional capabilities
    style.py           # scoped rc_context, labels, palette roles
    timeseries.py      # small axes-composable renderers
    forecast.py        # forecast/error/horizon views
    market.py          # clearing, allocation, settlement views
    actions.py         # stage-specific chain/request-delivery views
    comparison.py     # KPI/scenario/training comparisons
    artifacts.py       # deterministic export/report manifest, no simulation
  eta_heating_networks/heating_network_utils/
    visualization_adapter.py    # future native names, polarity, clocks
  eta_heating_networks/experiments/mbc/
    plot_results.py              # future explicit cohort/figure selection
  eta_hnht_only/hnht_utils/
    visualization_adapter.py    # future HNHT names and RL action decoding
```

Only create modules when a concrete function family needs them; this is not a
request to prebuild a class hierarchy or eight empty modules. Begin with
contracts, generic time-series/comparison, one coupled adapter and artifact export.

Four independent layers:

1. Generic renderers accept explicit validated data, labels and style; draw
   on supplied Axes or return a Figure. No filesystem, controller or FMU access.
2. Adapters read existing files, attach units/stage/time metadata, filter records,
   and create selected aligned views without changing source frames. Native
   FMU names, polarity and action decoding stay in each use case.
3. Experiment recipe selects cohort, scenario, networks, agents, horizons,
   comparison reference and prespecified zoom. It can reject incompatible
   manifest/source hashes before plotting. It does not alter a controller.
4. Export/report code creates files, closes owned figures and writes provenance.
   It can run after an experiment or independently on saved results. An optional
   existing `EvaluationCallback` can call it after durable results exist.

Shared plotting must not import `eta_hnht_only`, `eta_heating_networks`, market
clearing, action adapters or `EtaCtrl`. Shared MBC/RL code should not acquire a
Matplotlib dependency just to execute a controller. Use a future AST architecture
test to enforce these boundaries. Tracking uploads stay optional and external.

## 10. Common data model decision

| Approach | Complexity / overhead | Unit/stage safety | Extensibility and output compatibility |
|---|---|---|---|
| A: direct native DataFrames | Smallest initial work; minimal copying | Poor without a mapping contract; repeated hidden column/time/sign assumptions | Existing files unchanged, but plot functions quickly become use-case-specific |
| B: one fully melted long DataFrame | Simple generic selectors after substantial normalization; expands every wide sample x signal and repeats strings/metadata | Good only with explicit identity/unit/phase schema, not merely `value` and `timestamp` | Cross-controller aggregation possible, but inefficient and awkward for product intervals, nested KPIs and RL transitions |
| C: lightweight adapter bundle/dataclasses + selected tidy views | Moderate initial contract work; no compulsory full melt; copies only chosen views | Explicit unit/stage/time/sign metadata with narrow typed tables | Native outputs unchanged; adapters support MBC/RL/MPC/RBC without shared use-case imports |

Recommend C. The bundle should be a thin data container, not a simulator or a
general-purpose signal database. Reuse `EvaluationResult`/`EpisodeResult` for
available metric context; wrap legacy evaluation JSON without rewriting it.
Keep separate views for samples, forecast windows, clearing products, settlement
intervals, action traces, metrics, training and events.

Minimum conceptual metadata:

| Contract | Required fields / key | Safety rule |
|---|---|---|
| RunContext | experiment_id, scenario, variant, controller, run_id/seed, use_case, start_utc, sampling_time_s, source/schema versions, file hashes | Explicit scenario clock origin/offset and reset convention; no implicit timezone inference |
| SignalSpec | semantic_name, source_column, unit, quantity_kind, stage, network/component, positive_direction, timestamp_phase, evidence_kind | `quantity_kind`: power, interval_energy, cumulative_energy, temperature, Boolean, price, cost, dimensionless; `evidence_kind`: measured, written, alias, derived, replayed |
| Sample view | run identity, timestamp_utc/elapsed_s, optional interval_start/end, signal, value and spec reference | Stage is REQUESTED/WRITTEN/SELECTED/PHYSICAL or declared exogenous/derived; no unit conversion without a rule |
| Forecast view | run, network, agent, issue_s, target_start/end, duration, lead, prediction, actual, unit, provider/model/status/cutoff | Window truth vs instantaneous measurements distinguishable; optional quantiles only if present |
| Clearing view | run, network, issue_s, duration, lead, agent/side, bid_kwh, cleared_kwh, optional clearing_price | Key includes network, product and lead; no terminal settlement treated as clearing |
| Settlement view | run, network, period_start/end, agent, buy_kwh, sell_kwh, relevant physical sides, balance_kwh, optional price, status | One unique agent/network/period row; final energy retained, unavailable final price retained as NaN |
| Action trace | run, component/network sides, request_time/interval, requested P/ON/direction, written T/ON/direction, selected commands, physical endpoint/P/status, per-field specs | Each stage has its own units and evidence origin; missing selector never backfilled from another stage |
| KPI view | run/scenario/variant, metric, value, unit, definition/scope, aggregation, cohort, count/excluded | Native official metrics versus supplemental diagnostics separately marked; nonfinite -> unavailable |
| Training view | run/algorithm, training_step, episode/checkpoint, metric/value/unit, evaluation seed/scenario if relevant | Not wall-clock physical time; critic diagnostics are minibatch aggregates unless declared otherwise |
| Event view | run/scenario, event_id/type, start/end, severity, origin, recovery_rule | Distinguish injected, measured crossing and inferred/diagnostic annotation |

A generic long sample view may contain timestamp, experiment, scenario, variant,
network, agent, component, signal_type/name, value and unit as requested, but that
alone cannot encode forecast issuance, product delivery or action phase. The
additional contracts above prevent silent scientific misalignment.

## 11. Proposed narrow API

All functions below accept explicit frames/specs/context and optional `ax` or
axes, and return a Matplotlib Figure/Axes (not an exported path). Optional
grouping and variant filters are explicit parameters; absent selectors must not
mean implicitly merging all networks or horizons. Export is a separate function.
Time-based functions require ordered UTC-aware or elapsed-second inputs and an
explicit `time_view` (issue, delivery, state endpoint or command interval).

| Function | Expected schema / units | Grouping / variant / clock behavior | Output |
|---|---|---|---|
| `plot_forecast_timeline` | Forecast view: predicted/actual kW, issue and target bounds, duration/lead | Agent/network and one horizon per panel; explicit provider variants; delivery means shown as interval steps | Forecast panel(s), optional separate error panel |
| `plot_forecast_horizon_heatmap` | KPI forecast scores: agent, duration/lead, metric, value kW, count | Scenario/variant facets; one score/unit per heatmap, labels include both duration and lead | Heatmap with numeric scale/count metadata |
| `plot_market_timeline` | Clearing view/aggregate table: submitted, matched/unmatched kWh, EUR/kWh | Network/product/lead mandatory; variants overlay or facet; issue-time view | Separate quantity and price panels |
| `plot_market_balance` | Settlement view: bounds, agent, signed balance kWh | Network and component/cohort; variants explicit; period-end/interval view | Signed per-period and optional cumulative absolute panels |
| `plot_agent_allocation` | Clearing bid/allocated kWh or reconstructed delivered-slot kWh | Agent/network/product; distinguish issue vs delivery allocation; explicit cohort | Bid/cleared comparison bars/steps |
| `plot_bid_to_action_timeline` | Forecast + clearing/settlement + stage-specific action views | Explicit chain selection and association; align delivery interval and subsequent endpoint; each variant retains evidence labels | Composable 5-6 panel chain, missing-stage annotations |
| `plot_component_dispatch` | Sample ON/loading/actual status with Boolean specs | Component rows, network groups, optional variant facets; command vs physical state chosen explicitly | Interval heatmap/Gantt with categorical legend |
| `plot_component_power` | Sample power kW with physical-side/direction specs | Component/network and variants; choose net or separate signed powers; endpoint convention | Thermal/electric/gas power panels |
| `plot_network_temperatures` | Sample actual/required T degC, mode, optional documented bands | Network/layer/mode and variants; targets from adapter, no new KPI definition | Temperature panels and optional requirement shading |
| `plot_storage_state` | Layer T degC, ON/loading Boolean, optional validated SOC/unit | Storage/network/variant; temperature-proxy labeling and measured-flow evidence explicit | State and temperature/SOC panels |
| `plot_requested_vs_delivered` | Action interval or period view: requested/delivered kW or kWh, bounds | Component/network and variants; unit kind must match; optional cumulative only for interval energy | Paired timeline/scatter/error/cumulative panels |
| `plot_kpi_comparison` | KPI view: metric/value/unit/definition, scenario, variant, counts | Metric-specific axes; baselines explicit, uncertainty only from valid repeat summaries | Raw-unit bars/dots/small multiples |
| `plot_scenario_heatmap` | KPI view with matched scenario x variant matrix | Explicit metric/direction/reference and missing-cell mask; optional baseline-relative transform | Scenario heatmap; no ranking from heterogeneous metric units |
| `plot_training_curve` | Training view: step, metric, value, algorithm, checkpoint/evaluation context | Seed/run groups; distinguish training/evaluation series and smoothing declaration | Learning/diagnostic curves, not FMU timelines |
| `plot_distribution` / `plot_relation` | Selected numeric samples with units and identity | Group/variant/horizon explicit; no implicit cross-horizon pool | Histogram/ECDF or scatter with optional association diagnostics |
| `plot_event_timeline` | Sample views plus event view | Scenario/variant/network; declared observed vs injected events, no fabricated markers | Existing trajectory axes with event intervals/labels |

Catalog-specific convenience functions should compose these primitives. Add a
new public renderer only when different semantics or substantial reused
composition justify it. Do not create 84 unrelated plotting scripts.

## 12. Publication conventions

- Matplotlib is already used throughout; keep it as the primary static renderer.
  NumPy/pandas suffice for current transformations. No heavy visualization
  dependency is justified for the first release.
- Use PDF and SVG vector exports for line/text figures plus a PNG preview at
  300 dpi at the intended physical size. Rasterize only dense scatter/mesh data
  when needed. Exact journal submission requirements must be checked separately;
  these are internal scientific figure recommendations, not a current journal guide.
- Use scoped `rc_context`, a reliably installed sans-serif font (e.g. Matplotlib's
  default DejaVu Sans), readable final-size labels and consistent panel lettering.
  Do not require Calibri or globally mutate rcParams merely by importing shared code.
- Define configurable semantic palettes: variant colors stable across all plots,
  line style for secondary distinctions, component colors stable within dispatch
  stacks. Labels and ordering belong to metadata, not hard-coded agent names.
- Preserve HNHT/HNLT, provider and C0/C1 identities. Current/future-informed B0
  and non-deployable Oracle must be explicit legend labels. Avoid spelling all
  legend entries as an unexplained ML model abbreviation.
- Axes always carry quantity and unit: kW, kWh, degC, K, EUR/kWh, EUR, kgCO2, h.
  Use temperature differences in K and temperature levels in degC or K. A panel
  comparing request kW with written temperature requires separate panels, not
  overlaid values or a vague axis labeled `Values`.
- Use UTC with date or elapsed hours from a declared start; preserve scenario
  offset. Distinguish issuance and delivery, and step/interval quantities from
  interpolated instantaneous curves. Do not smooth binary actions.
- Avoid dual y-axes except clearly justified diagnostic use. Price and quantity,
  temperature and power, and absolute share belong in separate aligned panels.
- Use gaps for unavailable prices/readbacks, not zeros. Use categorical status
  or an annotation for absent evidence. Omit unavailable panels gracefully while
  making the omission visible in the report manifest.
- Honor historical unavailable-KPI sentinels only for the metrics declared in
  the existing evaluator's `INVALID_METRIC_VALUES`. A negative net energy,
  reward, cost/remuneration or signed balance remains valid; never globally
  discard negative numbers as missing observations.
- Confidence intervals require repeated independent runs and a declared estimator;
  forecast prediction intervals require probabilistic outputs. Do not turn
  96 temporally correlated settlement samples into 96 independent experiments.
- Select representative windows by a recorded rule/event from existing audit
  tables; include full-period context to avoid cherry-picking. Normalization,
  smoothing, log axes and clipping must be stated. Prefer raw-unit small multiples
  to radar charts or normalized composite scores.

No uniform publication style currently exists to adopt unchanged. Reuse compact
R3 composition and R4/R14 labeling ideas, not their hard-coded fonts/colors or
oversized figure dimensions.

## 13. Offline automatic artifact generation

Keep existing native filenames and directory conventions. Do not rename saved
episodes to `episode.csv` or bidding logs to `market_log.csv` solely for plotting.
Current `per_run/<variant>/baseline_*` artifacts and root comparison/provenance
files are already usable through adapters.

Proposed additive output, generated in a later implementation:

```text
results/<experiment_id>/
  manifest.json, comparison.json, ...         # existing native experiment outputs
  per_run/<variant>/baseline_*                # existing native run outputs
  plots/<recipe_id>/
    plot_manifest.json
    report.md
    forecast/<scenario>__<agent>__p900__l0__timeline.pdf
    forecast/<scenario>__horizon_errors.pdf
    market/<scenario>__HNHT__p900__l0__clearing.pdf
    market/<scenario>__HNLT__consumer_balance.pdf
    actions/<scenario>__CB__C0_F2-vs-C1_F2__chain.pdf
    actions/<scenario>__B0-vs-F2__collapse.pdf
    physical/<scenario>__dispatch.pdf
    physical/<scenario>__network_temperatures.pdf
    kpis/<scenario>__official_metrics.pdf
    ... matching SVG and PNG previews
```

Simulation first saves data and metrics; terminal settlement reconstruction and
experiment aggregation finish; only then run an offline figure recipe. A user
can regenerate figures from existing results without FMU initialization, solver
access, training, live I/O or W&B. Plot failure must not erase completed results.
The existing episode callback can remain as backward-compatible quick-look
rendering while final scientific figures move to postprocessing.

Manifest requirements: source artifact hashes/paths, experiment/scenario/run
identity, actual source commit/WIP hashes from original manifests, plotting code
version, recipe/schema version, filter/cohort/zoom, unit conversions, clock/reset
rules, selected metric definitions, exclusions/missing capabilities, library/font
versions, output filenames and plot-data hashes. Embed experiment identity in
file/report metadata rather than large repeated paper figure titles.

Determinism means stable file ordering, palette/legend order, selections,
downsampling, axes and normalized data. PDF/SVG bytes may vary due to dates/font
metadata: remove volatile metadata when exporting or compare semantic manifests,
not blindly promise identical bytes. Refuse unintended overwriting of an existing
recipe output; a new recipe version can coexist. Generated plots remain ignored
artifacts unless the user explicitly requests versioning/export for publication.

Default future benchmark recipe:

| Always generated when supported | Conditional opt-in / skip with recorded reason |
|---|---|
| Official KPI raw-unit comparison and data-completeness summary | Training curves only for RL runs with local history |
| Network temperatures/requirements and component dispatch | Probabilistic bands only with quantiles |
| Power/energy overview with declared boundary | Auction merit order only with raw offers |
| Market volume/price, per-network signed/gross balancing for MBC logs | Selector-debug traces only where readbacks exist |
| Forecast accuracy/horizon and selected-consumer balancing for forecast records | Edge-case recovery only with event/recovery metadata |
| Paired chain/delta and Boiler request-delivery when trace artifacts exist | Sim-to-real only with measured paired runs |

Do not produce every possible per-agent/product PNG on every run. Generate a
small default report; use an explicit engineering recipe for the exhaustive views.

## 14. Optional interactive exploration

An offline engineering explorer has real value, but is optional later, after the
same validated views power static figures. Useful controls are synchronized
delivery-time zoom, network/agent/product selection, timestamp volume snapshot,
provider/C0-C1 comparison and event annotations. Selecting a timestamp must not
pretend the aggregate log contains a full order book.

Begin with static deterministic figures plus exported aligned tables. A later
local HTML viewer or Matplotlib interaction can reuse them; evaluate Plotly as an
optional dependency only if linked zoom and browser export justify it. No server,
database, dashboard framework, authentication or live plant connection is needed
for the first visualization layer. It is not the publication source of truth.

## 15. Implementation phases and effort

Indicative engineering effort is person-days for implementation, not simulation,
new scenario acquisition, real trials or formal probabilistic model development.
These estimates are planning ranges, not measured delivery commitments.

| Phase | Scope / affected paths | Reuse / new work | Tests and migration | Effort / risk |
|---|---|---|---|---|
| V1: validated static core | `utils/visualization` minimal contracts/style/timeseries/comparison/export; one coupled adapter; new focused tests | R4/R14 concepts, R15 metadata; generic axes and unit/clock validation | Small fixture figures and schema tests; no existing callback changed, no broad renderer rewrite | 3-5 days; main risk incorrect phase/unit mapping |
| V2: coupled scientific report | Coupled `plot_results.py`, forecast/market/action primitives as needed | R6 volumes/stacks, F/M/K/A/B saved artifacts; final-settlement filters and chain panels | Golden normalized numbers against existing comparison/gates; pure offline operation, no controller mutation; initially no new logging | 4-7 days; forward allocation, terminal rows and selector gaps |
| V3: legacy migration and scenarios | HNHT adapter, optional generic scenario/event comparison, compact sim-to-real wrapper | R2/R3/R8/R9; existing evaluation scenarios/results | Backward-compatible legacy entry points; matched-cohort and zero-baseline tests; fault/recovery figures wait for valid data | 3-6 days; inconsistent legacy naming/scope and unavailable coupled edge cases |
| V4: RL/data-quality adapters | HNHT RL history/trajectory adapter, generic training/distribution plots | R12/R13/R14/R17/R18; declared action decoder supplied by caller | Synthetic trusted NPZ/history fixtures, train-vs-eval alignment, algorithm-specific capability tests; no untrusted pickle loader | 3-5 days; no local real training artifacts, policy-vs-dataset confusion |
| V5: optional observability and explorer | Separate approved logging tasks for confirmed gaps, optional offline viewer | Validated common views; not a new experiment dashboard backend | Instrumentation invariance tests before new simulations; same static data filters in viewer | Viewer 3-6 days; missing-log tasks estimated separately after scope/approval |

Each phase should consist of small reviewed commits: schema/time contracts;
unit-safe primitives/export; native adapter; forecast/market recipes; chain/Boiler
recipes; optional legacy and RL migration. Do not combine plotting architecture,
market changes, new action semantics and additional experiments in one change.
No commit is created by this audit.

## 16. Test strategy

1. Required-column and capability validation: explicit errors for required data;
   optional selector/quantile panels omitted with an honest reason, not false zeros.
2. Units and quantity kind: kW vs kWh, cumulative energy vs interval energy,
   K vs degC, EUR vs EUR/kWh, Boolean vs operating point; reject mixed-unit overlays.
3. Clocks: reset + 480 transitions, repeated legacy `hour=0`, scenario offset
   7,178,400 s, monotonic timestamps, timezone/DST, out-of-order/duplicate IDs.
4. Product and settlement alignment: 900/0 plus 3600/0/3600/7200 identities;
   distribute hourly energy into delivery slots; select prior-period settlement;
   retain 96 periods per network including terminal reconstruction exactly once.
5. Network/variant/component filters: HNHT/HNLT never merged implicitly; connected
   HP/HEX fields chosen by side; diagnostics duplicated across market rows not
   double-counted; B0/F1/F2/F3 and C0/C1 cohort boundaries preserved.
6. Stage alignment: row i request vs row i+1 action/readback/physical endpoint;
   float32 action cast; replayed request annotation; selector missingness preserved.
7. Edge cases: empty frames, single-series axes, all-NaN price, zero trade,
   zero-demand denominator, inactive component, incomplete/truncated run, missing
   forecast fallback status and final unavailable balancing price.
8. No mutation: deep compare source DataFrames/metadata before and after adapters
   and renderers. No `.fillna(0)` across unknown units/stages or shared views.
9. Numeric regression: reuse existing F/K/A/B expected values, source identity
   checks, gross vs signed balance, HP source accounting, official vs diagnostic
   integration scope. Plot core does not recompute official KPI formulas.
10. Figure structure: expected axes, labels/units, legend order, lengths and
    plotted numeric data; export tiny PDF/SVG/PNG and verify readable/nonempty
    output. Use targeted layout checks, not brittle full-image pixel equality.
11. Architecture/import tests: no shared use-case, EtaCtrl, FMU or live imports;
    offline recipe runs with simulator creation mocked to fail; no W&B/network
    access; failures leave source data and completed experiment artifacts intact.
12. Artifact tests: deterministic normalized view and provenance, conflict-safe
    output directories, closes figures, no overwriting source CSV/JSON, explicit
    unsupported capabilities and count/exclusion metadata.

Existing `test_plot_eneffco_data.py` provides helper/interval/date-axis tests, not
an established pixel-perfect image baseline. Extend that style with semantic
figure tests. Current audit validation is read-only artifact/schema checking,
not a newly executed controller/full-suite regression run.

## 17. Inspected files and artifact scope

Repository-relative paths below identify source files actually examined through
content reads, targeted sections, structured parsing, AST inventory or search of
their relevant implementations. Large renderer/training/evaluator files were
inspected at relevant functions rather than claimed to be read line-by-line.

Repository guidance/dependencies:

- `AGENTS.md`
- `pyproject.toml`
- `poetry.lock`

Plot and report implementations (package prefix
`eta_factory_thermal_system_operation/`):

- `eta_hnht_only/hnht_utils/render.py`
- `eta_heating_networks/heating_network_utils/render.py`
- `eta_hnht_only/evaluation/plot_bidding_log.py`
- `eta_hnht_only/evaluation/evaluate_episode_over_time.py`
- `eta_hnht_only/data/plot_scenario_data.py`
- `eta_heating_networks/data/plot_scenario_data.py`
- `eta_hnht_only/data/generate_live_scenario.py` (classification/import search)
- `eta_hnht_only/data/validation/validate_volume_flow_hex1.py`
- `utils/fmu_parameter_identification/fmu_parameter_identification.py`
- `eta_hnht_only/experiments/rl/qrdqn/inspect_dataset.py`
- `eta_hnht_only/experiments/rl/iql/analyze_dataset.py`
- `eta_hnht_only/experiments/rl/iql/data_sources/real_world/plot_eneffco_data.py`
- `eta_hnht_only/experiments/rl/iql/sweep.py`
- `tests/test_plot_eneffco_data.py`

Data, controller and evaluation evidence (same package prefix):

- `eta_heating_networks/controller/mbc_controller.py`
- `eta_hnht_only/controller/mbc_controller.py`
- `eta_heating_networks/controller/eta_heating_networks_mbc_agents.json`
- `eta_heating_networks/heating_network_utils/action_maps.py`
- `eta_heating_networks/heating_network_utils/mbc_interface.py`
- `eta_heating_networks/heating_network_utils/evaluation.py`
- `eta_hnht_only/hnht_utils/evaluation.py`
- `eta_heating_networks/environment/eta_heating_networks_sim.py`
- `eta_heating_networks/experiments/mbc/evaluate.py`
- `eta_heating_networks/experiments/mbc/state_variables.csv`
- `eta_heating_networks/experiments/mbc/config.json`
- `eta_heating_networks/experiments/mbc/forecast_configuration.py`
- `eta_heating_networks/experiments/mbc/forecast_metrics.py`
- `eta_heating_networks/experiments/mbc/forecast_comparison.py`
- `eta_heating_networks/experiments/mbc/bid_to_action_audit.py`
- `eta_heating_networks/experiments/mbc/boiler_comparison.py`
- `utils/mbc_utils/components/market.py`
- `utils/mbc_utils/components/consumer.py`
- `utils/mbc_utils/components/trader.py`
- `utils/mbc_utils/components/heat_pump.py`
- `utils/mbc_utils/components/heat_exchanger.py`
- `utils/mbc_utils/components/storage.py`
- `utils/mbc_utils/components/system_operator.py`
- `utils/evaluation_utils/metrics.py`
- `utils/evaluation_utils/results.py`
- `utils/evaluation_utils/runner.py`
- `utils/evaluation_utils/scenarios.py`
- `utils/evaluation_utils/sampling.py`
- `utils/evaluation_utils/wandb_reporting.py`
- `utils/rl_utils/wandb_functions.py`
- `utils/rl_utils/trajectory_recorder.py`
- `utils/rl_utils/iql/training.py`
- `utils/rl_utils/iql/trainer.py`
- `utils/rl_utils/iql/callbacks.py` (capability/function search)
- HNHT RL `experiments/rl/{sac,qrdqn,ppo/masked,ppo/vanilla,iql}/config.json`
  (logging/recording configuration search)
- HNHT environment `environment/eta_hnht_only_sim.py` (recording-path search)

Local artifact inspection under `eta_heating_networks/results/`:

- Forecast v3 root `manifest.json`, `comparison.json`, and per-run file inventories;
  F2 episode/evaluation/market/forecast schemas and counts parsed directly.
- Bid-to-action v4 `summary.json` and all CSV schemas; F2 action-trace selector
  completeness grouped by component. B0/F2/F3 inventories verified.
- Boiler v2 root/per-run inventories, `manifest.json`, `diagnostic_gates.json`,
  C1_F2 episode and dispatch/trace/period schemas.
- Latest HEX validation episode header checked for additional selector columns;
  no `diagnostic_HEX` columns present in that inspected episode.
- HNHT-only result-directory inventory and whole-package search for local
  `*.npz`, `*.history.json`, TensorBoard event files and `progress.csv`: none found.

Existing versioned docs examined or used as linked context:
`coupled-mbc-forecast-pilot.md`, `coupled-mbc-bid-to-action-audit.md`,
`coupled-mbc-quantity-sensitive-boiler.md`,
`hnht-hnlt-mbc-market-logging.md`, `mbc-physical-energy-accounting.md`.
No remote literature, W&B data, parent repository or paper repository was used.

## 18. Final prioritized recommendation and handoff

| Priority | Implement / defer | Why / available evidence |
|---|---|---|
| P0: first | Unit/stage/clock contracts, coupled adapter, offline export; forecast timeline/horizon; selected-consumer vs structural balancing; synchronized chain; C0/C1 request-delivery | Existing F/M/A/B evidence answers the main scientific question and prevents misleading plots; no new simulation/logging needed |
| P1: high value | Market-product/volume/price/allocations; dispatch/network temperatures; official KPI small multiples; collapse-point and transfer scatter | Mostly existing data and reusable R4/R5/R6 primitives; complete the publication report |
| P2: useful later | HNHT legacy adapters/migration; matched scenario/robustness/event and sim-to-real recipes; RL history/dataset plots; approved raw-order/selector logging | Valuable reuse but some required evidence is not yet present; keep controller and experiment changes separate |
| P3: optional/debug | Interactive viewer, deep interlocks, state-conditioned critic plots, calibrated SOC/quantile extensions when justified | Additional data/models/dependencies required. Do not implement decorative radar or misleading mixed-unit Sankey |

Audit checks confirmed 504 forecast records, 338 market rows and 96 settlements
per network in the sampled completed variant, 481 episode observations and 480
control transitions, and selective readback availability rather than assumed
complete selection telemetry. No tests or simulations were run because this
task introduced no executable change. Git whitespace checking and final status
are reported with the handoff.

Validation of the report itself found 84 unique catalogue IDs covering 1-84,
no trailing whitespace, ASCII text, and no broken relative Markdown links.
`git diff --check` passed. As the audit is untracked, Git's tracked diff/stat
does not include its contents; its whitespace was checked separately.

Final working-tree status:

```text
## feat/forecast-provider-adapter...origin/feat/forecast-provider-adapter
?? docs/environments/eftso-visualization-architecture-audit.md
```

The only intended new working-tree file is this audit Markdown. No source or
result files are modified; no commit or push is performed.

EFTSO VISUALIZATION AUDIT COMPLETE
