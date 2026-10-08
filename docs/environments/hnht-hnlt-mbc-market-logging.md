# Coupled MBC market logging

The normal `eta_heating_networks.experiments.mbc.evaluate` entry point enables the
existing MBC CSV writer at `results/<series>/<run>_bidding_log.csv` before the
controller is constructed. An explicitly supplied `MBC_BIDDING_LOG_PATH` remains
supported. Previously only the HEX diagnostic runner supplied this variable;
the plotting callback locates logs but does not generate them.

The existing bid, cleared-agent and forecast columns are retained. Added fields:

- `market_id`: HNHT or HNLT, including for zero-trade rows.
- `total_cleared_buy_qty`, `total_cleared_sell_qty`: matched energy in kWh for
  this clearing event. Existing `total_buy_qty`/`total_sell_qty` are submitted
  order quantities, not matched energy.
- `settlement_start_s`/`settlement_end_s`: elapsed episode seconds delimiting the
  completed minimum-product interval. Settlement fields occur only on the
  minimum-product, zero-lead row, not again on each forward-product row.
- `settled_buy_<agent>`/`settled_sell_<agent>`: allocated kWh for that interval
  across all active products, distinguished by market. BUY/SELL are nonnegative;
  BUY is stored in `cleared_energy_neg`, SELL in `cleared_energy_pos`.
- `settled_real_energy_pos_<agent>`/`settled_real_energy_neg_<agent>`: original
  agent accounting buckets in kWh, not a new physical-energy KPI.
- `settled_balancing_energy_<agent>`: signed kWh copied from the existing
  network-specific bill. `settled_balancing_price_<agent>` is EUR/kWh, despite
  the internal `cost_balancing_energy` name.
- `settled_balancing_positive` and `settled_balancing_negative`: respectively
  sum(max(error, 0)) and sum(min(error, 0)) across billed participants of this
  market. The negative total retains its negative sign. The passive system
  operator is not a billed participant. Missing bills stay blank, not zero.

The generic billing error is cleared signed SELL-minus-BUY energy minus measured
signed supply-minus-consumption energy. HEX: HNHT error = actual transfer minus
HNHT BUY allocation; HNLT error = HNLT SELL allocation minus actual transfer.
HP: HNHT error = SELL allocation minus delivered heat; HNLT error = extracted
source heat minus BUY allocation. Positive/negative therefore denote the
existing settlement error, not the FMU heat-flow direction.

Normal `record_type=clearing` rows retain the original clearing and forecast
information. Startup and forward-product rows have no settlement interval.
Do not sum settlement fields over all products or count both sides of a matched
trade as two physical transfers.

At a successful, aligned episode end, `record_type=terminal_reconstruction`
adds one row per market for the last interval, which otherwise has no subsequent
controller call. Isolated copies of the agents consume the last episode state
and apply their existing billing functions; the controller and physical outputs
are untouched. These rows contain no new clearing trades. Their status is
`reconstructed_no_price`: energy is reconstructed but the as-yet-unset settlement
price stays blank. Partial or terminated intervals are not fabricated.

No controller settings, bids, clearing, FMU signals, settlement functions or
evaluation KPI definitions are changed. Use a fresh series/run name for a new
24-hour reference; retain the previous episode and evaluation artifacts.
