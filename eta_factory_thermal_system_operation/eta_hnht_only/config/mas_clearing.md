# MAS double-auction clearing: no-clearing fix

## Symptom

Bidding log showed non-zero `total_buy_qty` and `total_sell_qty` but `clearing_price` and `total_cleared_qty` empty/zero (e.g. product 900: one consumer buy ~316, 20 sell orders ~79.3, zero cleared).

## Root cause

In `double_auction()` ([market_models.py](../multi_agent_system/models/market_models.py)), after each clearing run the code checks whether the **marginal** order (the one that was partially filled or unfilled) meets its `min_acceptance_ratio`. If not, that order is removed and clearing is re-run.

With **one large buy** (consumer) and **many small sells** (converters with `min_acceptance_ratio` 1 or 0.9), the last sell that gets hit is only partially filled. The loop then removes that sell and re-runs. Each re-run again leaves one marginal sell partially filled, so that sell is removed. After enough iterations **all** sells are removed; the next run has no sells and returns no trades.

## Fix (code)

In `double_auction()`: when we remove the marginal sell or buy because it did not meet `min_acceptance_ratio`, **if that removal would leave that side of the book empty and we already have trades**, return those trades instead of continuing. So we never discard a valid set of trades solely because the marginal order was partially filled.

- After `del sells_stored[last_sell["id"]]`: if `len(trades) > 0` and `len(sells_stored) == 0`, return `trades`.
- After `del buys_stored[last_buy["id"]]`: if `len(trades) > 0` and `len(buys_stored) == 0`, return `trades`.

## Optional: config lever

Lowering `min_acceptance_ratio` for CHP/condensing boiler (e.g. from 1 or 0.9 to 0.5) in [eta_hnht_only_mas_agents.json](eta_hnht_only_mas_agents.json) would allow partial fills and can avoid the loop removing all sells. **Prefer the code fix** so that strict `min_acceptance_ratio` (e.g. 1 for CHPs) still works; use config only if you explicitly want more partial acceptance.

## Diagnostics

The bidding log CSV now includes `max_buy_price` and `min_sell_price`. If `total_cleared_qty` is zero, check: if `max_buy_price < min_sell_price`, no clearing is expected (price gap). If prices overlap, the cause was the min_acceptance_ratio loop (addressed by the fix above).
