# Phase 2D.1: approved replay tariffs and terminal settlement

Starting HEAD `6135bbd`, branch `feat/paper-scenario-replay-builder`.
Scope: replay-specific information contract, completed-interval accounting,
offline regression and the next execution gate. No physical execution, training,
network request, commit, staging or push. The parent gitlink remains `6ffe5f3`.
The earlier [Phase 2D checkpoint](coupled-replay-market-terminal-contract.md) and
all saved physical and offline results are retained, not rewritten.

## Owner-approved information model

`replay_market_contract.json` versions `REVISION-A-MARKET-TERMINAL-v2`, tariff
policy `assumed_exogenous_known_ahead_tariff_v1`. Explicit per-run acknowledgement
is still required; neither ordinary MBC nor existing smokes enable it automatically.
Source/payload/contract hashes, frozen UTC source-day order, synthetic timestamp
mapping, units and consumers are captured by the existing contract metadata/logs.

| Class | Input and access | Meaning |
| --- | --- | --- |
| A | Electricity, gas and feed-in tariff projections; EUR/kWh; converter/HP product-window readers | Owner-approved known-ahead **experimental assumption**, not publication evidence |
| B | Current admitted thermal auction bids/clearing prices; EUR/kWh | Endogenous, not an archived known-ahead tariff |
| C | System Operator balancing messages; EUR/kWh | Existing endogenous book/limit formula, not publication evidence |
| D | CO2 intensity and CHP self-consumption remuneration in evaluation | Existing evaluation inputs, not additional future bid features |
| E | Fixed limits, operating/ramp coefficients and storage acquisition costs | Declared model parameters or endogenous accounting state |

Only the three Class-A columns pass through the tariff adapter. Signed historical
values, ordinary numeric parsing, arithmetic minute-window means and EUR/kWh units
are preserved. No clipping, interpolation, price padding, current-price fallback,
post-terminal row, future thermal observation or future market outcome is added.
Each lookup needs an admitted product and complete archived coverage. This same
policy applies to S1/S2/S3, ORIGINAL/CORRECTED_AMBIENT, and Persistence or later
Ridge/nonlinear providers. Binding never selects/replaces a consumer provider.

Separate scientific claims:

- **DEMAND FORECAST CAUSALITY: VERIFIED BY OFFLINE TEST** for the actual Persistence
  path. Approved Jan7-Jan14 context supplies synthetic [-604800,-60]; later source
  minutes are revealed only after completed replay steps. Original UTC dates are
  provenance, not permission to read unrevealed synthetic demand.
- **TARIFF AVAILABILITY: ASSUMED EXOGENOUS.**
- **HISTORICAL TARIFF PUBLICATION: NOT VERIFIED.**

This is a controlled replay under a declared common information model, **not a
fully historically causal online backtest**. Future ML causality remains to be
validated independently; the provider-identity test does not train/validate ML.

## Actual execution and accounting order

The coupled controller inherits `eta_hnht_only/controller/mbc_controller.py`.
Each decision first calls every trader's `get_state`, then scheduled trade/clear,
then System Operator messages for the just-archived interval, then actions.
`TraderAgent.get_state` updates measured energy **before** archiving when
control_step=0. BUY is negative net market injection, SELL positive; ledger BUY
and SELL magnitudes are nonnegative. Subclass HP/HEX billing remains network-specific.

| Time | Actual lifecycle |
| --- | --- |
| 603900 | Observe the previous integration, finish/archive [603000,603900), roll the accepted book, admit final 900/0 bids, clear them, then bill the preceding interval |
| 603900..604620 | Existing allocations execute; observations at 604080,604260,604440,604620 update the final delivery ledger. No source-day resets |
| 604620 | Last controller action; subsequent FMU integration ends at 604800 |
| 604800 | BaseEnv logs the last physical observation and truncates; ordinary action-driven control loop has no next decision, so its usual accounting callback would be skipped |
| Replay terminal hook | Feed that saved observation to existing get_state(...,0), completing the last 180-s contribution and archiving [603900,604800); invoke existing SO function and trader process_msg once; write records and receipt; no new action/integration |

Power accounting uses the existing right-end samples and seconds/3600 conversion;
cumulative meters use the existing differences; storage/operator energy uses the
existing buffer-temperature difference. HP heat/electric integration and HEX
directional billing are unchanged. The held scenario row at the endpoint is not
an invented eighth day or an extra physical observation. Ledger completion
depends on the actual recorded final state, not the mere existence of 672 slots.

## Existing price calculation, not a replacement price

`SystemOperatorAgent.return_balancing_energy_price()` directly implements:

```text
price_pos = max(0, current_accepted_book.price_neg) + positive_market_limit
price_neg = max(0, current_accepted_book.price_pos) + positive_market_limit
```

It does not read an auction callback, external price series or publication time.
At 604800 the completed book is archived and the next accepted book is empty:
complete-delivery filtering has prohibited every post-horizon obligation.
The ordinary rollover initializes the next book's prices to zero. Calling the
**unchanged existing function** therefore gives 0.3 EUR/kWh in each direction
under the frozen limit. The implementation does **not** assign that numeric rate,
reuse the final delivery's earlier tariff, perform a new auction, create a new
clearing price, or add a separate endpoint penalty formula.

This completes the approved finite episode's existing accounting lifecycle,
which has no new terminal market event. It corrects the earlier Phase 2D inference
that an auction is a prerequisite of the SO function. A regression deliberately
sets the outgoing book to rates 0.47/0.54 and verifies that those rates are **not**
carried into the final billing. Invalid/missing incoming rule inputs or messages
block finalization; there is no fallback to zero, 0.3, or the previous rate.

Accepted trade unit prices are retained independently in the archived ledgers.
`cost_balancing_energy_<network>` is **EUR/kWh**, despite its name; signed kWh
times that rate yields EUR. For an independent nonphysical fixture, consumer
withdrawal is 12 kW x 900/3600 = 3 kWh; accepted BUY is 2.5 kWh at 0.2 EUR/kWh;
the existing equation gives +0.5 kWh balancing and +0.15 EUR, alongside 0.50 EUR
accepted trade expense. It includes the last 180 s; neither energy nor money is
silently replaced by zero. HNHT accepted BUY=SELL=2.5 kWh in this matched fixture.

## Exactly-once behavior and failure modes

`replay_terminal.finalize_replay_market` is opt-in and simulation-replay-specific.
It requires 3361 ordered finite states, nonterminated endpoint 604800, exactly
3360 decisions 0..604620, completed accounting observations and no accepted future
position. It neither deletes nor truncates accepted product allocations.

The final ledger/observation lists are copied first. Existing get_state and
process_msg are called on those copies and validated before publishing them to
the actual controller. No forecasting, bid creation, clearing, action selection
or FMU entrypoint is called. Storage acquisition-cost updates occur once through
the original process_msg path. The last prior interval is not rebilled.

The receipt identity is `REVISION-A:603900:604800:HNHT+HNLT`, with contract hash.
Successful repeated calls return the same receipt without touching ledgers,
storage costs, CSV or receipt bytes. If real final ledgers are already archived
and correctly billed, they are verified using the existing billing calculation
on copies; no process_msg is repeated. Existing matching completed terminal CSV
rows are retained. An unpriced earlier reconstruction is **not** relabeled as a
financial settlement and conflicts fail rather than appending a duplicate.
The numeric state-log digest prevents a repeated call from substituting different
physical evidence. Returned receipts are copies, not mutable live-ledger aliases.

Missing final observations, interruption/early termination, missing decisions,
nonfinite inputs, inconsistent prior accounting, unmatched trades, unavailable
rates/messages and outstanding post-horizon obligations cannot become COMPLETE.
Failures with an accounting blocker save a BLOCKED receipt and leave live ledgers
unchanged; incomplete-run preconditions raise before publishing any receipt.
Ordinary evaluator, copy-only diagnostic log_terminal_interval and smoke behavior
remain unchanged. A future executor must call this hook **instead of** the
unpriced copy logger, never both.

The receipt and existing bidding CSV retain HNHT/HNLT, agent-level accepted
quantities, physical energy, balancing, unit prices and final timestamps. Every
connected trader must have all 672 priced 900-s periods, checked individually
for finite billing fields and ordered endpoints. Both markets require equal
accepted BUY/SELL totals at the final endpoint. Product/network allocations and
weighted prices remain in the receipt, including products ending exactly 604800.

Limits of the original ledger: lead-specific transactions are distributed into
900-s periods; unsigned per-product allocations do not fully reconstruct a
two-direction product/lead transaction history. Aggregate directional quantities
and per-network HP/HEX billing are supported. SO has no self-billing/cash-transfer
counterpart in the original design; COMPLETE_EXISTING_ACCOUNTING does not claim
bank-style cash conservation or a new zero-sum balancing mechanism. No unsupported
financial invariant or physical unmet-demand KPI is invented.

The in-process guard is not a transactional database. Forced termination during
multi-file output can leave a partial log; conflicting files fail closed and
require inspection, never automatic resettlement/overwrite. Graceful interruption
before the endpoint cannot settle an unfinished delivery interval.

## Product endpoints and evidence

Unchanged [0,604800) episode; 180-s control; 3360 transitions; last action 604620.
Last admitted issue per (duration,lead): (900,0)=603900, (3600,0)=601200,
(3600,3600)=597600, (3600,7200)=594000. Issue grids are actual product-duration
grids. Exactly 1173 of 1176 scheduled products are admitted before bid creation;
the same three post-horizon offers are rejected. No accepted commitment is removed.
All admitted tariff windows end at/before 604800; no post-week price is queried.

- **VERIFIED IN CODE:** unchanged price/billing functions and physical step
  ordering; isolated replay binding; normal-controller defaults untouched;
  finite episode manager; versioned owner-approved information model.
- **VERIFIED BY OFFLINE TEST:** actual controller/agents/markets/Persistence
  advance all 3360 ticks with fixed NONPHYSICAL observations; all six joins share
  one clock; 672 completed priced periods per network; exactly-once closure,
  no future price read, no B0/Oracle fallback, matched BUY/SELL, independent
  energy/financial fixture, missing-price and incomplete-run failures.
- **VERIFIED BY REAL PHYSICAL FMU RUN (prior evidence only):** saved S1 24.5-h
  boundary run and prior short smokes; see [boundary analysis](coupled-replay-boundary-analysis.md).
  They used the prior unpriced diagnostic endpoint, not this new closure hook.
- **NOT YET VERIFIED:** seven-day physical solver/deliveries, the new terminal
  closure on an actual weekly physical episode, five later physical day joins,
  thermal operating-quality acceptance and later ML providers.

## Next 168-hour execution gate

**Physical benchmark: BLOCKED pending a dedicated executor, operating-quality
review and separate physical-execution approval.** The tariff and software
settlement gates are resolved by this phase; physical performance is not certified.

The FMU XML declares DefaultExperiment stopTime=86400, but ETA-Ctrl SimEnv supplies
stop_time=self.episode_duration on initialization. The existing user-run 88200-s
episode already exceeds that XML default. A bounded 604800-s setup is supported
by the code and ScenarioManager, not yet demonstrated by a physical week.

Prefer a **small separate weekly executor**, reusing the existing environment,
configuration context, raw BaseEnv stepping, lifecycle tracing and cleanup.
Do not broaden smoke's intentionally fixed 1800/88200-s guards or repurpose the
preparation-only B0 contract as causal.

Minimal next-phase design:

1. Default dry preflight, fixed S1 ORIGINAL/Persistence, explicit owner-approved
   local-week execution flag; no generic duration/live entrypoint. Validate all
   frozen inputs/config/FMU hashes and a fresh UTC/UUID output directory.
2. Prepare one real HeatingNetworks environment, reset/init once, bind approved
   startup history then the opt-in v2 market contract. Preserve cold state,
   quantity_temperature, limits, seed and 180-s sampling.
3. Exactly 3360 raw steps, continuous history/FMU/controller clock and identity
   across six joins. Forecast only actual admitted products; do not copy smoke's
   unconditional 900-s forecast probes near the endpoint. Reject any non-ok or
   non-Persistence consumer fallback before proceeding with a physical action.
4. Save all 3361 states; call finalize_replay_market once, save contract/price/
   eligibility logs, receipt, effective configs, lifecycle, inputs, forecast,
   boiler and financial records. End without a decision at 604800, extra step,
   auto-reset or new auction. Validate each market's financial completeness.
5. Preserve partial artifacts on exceptions/KeyboardInterrupt, close logs and
   FMU, no retries/live/network. Native doStep cannot guarantee instant interrupt;
   forced process termination cannot guarantee cleanup/complete output.
6. Establish operating-quality interpretation before an approved run: existing
   HNLT over-target behavior, HP interlock transients and HNHT SOC/target tension
   remain documented uncertainties, not tuning authority. Record resource usage.

Past 24.5-h original artifacts total 5.722 MB; linear 168/24.5 scaling suggests
about 39 MB trace output **only as a planning estimate**. The prior analysis's
3.086 MB frame allocation is not process RSS. Full-week wall time, peak RAM,
JSON/ledger expansion and native solver behavior remain unmeasured; do not promise
laptop resource bounds from this estimate.

## Validation and integrity

Reproduce without physical execution or training:

```powershell
.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider eta_factory_thermal_system_operation/tests/test_replay_terminal_settlement.py eta_factory_thermal_system_operation/tests/test_replay_market_contract.py
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_market_contract --scenario S1 --acknowledge-assumed-price-schedule
```

The latter remains a price-window audit, not controller settlement validation or
physical execution approval. Final relevant regression: **553 passed, 0 failed,
0 skipped** across 34 selected modules/node selections (189.41 s). Final focused
contract/settlement rerun: **58 passed** (42.06 s), including the defensive receipt
copy and evidence digest. Ruff, four-file formatter check and tracked/untracked
whitespace checks pass. The full suite's physical/training tests were intentionally
not selected. An earlier new-test comparison incorrectly included the old reader's
extra timestamp column; it was corrected to compare the intended tariff-value
projection, with no production change to accommodate that test.

Protected-file verification: of 676 existing tracked/input/result files hashed
before this phase, **671 remain byte-identical**; the only five differences are
the explicitly edited tracked files below. All 102 prior physical/analysis result
files, 16 prior offline contract artifacts, 50 heating-network data files and all
other tracked code/models are unchanged. The new ignored S1 tariff-only audit is
`results/replay_contract_checks/S1_20261020T204644_498900Z_e8eb96e4/` (four artifacts,
no FMU). Both old and new contracts remain distinguishable by their saved hashes.
HEAD remains `6135bbdc2b0b5cbdb7253858efb5627b95f52101`, index empty, parent gitlink
`6ffe5f377b025471469384d4d285ce62e69ba601` unchanged. No new physical artifacts.

Changed scope: v2 contract JSON and reader validation/metadata,
replay_terminal.py, updated contract tests, new terminal settlement tests,
this report and a dated follow-up in the historical contract note. No shared
quantity/pricing/clearing/accounting formula, controller, scenario bundle, frozen
selection, FMU/Modelica, boiler settings, live configuration or parent file changes.
