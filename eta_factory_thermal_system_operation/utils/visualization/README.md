# Visualization

## Purpose

Reusable offline Matplotlib utilities for publication figures and engineering
analysis of saved EFTSO results. The shared layer accepts explicit plotting
views, so additional use cases and controllers can supply their own adapters.
V1 includes one coupled HNHT/HNLT MBC adapter and report recipe.

Plotting saved artifacts requires no simulator, FMU startup, live connection,
controller execution, forecast fitting, network access or W&B session.
NumPy, pandas and Matplotlib provide the numerical and rendering dependencies.

## Architecture

```text
native result artifacts (read-only)
    -> use-case adapter
    -> validated visualization contracts
    -> generic plotting functions
    -> offline artifact export
```

Views own copies of their DataFrames. Adapters declare signal meanings;
renderers do not infer physical sides or controller semantics from column names.
Official KPIs are adapted from saved evaluation data rather than recomputed.

## Package boundaries

- `utils/visualization/`: generic contracts, validation, styles, renderers and
  artifact export; no use-case, ETA-Ctrl, controller or FMU-runtime imports.
- `eta_heating_networks/heating_network_utils/visualization_adapter.py`: coupled
  signal names, units, physical sides, clocks, cohorts and saved-artifact gates.
- `eta_heating_networks/experiments/mbc/plot_results.py`: explicit offline recipe.
- A future `eta_hnht_only` adapter would own legacy HNHT mappings. It is not
  implemented by V1; shared code must not import it.

Paths above are relative to `eta_factory_thermal_system_operation/`.

## Contracts

`contracts.py` defines:

- `RunContext`: experiment, scenario, variant, run, use case, timezone-aware
  start, sampling time and optional seed.
- `SignalSpec`: unit, quantity kind, evidence stage, timestamp phase, evidence
  origin, source column and optional network/component/agent/polarity.
- `ForecastView`, `ClearingView`, `SettlementView`, `ActionTraceView`,
  `PeriodEnergyView` and `KPIView`: narrow views with explicit identities.
- `PlotStyle`: caller-supplied variant labels and colors.

View validation rejects missing required columns, duplicate/unsorted identities,
invalid clock relationships and incompatible signal metadata.
Select network, agent, product duration and lead explicitly where applicable.
Do not combine incompatible horizons or network boundaries implicitly.

## Evidence stages

| Stage | Meaning |
|---|---|
| `REQUESTED` | Controller request, distinct from physical delivery |
| `WRITTEN` | Command written at the interface |
| `SELECTED` | Readback of the command actually selected |
| `PHYSICAL` | Observed physical response or status |
| `DERIVED` | Explicitly derived diagnostic quantity |
| `REPLAYED` | Offline reconstruction, not recorded controller telemetry |
| `EXOGENOUS` | External input or reference information |

Stage and evidence origin are separate metadata: a reconstructed request has
`REQUESTED` stage and `REPLAYED` evidence origin.
`SELECTED` requires a measured readback or verified alias.
Missing SELECTED evidence remains missing; never backfill it from WRITTEN,
REQUESTED or physical status.

## Time semantics

The coupled adapter applies these recorded conventions, not universal assumptions:

- Episode row 0 is reset, not an operating interval.
- Command interval `[t, t + dt)` is paired with the subsequent physical/readback
  endpoint `t + dt`; plotting must retain this phase distinction.
- Forecast issue time differs from its delivery window
  `[issue + lead, issue + lead + duration)`.
- Scenario and evaluation clocks use the recorded, validated offset.
- Settlements use 900 s delivery slots. Full-product clearing quantities are not
  added again to the allocated delivery-slot quantities.
- The final terminal reconstruction closes the last settlement period once;
  it is not another clearing event.
- Legacy `hour` is not an implicit join key.

Adapters for other saved formats must verify their own reset and clock rules.

## Units

Keep instantaneous power `kW`, interval/cumulative energy `kWh`, temperature
`degC`/`K`, temperature error `K`, cost `EUR`, price `EUR/kWh` and Boolean
status `1` distinct. Unit conversions belong in the adapter and provenance.
Saved official KPI unit strings are retained.

The coupled adapter retains positive BUY/SELL magnitudes and signed balancing
energy. Gross balance sums absolute component-period values, not the absolute
network net. Network sides and consumer/structural cohorts remain distinct.
The HP zero-K OFF sentinel is a display gap, not a measured temperature; native
values remain unchanged. Binary storage modes are not temperature setpoints.

## Supported V1 Plots

| Module | Implemented API |
|---|---|
| `forecast.py` | `plot_forecast_timeline`, `plot_forecast_horizon_heatmap`, `forecast_scores` |
| `market.py` | `plot_market_balance`, `balancing_summary` |
| `actions.py` | `plot_bid_to_action_timeline`, `plot_component_mechanism`, `plot_requested_vs_delivered` |
| `comparison.py` | `plot_kpi_comparison`, `metrics_from_evaluation`, `metrics_from_result` |
| `artifacts.py` | `ArtifactExporter.export`, `ArtifactExporter.finish`, `file_hash`, `data_hash` |

Renderers return Matplotlib Figures for explicit export. Styles are scoped with
`rc_context`; they do not leave global `rcParams` changes.
Aligned decision-chain panels show network/delivery-period association, not
unrecorded bilateral matching.

## Supported V2 Plots

V2 extends the same views/exporter; it does not replace the V1 recipe.
New contracts are `DispatchView`, `PowerView`, `TemperatureView` and `CollapseView`.

| Module | Implemented V2 API |
|---|---|
| `market.py` | `plot_market_timeline`, `plot_agent_bids`, `plot_agent_allocation`, `plot_allocation_stack`, `plot_market_products`, `plot_component_balance`, `plot_cumulative_balance` |
| `physical.py` | `plot_component_dispatch`, `plot_component_power`, `plot_network_temperatures`, `plot_temperature_error` |
| `diagnostics.py` | `plot_chain_collapse`, `plot_transfer_relations` |

Market/product renderers require explicit networks and variants. Issue-time
plots show full-product quantities; delivery-time allocations distribute products
into slots once. Never add the two views together. Clearing views retain only
`record_type=clearing`; terminal reconstruction closes settlement, not clearing.
Dispatch accepts categorical intervals: component ON, system ON, off, loading,
discharging or unknown. Storage direction comes from recorded loading signals,
not inferred from ON. System ON does not establish burner activity or heat transfer.
Power facets preserve signed native kW and declared meter sides.
Temperature targets/errors reuse the coupled evaluator's existing requirements.
Collapse plots keep consumer-product, component-step and component-period
denominators separate. Transfer scatters retain replay/runtime origins and
recorded clipping/fallback modes; they contain no fitted causal model.

## Coupled HNHT/HNLT Recipe

From the repository root, with dependencies and these completed artifacts present:

- `eta_heating_networks/results/EXP-2026-10-09-coupled-forecast-v3/`
- `eta_heating_networks/results/bid_to_action_audit_20261009_v4/`
- `eta_heating_networks/results/EXP-2026-10-09-coupled-boiler-mechanism-v2/`

These paths are beneath `eta_factory_thermal_system_operation/`.
The reader validates saved gates, source compatibility, clocks and known totals.

```powershell
poetry run python -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.plot_results --help
poetry run python -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.plot_results --recipe-id v1-local
```

Use a fresh recipe ID for each generation; existing directories are rejected,
not overwritten. Keep IDs short on Windows for external PDF-tool path limits.
`--results-root` selects a saved-results archive.
`--window-start-hour` and `--window-end-hour` select the synchronized window
(default 06:00-12:00 UTC); the choice is recorded.
This CLI performs no simulation, replay generation or provider execution.

Generate the compact V2 market/dispatch report from the same saved evidence:

```powershell
poetry run python -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.plot_results --recipe-version 2 --recipe-id v2-market-dispatch
```

V2 includes 18 figures / 54 exports. Its overviews and transfer relations use
the full 24 h evidence; the window options remain for V1 and are explicitly
recorded as not filtering V2. Missing products/prices/states remain unavailable.

## Native Single-Run Input

`--input-mode auto` (default) recognizes the complete historical cohort;
otherwise it discovers native `<run>_<episode>_episode.csv` files recursively,
excluding `plots/`. Explicit `cohort`/`single-run` modes are also available.
Multiple candidates require a narrower root or `--run-name` (run prefix or episode
stem); no arbitrary selection occurs. Native `<run>_info.json` must provide
start/sampling metadata. Legacy `hour` is never used to guess the clock.

For an ordinary completed MBC run, from repository root:

```powershell
poetry run python -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.plot_results --results-root eta_factory_thermal_system_operation/eta_heating_networks/results/SMOKE-2026-10-14-mbc-viz --recipe-version 2 --recipe-id smoke-v2 --window-start-hour 0 --window-end-hour 1
```

Single-run V2 reuses the same contracts/renderers and derives interval counts
from saved timing, not a fixed 24 h/96-period assumption. Default display window
is the full recorded run. Outputs stay under the native series `plots/<recipe>/`.
Forecasts/truth can be read from saved market diagnostics; post-hoc target windows
may extend beyond the physical run. No forecast provider or replay is executed.
Missing audit, cross-provider or paired C0/C1 evidence produces explicit
generated/skipped entries with reasons in the manifest/report.

## Output

The current recipe exports 14 figures in PDF/SVG/PNG (42 files), plus
`plot_manifest.json` and `report.md`, under:

```text
eta_factory_thermal_system_operation/eta_heating_networks/results/
  EXP-2026-10-09-coupled-forecast-v3/plots/<recipe-id>/
```

The manifest records source SHA256 hashes, code provenance, contexts, specs,
filters, clock/unit rules, missing capabilities and validation.
Sources are rehashed at completion and never rewritten.
PDF/SVG omit volatile dates; deterministic output is supported within the same
installed Matplotlib/font environment, not promised across platforms.
PNG previews are 300 dpi. Generated plots are runtime artifacts, not source files.
Keep them ignored and out of commits; do not treat old plot exports as native inputs.

## Adding a New Use Case

1. Implement a read-only adapter outside the shared visualization package.
2. Define `SignalSpec` metadata and `RunContext` for each view.
3. Map and validate clock, unit, physical-side and evidence-stage semantics.
4. Reuse the shared renderers and explicit exporter in an offline recipe.
5. Add semantic tests for identities, signs, missing evidence and source integrity.

## Validation

From the repository root:

```powershell
poetry run python -B -m pytest -p no:cacheprovider eta_factory_thermal_system_operation/tests/test_visualization.py eta_factory_thermal_system_operation/tests/test_coupled_visualization.py -q
```

Tests cover contracts, no mutation/backfill, offline imports, source preservation,
unit/clock mapping, saved-artifact checks and deterministic exports.

## Limitations

- SELECTED readbacks are not available for every component.
- No individual order-price/order-book or bilateral-matching visualization.
- No calibrated storage SOC or predictive quantile plots.
- Coupled RL visualization and paired sim-to-real recipes are outside V1/V2.
- Runtime selected/physical collapse beyond identical written actions is not
  identifiable from this audit. HP source-side heat is not an independent meter;
  the single-sided HEX meter cannot establish measured losses.
- Native input uses saved run agent config when present, otherwise the explicitly
  declared coupled topology (recorded as such). Unknown trader mappings and
  random slices without a saved actual start are rejected, not guessed.
