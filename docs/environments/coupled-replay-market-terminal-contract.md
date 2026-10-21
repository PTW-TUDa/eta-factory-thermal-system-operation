# Phase 2D: replay market information and terminal contract

## Phase 2D.1 update: approved tariff policy and priced closure

The owner approved the exogenous tariff assumption and existing-rule terminal
settlement. The implementation starting from integrated HEAD `6135bbd` now uses
`REVISION-A-MARKET-TERMINAL-v2` and
`assumed_exogenous_known_ahead_tariff_v1`. Historical publication remains
**NOT VERIFIED**. Ordinary MBC and physical smoke budgets are unchanged.

The replay-only terminal hook now completes `get_state(..., 0)` at 604800,
then invokes the actual System Operator balancing function and existing trader
`process_msg`, without bids, auctions or another physical integration. In the
verified empty post-horizon accepted book, the existing formula returns
0.3 EUR/kWh, not a stored replacement constant. Earlier Phase 2D's interpretation
that a new auction was required was too restrictive: the balancing function
itself requires only the rolled book and configured market limit. No alternative
balancing formula, carried-forward rate or new thermal clearing price is used.

The hook validates ledgers on copies, detects already settled intervals, refuses
unknown prices or outstanding obligations, and persists network-specific records.
Repeated finalization is a no-op with the same receipt, not a second settlement.
See [terminal settlement and weekly readiness](coupled-replay-terminal-settlement.md)
for the exact lifecycle, tests, limits and remaining physical-run gates.

**No new physical FMU run, training, commit or push.** The following sections are
the preserved **historical Phase 2D checkpoint**, including its then-unpriced
terminal policy and pending owner decisions. They do not describe v2 behavior.

## Historical Phase 2D checkpoint

2026-10-20; `feat/paper-scenario-replay-builder`, HEAD `daf2a55` plus preserved WIP.
See [physical boundary analysis](coupled-replay-boundary-analysis.md) for the
unchanged 24.5-h evidence and unresolved thermal operating-quality assessment.
**No FMU execution, ML training, source regeneration, commit or push in this task.**

## Decision and scientific status

Implemented **opt-in** `REVISION-A-MARKET-TERMINAL-v1`, versioned in
`experiments/mbc/replay_market_contract.json`. It provides:

- Complete-delivery eligibility **before** any new agent bid or price request.
- A three-column external tariff interface with explicit assumed availability,
  unchanged archive values/parser/window means, and strict finite coverage.
- Preservation of all accepted commitments, plus a fail-closed terminal audit.
- Existing copied terminal energy reconstruction, explicitly separated from
  incomplete terminal balancing money. No new closing-price convention is adopted.

**Technical price/horizon checks PASS. The scientific 168-h benchmark remains
BLOCKED** pending acceptance of the information/financial endpoint assumptions,
explicit full-week runtime integration/approval and operating-quality criteria.
The contract is not automatically enabled in ordinary evaluation or prior smokes.

## Actual decision and accounting path

`HNHT-only MBCController.control_rules` supplies the reused coupled controller loop:
read current observation -> every trader `get_state` -> archive a completed 900-s
ledger when control_step=0 -> select scheduled products -> replay eligibility
hook -> consumer Persistence/quantity/pricing and converter/HP price windows ->
MarketAgent uniform double auction -> trade messages -> future 900-s ledger slots
-> System Operator balancing messages for the preceding completed interval ->
existing action adapter -> later physical observation/integration.

The shared loop has **five added lines**: two optional hook sites, absent by
default. There is no use-case import, altered clearing/quantity/pricing formula,
product redefinition, action mapping, settlement equation or parameter change.
Rejected offers never reach `trader.trade` or `market.clear`. `trader.get_state`
still runs, so existing allocations continue to mature and be accounted for.

Consumer demand is signed kW; demand_prescribed preserves BUY-minus-SELL residual
coverage and converts product power to kWh. Clearing messages distribute accepted
product energy evenly over its 900-s slots, retaining aggregate/per-market prices.
BUY and SELL quantities are nonnegative; positive/negative signed balancing is
computed with the existing consumer/converter/storage/operator/HP/HEX semantics.
`cost_balancing_energy_<network>` stores a **unit price**, EUR/kWh, not EUR;
money requires signed energy times that price. No alternative accounting is added.

## Price-information audit

Preprocessing source: `eta_heating_networks/data/update_scenario_data.py`;
runtime readers: ConverterAgent, HeatPumpAgent, DynamicObject, pricing_models,
SystemOperatorAgent and the existing EpisodeEvaluator. The frozen 38-column
archive contains delivery/measurement timestamps, **not publication timestamps**.
CHP-index `valid_from` entries do not establish announcement dates. No authoritative
publication-history artifact was found in the inspected input/interface chain.

| Quantity | Source / unit / sign | Actual lookup and availability |
| --- | --- | --- |
| Electricity purchase tariff | `electricity_price_euro_per_kWh`; source Strompreis EUR/MWh / 1000 + 0.1466 EUR/kWh | Converter and HP product-window arithmetic mean over [t+lead,t+lead+duration); future archived values requested; exogenous availability ASSUMED, not historically verified |
| Gas tariff | `gas_price_euro_per_kWh`; preprocessing constant 0.08 EUR/kWh | Converter product-window mean, including future windows; generation rule VERIFIED, historical tariff publication NOT VERIFIED |
| Feed-in tariff | `feed_in_tariff_euro_per_kWh` = archived quarterly `chp_index` + 0.0885 EUR/kWh | Converter `_feed_in_price` future-window mean; credits enter cost with generation sign; index validity is not publication evidence |
| CHP self-consumption remuneration | `chp_remuneration_self_consumption_euro_per_kWh`, generated 0.04 EUR/kWh | Current observation used by external-cost evaluation; MAS `_feed_in_price` prefers the feed-in curve when present, so this is not a separate active future-price reader in the current MAS |
| CHP index | Archived `chp_index`, EUR/kWh | Intermediate tariff construction; not an independent MAS forecast; publication evidence absent |
| Electricity CO2 intensity | `electricity_CO2_intensity_gCO2_per_kWh` from reindexed source emission factor | Post-hoc EpisodeEvaluator, gCO2/kWh converted to kgCO2; not a bid price or approved known-future price channel |
| Gas CO2 intensity | `gas_CO2_intensity_gCO2_per_kWh`, generated 202.4388 gCO2/kWh | Post-hoc evaluation; no carbon-price trading or publication timestamp |
| Thermal clearing prices | Uniform auction on current admitted bids, EUR/kWh | Endogenous online calculation, not an archived external tariff; inherits the declared information assumptions of its bids |
| Balancing rates | SO: max(0,current price_neg/price_pos)+positive_market_limit, EUR/kWh | Generated after current auction, used to bill the preceding completed interval; not an archived future series |
| Storage book prices | Accepted ledger prices and accumulated acquisition costs, EUR/kWh / EUR | Endogenous accounting state, no separate future archive |
| Bid limits and cost coefficients | Existing +/-0.3 EUR/kWh willingness bounds; operating EUR/h and ramp EUR/event coefficients | Fixed declared controller parameters, not historically published prices; unchanged |
| HEX / paired HP prices | Existing fixed limit/zero HEX cases; HP heating cost bid and paired source-side zero bid | Endogenous offer construction, not an extra external forecast curve |

External purchase coefficients need not be positive: the adapter preserves signed
archived values, without abs/clipping. External evaluation retains positive
expenses and negative feed-in/self-consumption credits. No tariff conversion or
KPI formula is changed. This review does not certify the tariff formula as a
historically valid retail contract.

### Chosen interface policy

Policy A, historically verified publication, cannot be implemented honestly with
the available metadata. Policy B is implemented only with explicit assumption
acknowledgement: the frozen exogenous tariff schedule is treated as available for
admitted products throughout the synthetic episode. It is **not** renamed published
day-ahead data or a historically causal price backtest. Policy C is the default
fail-closed behavior when acknowledgement is absent.

`ReplayPriceWindow` exposes only one approved price column as `value`, signed
EUR/kWh, and its elapsed-second index. It has no demand/ambient/Oracle interface.
The contract holds only the three tariff projections and provenance, not future
load frames. Source/bundle validation and before/after CSV hashes guard projection;
ordinary DynamicObject parsing is reused for exact numeric compatibility.
Each query requires an admitted current product, a full minute-aligned interval
inside the archive, finite values and complete coverage. Missing data raises;
HP's ordinary current-price fallback cannot mask an error in this adapter.

The policy is invariant across S1/S2/S3, both ambient variants, and future forecast
providers. Binding does not change consumer providers. Approved causal Persistence
history remains a separate channel, with no Oracle/B0 or fabricated-zero fallback.
The source calendar can jump; market eligibility and price windows use continuous
synthetic seconds. The assumed exogenous calendar is declared, not retrospectively
claimed to have been announced on the synthetic January clock.

## Exact finite-horizon product schedule

Horizon [0,604800), control interval 180 s. A product is newly offered only if
its complete [t+lead,t+lead+duration) fits. Ending exactly 604800 is supported for
physical/accepted-trade energy; the separate final balancing-money limitation
below prevents an unqualified fully settled financial-benchmark claim.

| Duration / lead [s] | Issue grid | Last eligible issue [s; h] | Delivery of last eligible | First ineligible scheduled issue |
| --- | --- | --- | --- | --- |
| 900 / 0 | every 900 s | 603900; 167.75 h | [603900,604800) | 604800, not executed |
| 3600 / 0 | every 3600 s | 601200; 167 h | [601200,604800) | 604800, not executed |
| 3600 / 3600 | every 3600 s | 597600; 166 h | [601200,604800) | 601200 |
| 3600 / 7200 | every 3600 s | 594000; 165 h | [601200,604800) | 597600 |

Thus 1176 normally scheduled product identities become 1173 eligible offers and
three rejected NEW offers: (597600,3600,7200), (601200,3600,7200),
(601200,3600,3600). Each rejection applies before bids for both thermal markets,
not as cancellation of an existing order/trade. T=604620 is a control tick but not
a product issue tick. T=604800 admits neither a new action nor a bid.

### Original hour-166 failure

At 597600, ConverterAgent.trade first requests the 3600/7200 electricity price
window [604800,608400). This would require synthetic minute indices 10080..10139;
the actual file has only 0..10079 (last minute 604740). There is no corresponding
eighth source day in the frozen mapping. DynamicObject returns empty and
ConverterAgent._electricity_price raises, even if an eventual bid quantity is 0.
Fuel/feed-in would have the same coverage problem; HP ordinarily falls back to a
current price, which is not a justified replacement for a missing forward window.

Removing only ineligible offers avoids that call. Every eligible lookup has a
full real archived minute window, including products ending exactly 604800.
No current-price substitution, padding, extra historical neighbor, zero tariff,
post-week row, shortened product or extended simulation is needed.

## Accepted commitments and terminal settlement

Accepted allocations are never deleted, shortened or rewritten by this policy.
Their original 900-s ledger slots continue unchanged. At 604800, slot 0 represents
the completed [603900,604800) interval; any nonzero allocation in slots 1 onward
is an outstanding post-horizon commitment and produces a **BLOCKER**, with the
original ledger preserved. Nonfinite pending quantities also fail closed.

`finalize_replay_market` checks a complete 3361-state log, 3360 exact decision
timestamps, the final nonterminated observation and the last accounting observation
at 604620. It reuses coupled `log_terminal_interval` on copies, never calls control
again and does not reset, trade or settle the live controller. Existing terminal
rows are reused rather than duplicated. Its energy records are explicitly
`terminal_reconstruction` / `reconstructed_no_price` for HNHT and HNLT.

**Energy complete does not mean all money is priced.** Accepted trade prices are
retained. The ordinary SO balancing rate is generated using the newly cleared book
after the ending interval has been archived. No such next auction occurs at 168 h.
The existing copy logger therefore reconstructs final balancing energy but leaves
its price blank; its internal energy-only billing placeholder is not reported as
a zero financial rate. This task does not silently manufacture that missing price.

Implemented status: `ENERGY_COMPLETE_FINANCIAL_PARTIAL`, final 900-s balancing money
explicitly censored/null. Earlier completed/priced intervals remain distinct from
that last interval. Full energy-balancing comparisons may include final quantities;
financial comparisons must disclose the missing last balancing charge. No result
in this task is labeled an approved complete financial benchmark.

Possible further decision: copy/roll the SO book at the endpoint without new bids
and evaluate its existing empty-book rate formula (0.3 EUR/kWh for both directions
under current limits). That is technically possible but defines a **new terminal
closing convention**, rather than recovering an observed missing price. Carrying
the last rate or valuing residual positions is likewise a separate convention.
None is adopted without approval; ordinary accounting and historical results remain.

## Implementation and reproduction

New files in `experiments/mbc/`: `replay_market_contract.py/.json`,
`replay_terminal.py`, `replay_metric_inventory.json`. One optional five-line hook
is added to `eta_hnht_only/controller/mbc_controller.py`, which the coupled controller
inherits. No shared component, clearing model or live configuration changes.

Future authorized replay preparation must explicitly call `bind_startup_history`,
then `bind_market_contract(...,acknowledge_assumed_schedule=True)` before decision 0.
At completion it must call the terminal auditor and save the contract traces into
a fresh output directory. This task does **not** extend the smoke budget, change
the preparation-only B0 contract or create a new physical integration path.
In particular, a future full-week runner must not blindly retain smoke-only
900-s forecast probes on every non-market tick that would target beyond the endpoint.
Only admitted products get market forecasts; the Persistence function itself is unchanged.

Pure offline audit, no model/controller/FMU construction:

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract --scenario S1 --acknowledge-assumed-price-schedule --save-report
```

Omitting acknowledgement returns BLOCKED. The audit flag acknowledges a hypothetical
information model for testing, **not** scientific or physical-run approval.
Saved, git-ignored offline checks under `eta_heating_networks/results/replay_contract_checks/`:

- `S1_20261020T195248_492905Z_22ee192e/` (final metadata explicitly requires independent demand validation)
- `S2_20261020T193922_915506Z_685c1a81/`
- `S3_20261020T193936_897407Z_73e136cd/`

Each contains `offline_audit.json`, `market_terminal_contract.json`,
`product_eligibility.csv`, `price_access.csv`. Metadata preserves policy/version
and metric-inventory hashes, source/data hashes, source-day order, assumption and
publication status. Eligibility logs distinguish new-offer rejection from existing
commitments; price-access logs identify reader, signal, issue/start/end and units.
The earlier S1 audit is retained. No saved physical result is overwritten.

## Evaluation inventory and limits

`replay_metric_inventory.json` records existing sources/definitions, not new KPI
formulas. Classifications are `VERIFIED HARD BOUND`, `CONTROLLER SETPOINT`,
`PREFERRED OPERATING RANGE`, `UNDEFINED EVALUATION THRESHOLD`.

Network trajectories are Celsius; no approved HNLT maximum/violation-duration
criterion is invented. SOC bands 25..55 HNLT, 60..70 HNHT/VSI and 25..40 HVFA act on
the mean upper/lower temperature, not as certified nodal safety limits. Operator
targets and HNHT-only undersupply error targets remain separate. HP T1/T2 model
interlocks are recorded in Kelvin and distinct from manufacturer certification.
Switch counts use actual binary command transitions; sampled interlock flags
cannot establish continuous violation duration without a sample-hold rule.
Existing network-specific kWh balancing is not automatically unmet demand.
Energy/financial settlement completeness remains separately classified.

The prior HNLT over-target behavior, small HP interlock excursions and HNHT
target/SOC tension remain operating-quality concerns. No tuning or FMU change.

## Offline validation and readiness

The full integration test advances the **actual coupled controller, agents,
markets, price readers, Persistence history and energy accounting** for 3360 ticks,
using fixed **nonphysical observations**, not an FMU. It verifies all six day
boundaries without resetting the market clock, 1173 admitted products, three
rejections, no price request after 604800, and 672 unique completed energy intervals
per network including the explicitly unpriced terminal reconstruction. There are
no remaining accepted post-horizon allocations and no extra terminal action.
This demonstrates software-contract behavior, not actual seven-day delivery.

Targeted tests cover all four product identities, before/exactly/1 s/180 s after
the delivery endpoint, actual last/first scheduled issues, the original failing
price getter, negative tariff values, missing-price failure, metadata, immutable
accepted ledgers, future-load mutation, identical six scenario/ambient combinations,
unchanged ordinary controller actions and separate causal-demand classification.
Final regression: **534 passed, 0 failed, 0 skipped** across 33 selected offline
test modules/node selections. The final new-contract module separately passed
**39 tests**, including the genuine nonphysical full-week controller loop.
The full repository suite was not run because it includes physical/training work
outside scope. Ruff, formatter and Git whitespace checks cover all new/changed
Python files; JSON policy/inventory files are parsed during tests/audits.

Only the five-line optional controller hook and the six new contract/test/report
files belong to this phase. Earlier uncommitted replay, smoke, boundary and
analysis work remains intact. Parent files/pin, frozen selection, original source,
generated bundles, ambient policy, FMUs/Modelica, physical initialization, boiler
dispatch, consumer forecasting, price economics and clearing/accounting formulas
are unchanged. No files are staged or committed; branch/HEAD are unchanged.
The final before/after hash comparison matches **230 of 230 protected files**,
including all 102 pre-existing physical/analysis result files. Parent gitlink
remains `6ffe5f3`; EFTSO HEAD remains `daf2a55`. A final two-case terminal rerun
also confirms that a missing state-log row cannot produce a settlement artifact.

Recommended paper policy: approve a **declared common exogenous tariff schedule**
for a controlled demand-information comparison, clearly not a historically causal
market backtest. Separately approve whether final balancing money is censored or
whether the existing SO formula is evaluated under an explicitly defined closed-
book endpoint rule. Do not silently mix these alternatives or claim fully settled
financial results before that decision.

**168-hour benchmark: BLOCKED.** Price-window and product eligibility software
checks pass; assumption acceptance, terminal financial convention, full-week
physical-run integration/approval and operating-quality criteria are still required.
