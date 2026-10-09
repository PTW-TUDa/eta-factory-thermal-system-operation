# Coupled MBC bid-to-action audit

## Scope and result

Audit date: 2026-10-09. Branch: `feat/forecast-provider-adapter` at `f058de9`.
Inputs are the completed B0, F2/Ridge and F3/Oracle runs in
`eta_heating_networks/results/EXP-2026-10-09-coupled-forecast-v3/`.
See [the forecast pilot](coupled-mbc-forecast-pilot.md) for the unchanged experiment design and system KPIs.

Quantitative differences reach local agent requests, but cannot affect the written
FMU action unless the activation/direction decision changes. The first loss occurs
at residual bidding (A), clearing (B), a heat-pump source-side bottleneck (C), or
binary/fixed-temperature actuation (D), depending on the chain. This is not an
unresolved algorithm-permission problem or evidence of an FMU failure.

No production code, forecast model, strategy, accounting, FMU or live configuration
was modified. No new simulation, commit or push was performed. The new analysis
module reads saved artifacts and calls existing clearing-accounting/action methods
on isolated objects without setup, controllers, market clearing or FMU execution.

## Evidence and temporal alignment

The analysis reconstructs all allocations through the original
`TraderAgent._process_clearing()`. A cleared product of Q kWh covering n trading
slots contributes Q/n kWh to every corresponding 900 s delivery slot. Forward
products are included, with their original issue time and lead time.
The reconstruction matches all 96 completed settlements per market and variant.

For each of 480 control transitions per variant, local requests are recomputed
with the actual `set_actions()` and the preceding saved observation. The action
adapter and validation-only `MBCActionMap` are then applied. ETA-Ctrl's
`RuleBased.predict()` concatenates into a Box(float32) buffer. Replaying this cast
reproduces all 23,040 recorded action scalars across the three variants within
1e-9 absolute tolerance. HP's 338.15 K consequently appears as 338.1499938964844 K.
The three full physical episodes remain exactly identical.

Episode row 0 is reset. Request at t=i*180 s uses row i as observation and is
written in row i+1. The legacy `hour` column is not used to identify transitions.
For a forward bid, the delivery comparison starts at issue+lead, not at issue.
`allocation_sources.csv` retains the issue/product/lead origin of every delivery slot.

The saved market log aggregates participants by market and product. It does NOT
retain bilateral buyer-seller matches or raw local requests. Requests here are
replayed, not falsely reported as saved measurements. Associations in
`representative_chains.csv` are by market/delivery slot, not a claimed exclusive
consumer-to-producer causal link. Shared prices, MAR decisions and other bids can
redistribute allocations to several components.

## Architecture trace

1. `ConsumerAgent.trade()` obtains a provider forecast, converts the raw negative
   withdrawal sign into positive market demand, and calls `demand_prescribed()`.
2. `demand_prescribed()` subtracts existing net BUY coverage. It clamps residual
   positive demand at zero, applies product duration and allocation factors.
   `demand_pricing()` submits BUY at the configured market limit.
3. `MarketAgent.clear()` applies the unchanged double auction, MAR rejection and
   uniform-price rule. Saved `cleared_buy_*`/`cleared_sell_*` are product kWh.
4. `TraderAgent._process_clearing()` distributes these kWh into delivery slots.
   `cleared_energy_pos` is SELL magnitude, `_neg` is BUY magnitude. Two-market
   HP/HEX also retain product-specific market fields.
5. At every 180 s control step, `set_actions()` reads the current slot. Its
   numeric `fSetPoint` request is a POWER in kW for converters, HP and HEX.
6. Coupled `MBCController._to_mbc_action_vector()` calls
   `MBCComponentActionAdapter.adapt()`. This replaces the numeric power request
   with a fixed component-specific TEMPERATURE when ON, or zero when OFF.
   It preserves only storage ON and loading direction.
7. ETA-Ctrl casts to its float32 action buffer. `HeatingNetworks.step()` applies
   a shape/bounds/finite-value check and passes the action through unchanged.
   ETA-Ctrl sets action state and `SimEnv.simulate()` passes external inputs to
   the FMU. `state_variables.csv` provides the exact external identifiers.
8. FMU selectors, flow-control sequencing and physical interlocks determine
   selected commands and physical response. Actual heat flow is measured in kW,
   not the previously requested agent power. A temperature action is not a
   guarantee of delivering the allocated kWh.

### Per-component mapping and sensitivity

Let S and B be total allocated SELL and BUY kWh in the active 900 s slot.
All rows below use `is_power_controlled=true`. Both stores use
`orientation_storage_mode=false`, `is_heat_storage=true`.

| Component | Market role / input allocation | Local requested action | Written FMU action | Sensitivity |
|---|---|---|---|---|
| CHP1 | HNHT SELL, S | ON iff S-B != 0, power=4*abs(S-B) kW | ON plus 59/74 degC in heating/production mode | Continuous request, binary + fixed-temperature actuation |
| CHP2 | HNHT SELL, S | Same as CHP1 | Same as CHP1 | Continuous request, binary + fixed-temperature actuation |
| CondensingBoiler | HNHT SELL, S | Same as CHP1 | Same as CHP1 | Continuous request, binary + fixed-temperature actuation |
| VSI | HNHT BUY to load, SELL to unload | ON iff S != 0 or B != 0, load iff S-B < 0 | ON and loading bit only | Binary activation + sign-threshold direction |
| HVFA | HNLT BUY to load, SELL to unload | Same as VSI | ON and loading bit only | Binary activation + sign-threshold direction |
| HP1 | HNHT SELL heating, HNLT BUY source heat | Q=min(Qhot,Qcold*COPideal/(COPideal-1)), ON iff Q>0, power=4*Q kW | ON plus 338.15 K | Piecewise/min-constrained request, binary + fixed-temperature actuation |
| HEX1 | HNHT withdrawal/BUY side, HNLT injection/SELL side | With heating=true/additional_producer=false: Q=HNLT allocation, ON iff Q>0, power=4*Q kW | ON plus 44/38 degC in heating/production mode | Continuous cold-side request, binary + fixed-temperature actuation |

HP's COPideal uses current hot/cold return temperatures in Kelvin. A changed
nonlimiting side can disappear in the local min() before reaching the adapter.
For this HEX configuration, HNLT allocation alone controls activation. Absence of
a separate HNHT BUY allocation does not force it OFF. This is existing asymmetric
design, not changed by the audit. Its physical transfer remains HNHT to HNLT.

OCTM is only included as structural context: HNLT BUY, local power=4*abs(S-B),
written ON plus fixed 40/34 degC. Its allocation remains unchanged in these runs.
No redesign of the structural OCTM/HVFA strategy is implied.

All 16 exact Python/FMU action names and FMU value references are exported in
`fmu_action_contract.csv`. Prefixes are `HNHT.CHP1System`, `HNHT.CHP2System`,
`HNHT.CondensingBoilerSystem`, `HNHT.VSIStorageSystem`, `HNLT.HVFASystem`,
`HNHT_HNLT.HeatPump1System`, `HNHT_HNLT.HeatExchanger1System`, and
`HNLT.OuterCapillaryTubeMats`. They address `control.bSetStatusOnAlgorithm` plus
`setSetPoint.fSetPointAlgorithm`, or `localSetParameters.bLoadingAlgorithm` for stores.

### Selection versus physical response

All eight saved top-level `bAlgorithmModeActivated` values are 1. HNHT/HNLT
algorithm permission is 1 throughout the 480 transitions. For HP1, recorded
top-level selected ON matches written ON at all steps. Nested selected setpoint
matches the written HP setpoint exactly. No loss first occurs at controller
selection. Compressor physical status may persist after OFF or depend on
downstream FMU dynamics: 245 requested ON samples versus 257 physical ON samples.
This does not explain the cross-variant equality because the command histories
are already identical before selection.

FMU XML valueReference aliases additionally establish that VSI's saved
`controlState.bStatusOn` is its selected ON signal, and HVFA's saved `bLoading`
is its selected loading signal. Both match written commands at all steps.
Other components' selected ON/setpoint outputs are not saved, and must not be
replaced by actual physical status. Modelica connection evidence and activation
configuration establish the path, but do not provide missing runtime readbacks.
The inherited ThermalSystemsControlLib selector implementation is not contained
in this repository. E/F cannot be tested as a differential cause with these
artifacts because no differing written commands exist.

## Representative numerical chains

All timestamps are on 2024-11-01 UTC. Heat flow is the raw saved meter kW sampled
after the first 180 s transition, not an interval mean. Forecast demand below is
positive withdrawal kW after sign conversion.

### Largest Oracle short-product demand difference, 07:30 UTC

UnderfloorHeating, HNLT, 900 s product, lead 0. HVFA is the variable selling
participant in this network interval, not an asserted bilateral counterparty.

| Variant | Forecast kW | Consumer BUY bid / cleared kWh | HVFA SELL allocation kWh | Requested ON/load | Written ON/load | Selected load | Physical ON / meter kW |
|---|---:|---:|---:|---|---|---|---|
| B0 | 0.064438 | 0.016109 / 0.016109 | 22.359438 | 1 / 0 | 1 / 0 | 0 | 1 / 11.870995 |
| Ridge | 0.359759 | 0.089940 / 0.089940 | 22.797105 | 1 / 0 | 1 / 0 | 0 | 1 / 11.870995 |
| Oracle | 4.650805 | 1.162701 / 1.162701 | 23.749497 | 1 / 0 | 1 / 0 | 0 | 1 / 11.870995 |

HVFA has no market-controlled temperature/power setpoint. Its selected ON signal
is not recorded. First collapse: D, local binary storage control.

### Forward bid and boiler delivery, 02:00 issue to 03:00 delivery

HNHT StaticHeating, 3600 s product, 3600 s lead. Residual bids differ from forecasts
because previous forward BUY coverage has already been committed.

| Variant | Forecast kW | BUY bid / cleared kWh | VSI BUY on this product kWh | Boiler SELL on this product kWh |
|---|---:|---:|---:|---:|
| B0 | 0.149848 | approximately 0 / approximately 0 | 12.823456 | 0 |
| Ridge | 0.059547 | 0.009744 / 0.009744 | 20.319444 | 7.505732 |
| Oracle | 0.149848 | approximately 0 / approximately 0 | 12.823456 | 0 |

At 03:00, including every prior/current product, boiler allocation is
3.476929 kWh in B0/Oracle versus 4.428060 kWh in Ridge. Its power request changes
13.907716 to 17.712239 kW. Written ON and temperature remain 1 and 59 degC.
Physical status is 1 and measured heat flow 5.062390 kW in all three variants.
First collapse: D, fixed-temperature adapter. This also illustrates why a
forecast-to-single-producer causal assignment cannot be read from aggregate logs:
small residual-demand changes redistribute much larger shared market positions.

### Heat pump, 00:00 UTC and source bottleneck

At 00:00, HNHT SELL allocation is 6.196250 kWh in all variants. HNLT BUY allocation
is 0.292089 kWh in B0/Oracle versus 0.289077 kWh in Ridge. Local power changes
1.194224 to 1.181911 kW. Requested and written ON are 1, written and nested
selected setpoint are 338.149994 K, physical compressor is ON, and heat flow is
7.777988 kW in every variant. First collapse: D, fixed-temperature adapter.

At 15:45, Ridge HNHT allocation increases 5.885039 to 5.886650 kWh, while HNLT
source allocation remains 3.862410 kWh. Local requested power is unchanged at
15.807933 kW because the source-side term is limiting. Written ON/setpoint and
physical heat flow are unchanged at 1 / 338.149994 K / 17.194819 kW.
First collapse: C, local quantity bottleneck.

### Examples of earlier collapse

A: At 11:00, StaticHeating's 3600/0 forecast changes 0.081890 to 0.015457 kW
with Ridge. Both residual bids and cleared quantities are zero.
B: At 07:00, UnderfloorHeating's 3600/3600 forecast and bid change 5.284738 to
1.132096 kW/kWh, but both cleared quantities are zero. In this window HNLT
forward products lack a selling counterpart for these consumer bids.

## Collapse frequencies

Forecast cohort: 504 selected consumer/product/issue pairs for each comparison
against B0. Counts use 1e-9 absolute tolerance, no cross-horizon pooling.

| Forecast stage | Ridge vs B0 | Oracle vs B0 |
|---|---:|---:|
| No differing forecast | 24 | 336 |
| A: changed forecast, same submitted bid | 46 | 7 |
| B: changed forecast/bid, same consumer clearing | 187 | 0 |
| Changed forecast survives through consumer clearing | 247 | 161 |

Component cohort: seven controllable components times 96 delivery-period starts
= 672 comparisons per variant. These are NOT a continuation of the 504 consumer
rows, and the counts must not be added into one funnel.

| Allocation-to-action stage | Ridge vs B0 | Oracle vs B0 |
|---|---:|---:|
| Allocation unchanged | 474 | 576 |
| C: changed allocation, same effective local power (HP) | 1 | 0 |
| D: changed allocation, same binary storage request | 112 | 96 |
| D: changed power request, same adapter action | 85 | 0 |
| E/F: differing written commands reaching selectors/FMUs | 0 applicable cases | 0 applicable cases |

Ridge's changed periods: HVFA 96, VSI 16, boiler 37, HP 49 (48 D, 1 C).
Oracle's changed periods: HVFA 96 only. CHP1, CHP2, HEX and OCTM allocations do
not differ. Expanding each period to its five control steps gives Ridge C=5,
D=985 and Oracle D=480. All written actions remain equal. E/F zeros indicate
absence of differential inputs, not independent validation of selector/physics
sensitivity. Results including contextual OCTM are separately stored in JSON.

## Counterfactual sensitivity and research consequence

For each of seven components plus contextual OCTM, the audit selects an observed
active B0 interval and scales every allocated thermal-side quantity by
50, 75, 100, 125 and 150 percent at fixed observation. The original agent and
adapter are reused. All 40 checks produce the same written action vector.
The 125/150 percent cases are interface probes, not necessarily feasible trades.

The scalar power requests vary, for example CHP1 6.520521-19.561564 kW,
CHP2 8.879500-26.638500 kW, boiler 8.854017-26.562051 kW,
HP 7.903966-23.711899 kW and HEX 16.324827-48.974481 kW.
Storage requests contain no scalar power at all. No physical counterfactual was
simulated. At identical initial state and complete inputs, rerunning an FMU
would not test a new input sensitivity. Counterfactual selected/physical outputs
are therefore not mislabeled as newly measured values.

More energy does not change the physical temperature/power target or ON duration
inside the same activation region. It CAN change ON duration across periods if
an allocation becomes zero, HP's feasible two-market quantity becomes zero, or
storage net allocation changes loading sign. These thresholds were not crossed
by the forecast comparison. The result combines structural magnitude-insensitivity
with scenario-specific persistence of binary decisions. It is not evidence that
forecasts can never affect physical control in another scenario.

Strongest immediate levers are HP and boiler: their changed quantity-sensitive
requests demonstrably reach the adapter and are discarded. HVFA is the largest
allocation recipient, but using it to realize quantitative dispatch would require
an explicitly authorized change to storage control, not a forecast-model change.
HEX/CHPs have the same structural fixed-temperature limitation, but no changed
allocations in this day. They are weaker first intervention targets here.

To realize value from forecast changes within these positive-allocation regions,
some quantity-sensitive local actuation is needed. Improving Ridge alone is
insufficient. This need not require a new continuous-power FMU port: a separately
designed energy-tracking duty decision or bounded temperature-control policy
could use existing interfaces while retaining physical interlocks. Neither is
implemented or claimed validated here.

Minimal next experiment, requiring a new implementation approval: choose HP or
boiler, define and test an explicit allocation-to-delivered-energy contract, and
compare fixed-temperature baseline with one quantity-sensitive local policy on
a prespecified active window. First verify differing allocations produce differing
written and selected commands without violating constraints. Then compare Oracle
and Persistence under that same policy with existing official cost/CO2/temperature
KPIs and physical delivery error. Do not tune forecasts and local control together
or redesign OCTM/HVFA to manufacture an improvement.

### Paper-oriented conclusion

Improved forecasts changed consumer bids and thermal-market allocations without
changing the physical trajectories in the evaluated 24 h window. An offline
reconstruction reproduced the recorded FMU actions and located the loss of
quantitative sensitivity before controller selection. Storage allocations were
mapped to binary activation and loading direction, while quantity-sensitive
producer requests were replaced by fixed temperature setpoints. These mappings
preserved the same commands across the forecast variants. The result limits the
interpretation of reduced consumer balancing to market-level performance in this
case. Demonstrating system-level benefits requires either decision-threshold
crossings in a representative scenario or a separately validated quantity-sensitive
local control policy.

## Artifacts, inspected files and validation

Final artifacts: `eta_heating_networks/results/bid_to_action_audit_20261009_v4/`:
`summary.json`, `forecast_comparisons.csv`, `component_comparisons.csv`,
`action_trace_B0/F2/F3.csv`, `representative_chains.csv`, `allocation_sources.csv`,
`sensitivity.csv`, `fmu_action_contract.csv`, `provenance.json`.
Earlier audit versions are retained and not overwritten. Input hashes are checked
against the pilot manifest before analysis. Provenance contains input/source hashes,
including related Modelica system files for context, not a claim that every
hashed Modelica file was exhaustively inspected.

Exact inspected production paths under `eta_factory_thermal_system_operation/`:
- `eta_heating_networks/controller/{mbc_controller.py,eta_heating_networks_mbc_agents.json}`
- `eta_heating_networks/heating_network_utils/{action_maps.py,mbc_interface.py}`
- `eta_heating_networks/experiments/mbc/{state_variables.csv,forecast_metrics.py}`
- `eta_heating_networks/environment/eta_heating_networks_sim.py`
- `eta_heating_networks/environment/eta_heating_networks.fmu` (XML only)
- `eta_hnht_only/controller/mbc_controller.py`
- `utils/mbc_utils/components/{consumer,converter,trader,market,storage,heat_pump,heat_exchanger}.py`
- `utils/mbc_utils/models/{quantity_models,pricing_models,market_models}.py`
- `simulation_models/ETAFactoryThemalSupplySystems/Systems/HNHT/{CHP1System,CHP2System,CondensingBoilerSystem,VSIStorageSystem}.mo`
- `simulation_models/ETAFactoryThemalSupplySystems/Systems/HNLT/HVFAStorageSystem.mo`
- `simulation_models/ETAFactoryThemalSupplySystems/Systems/HNHT_HNLT/{HeatPump1System,HeatExchanger1System}.mo`

Also inspected read-only: `.venv/Lib/site-packages/eta_ctrl/agents/rule_based.py`,
`eta_ctrl/envs/{base_env,sim_env}.py`, the pilot manifest and each variant's episode,
market log and derived audit CSVs. No installed package was modified.

New files are this note, `experiments/mbc/bid_to_action_audit.py`, and
`tests/test_bid_to_action_audit.py`. Existing tracked files remain unchanged.
Focused audit/action-adapter/HP/HEX/storage tests: 40 passed. Ruff and formatter
checks pass for new Python files. No full-suite rerun is required for an isolated
offline audit; the existing pilot milestone reported 756 passed.

Reproduce from the repository root with a fresh output directory:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.bid_to_action_audit --output eta_factory_thermal_system_operation/eta_heating_networks/results/bid_to_action_audit_new
```
