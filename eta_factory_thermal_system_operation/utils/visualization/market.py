"""Settlement figures; net cancellation is not balancing effort."""

import numpy as np
import pandas as pd

from .style import (
    DEFAULT_STYLE,
    display_label,
    finish_axis,
    finish_figure,
    make_figure,
    provider_label,
    publication_style,
    variant_identity,
    window_series,
)
from .validation import require_columns, require_spec, select


def balancing_summary(view):
    require_spec(view, "balance_kwh", "kWh", kind="interval_energy")
    if view.frame.balance_kwh.isna().any():
        raise ValueError("Missing balancing energy cannot be treated as zero")
    data = view.frame.copy()
    data["gross_kwh"] = data.balance_kwh.abs()
    return (
        data.groupby(["variant", "network", "cohort"], sort=True)
        .agg(signed_kwh=("balance_kwh", "sum"), gross_kwh=("gross_kwh", "sum"))
        .reset_index()
    )


def plot_market_balance(view, *, style=DEFAULT_STYLE):
    totals = balancing_summary(view)
    networks = sorted(totals.network.unique())
    cohorts = ["selected_consumer", "unchanged_consumer", "structural"]
    with publication_style():
        figure, axes = make_figure(max(1, len(networks) * len(cohorts)), sharex=False)
        for i, network in enumerate(networks):
            for index, cohort in enumerate(cohorts):
                axis = axes[i * len(cohorts) + index]
                data = totals[(totals.network == network) & (totals.cohort == cohort)]
                identities = variant_identity(data, style)
                for position, (name, label, color) in enumerate(identities):
                    row = data[data.variant == name].iloc[0]
                    axis.bar(position, row.gross_kwh, color=color, label=label, alpha=0.8)
                    axis.plot(position, row.signed_kwh, marker="D", color="black", markersize=4)
                axis.set_xticks(range(len(identities)), [label for _, label, _ in identities])
                axis.axhline(0, color="black", linewidth=0.6)
                axis.set_title(f"{network}: {display_label(cohort)}; gross = bars, signed = black diamonds")
                finish_axis(axis, "Balancing [kWh]")
        if not networks:
            axes[0].text(0.5, 0.5, "No settlement evidence", transform=axes[0].transAxes, ha="center")
        finish_figure(figure)
        return figure


def plot_balancing_magnitude(view, *, style=DEFAULT_STYLE):
    """Gross component-period magnitudes on one log scale; never logarithmize signed balance."""
    totals = balancing_summary(view)
    groups = list(totals.groupby(["network", "cohort"], sort=True))
    with publication_style():
        figure, axes = make_figure(1, sharex=False)
        axis = axes[0]
        for i, (_, group) in enumerate(groups):
            identities = variant_identity(group, style)
            width = 0.8 / max(1, len(identities))
            for j, (variant, label, color) in enumerate(identities):
                value = float(group[group.variant == variant].gross_kwh.iloc[0])
                x = i - 0.4 + width * (j + 0.5)
                if value > 0:
                    axis.plot(x, value, marker="o", color=color, label=label)
                else:
                    axis.text(x, 0.02, "0", transform=axis.get_xaxis_transform(), ha="center", fontsize=6)
        axis.set_yscale("log")
        axis.set_xticks(range(len(groups)), [f"{n}\n{display_label(c)}" for (n, c), _ in groups], fontsize=7)
        axis.set_title("Gross balancing magnitude: consumer and structural cohorts")
        finish_axis(axis, "Gross balancing\n[kWh], log scale")
        axis.set_xlabel("Component absolute values summed before aggregation; zero is annotated, not logged")
        finish_figure(figure)
        return figure


def _product_data(view, *, network, variant, duration_s, lead_s):
    if not network or variant is None:
        raise ValueError("Market network and variant must be explicit")
    require_columns(view.frame, ("record_type",))
    for column in ("bid_buy_kwh", "bid_sell_kwh", "cleared_buy_kwh", "cleared_sell_kwh"):
        require_spec(view, column, "kWh", kind="interval_energy")
    data = select(
        view.frame,
        network=network,
        variant=variant,
        duration_s=duration_s,
        lead_s=lead_s,
        record_type="clearing",
    )
    columns = ["bid_buy_kwh", "bid_sell_kwh", "cleared_buy_kwh", "cleared_sell_kwh"]
    if data[columns].isna().any().any() or (data[columns] < 0).any().any():
        raise ValueError("BUY/SELL energy requires finite positive magnitudes (or zero)")
    for side in ("buy", "sell"):
        if (data[f"cleared_{side}_kwh"] - data[f"bid_{side}_kwh"] > 1e-9).any():
            raise ValueError("Cleared energy exceeds submitted quantity")
    return data


def _market_totals(data):
    rows = []
    for identity, group in data.groupby(["variant", "issue_s", "duration_s", "lead_s"], sort=True):
        prices = group.clearing_price.dropna().unique()
        if len(prices) > 1 or (len(prices) and group.clearing_price.isna().any()):
            raise ValueError("Inconsistent prices within one market clearing")
        row = dict(zip(["variant", "issue_s", "duration_s", "lead_s"], identity, strict=True))
        for side in ("buy", "sell"):
            row[f"bid_{side}_kwh"] = group[f"bid_{side}_kwh"].sum()
            row[f"cleared_{side}_kwh"] = group[f"cleared_{side}_kwh"].sum()
            row[f"unmatched_{side}_kwh"] = max(0, row[f"bid_{side}_kwh"] - row[f"cleared_{side}_kwh"])
        row["clearing_price"] = prices[0] if len(prices) else np.nan
        rows.append(row)
    return pd.DataFrame(
        rows,
        columns=[
            "variant",
            "issue_s",
            "duration_s",
            "lead_s",
            "bid_buy_kwh",
            "bid_sell_kwh",
            "cleared_buy_kwh",
            "cleared_sell_kwh",
            "unmatched_buy_kwh",
            "unmatched_sell_kwh",
            "clearing_price",
        ],
    )


def plot_market_timeline(view, *, network, variant, duration_s, lead_s, time_view="issue", style=DEFAULT_STYLE):
    if time_view not in {"issue", "delivery"}:
        raise ValueError("Market time view must be issue or delivery")
    require_spec(view, "clearing_price", "EUR/kWh")
    data = _market_totals(
        _product_data(
            view,
            network=network,
            variant=variant,
            duration_s=duration_s,
            lead_s=lead_s,
        )
    )
    with publication_style():
        figure, axes = make_figure(4)
        x = (data.issue_s + (data.lead_s if time_view == "delivery" else 0)) / 3600
        for index, prefix in ((0, "bid"), (2, "unmatched")):
            for side, color in (("buy", "#0072B2"), ("sell", "#D55E00")):
                axes[index].step(x, data[f"{prefix}_{side}_kwh"], where="post", label=side.upper(), color=color)
            finish_axis(axes[index], f"{prefix.title()}\nproduct [kWh]")
        matched = data.empty or np.allclose(data.cleared_buy_kwh, data.cleared_sell_kwh, atol=1e-9, rtol=1e-12)
        if matched:
            axes[1].step(x, data.cleared_buy_kwh, where="post", label="Matched quantity", color="#009E73")
            finish_axis(axes[1], "Matched quantity [kWh]")
        else:
            for side, color in (("buy", "#0072B2"), ("sell", "#D55E00")):
                axes[1].step(x, data[f"cleared_{side}_kwh"], where="post", label=f"Cleared {side.upper()}", color=color)
            axes[1].text(
                0.99,
                0.9,
                "BUY/SELL totals differ: no single matched quantity",
                transform=axes[1].transAxes,
                ha="right",
                fontsize=7,
            )
            finish_axis(axes[1], "Cleared product [kWh]")
        axes[3].plot(x, data.clearing_price, color="#009E73", marker=".", markersize=2)
        zero = data.clearing_price.eq(0)
        if zero.any():
            axes[3].scatter(x[zero], data.loc[zero, "clearing_price"], facecolors="none", edgecolors="#009E73", s=12)
            axes[3].text(
                0.99,
                0.9,
                "Open circles: valid zero price; gaps: missing",
                transform=axes[3].transAxes,
                ha="right",
                fontsize=7,
            )
        finish_axis(axes[3], "Clearing price [EUR/kWh]")
        if data.empty:
            axes[0].text(0.5, 0.5, "No matching product evidence", transform=axes[0].transAxes, ha="center")
        if data.clearing_price.isna().all():
            axes[3].text(0.5, 0.5, "No matched-trade price evidence", transform=axes[3].transAxes, ha="center")
        axes[0].set_title(
            f"{network} - {provider_label(variant, style)} - {duration_s / 60:g} min, lead {lead_s / 60:g} min"
        )
        axes[-1].set_xlabel(f"Product {time_view} time [h]; full-product energy, not physical consumption")
        finish_figure(figure)
        return figure


def plot_agent_bids(view, *, network, variant, agents, duration_s, lead_s, style=DEFAULT_STYLE):
    data = _product_data(view, network=network, variant=variant, duration_s=duration_s, lead_s=lead_s)
    with publication_style():
        figure, axes = make_figure(max(1, len(agents)), sharex=True)
        for agent, axis in zip(agents, axes, strict=False):
            group = select(data, agent=agent)
            for side, color in (("buy", "#0072B2"), ("sell", "#D55E00")):
                for prefix, line in (("bid", "--"), ("cleared", "-")):
                    axis.step(
                        group.issue_s / 3600,
                        group[f"{prefix}_{side}_kwh"],
                        where="post",
                        label=f"{'submitted' if prefix == 'bid' else 'cleared'} {side.upper()}",
                        linestyle=line,
                        color=color,
                    )
            axis.set_title(f"{network}: {display_label(agent)} - {provider_label(variant, style)}")
            finish_axis(axis, "Issue-time\nproduct [kWh]")
            if group.empty:
                axis.text(0.5, 0.5, "No connected-agent evidence", transform=axis.transAxes, ha="center")
        axes[-1].set_xlabel(f"Issue time [h]; product {duration_s / 60:g} min, lead {lead_s / 60:g} min")
        finish_figure(figure)
        return figure


def _settlement_data(view, *, network, variants=None, agents=None, cohorts=None):
    if not network:
        raise ValueError("Settlement network must be explicit")
    for column in ("buy_kwh", "sell_kwh", "balance_kwh"):
        require_spec(view, column, "kWh", kind="interval_energy")
    data = select(view.frame, network=network, variant=variants, agent=agents, cohort=cohorts)
    if data[["buy_kwh", "sell_kwh", "balance_kwh"]].isna().any().any():
        raise ValueError("Missing settlement energy cannot be treated as zero")
    if (data[["buy_kwh", "sell_kwh"]] < 0).any().any():
        raise ValueError("Allocated BUY/SELL requires positive magnitudes")
    return data


def plot_agent_allocation(view, *, network, variant, agents, style=DEFAULT_STYLE):
    data = _settlement_data(view, network=network, variants=variant, agents=agents)
    with publication_style():
        figure, axes = make_figure(max(1, len(agents)))
        for agent, axis in zip(agents, axes, strict=False):
            group = select(data, agent=agent)
            for side, color in (("buy", "#0072B2"), ("sell", "#D55E00")):
                window_series(axis, group, f"{side}_kwh", side.upper(), color)
            axis.set_title(f"{network}: {display_label(agent)} - {provider_label(variant, style)}")
            finish_axis(axis, "Allocated slot\nenergy [kWh]")
        axes[-1].set_xlabel("Delivery time [h]; all products distributed into slots once")
        finish_figure(figure)
        return figure


def plot_allocation_stack(view, *, network, variant, side, agents=None, window_s=None, style=DEFAULT_STYLE):
    if side not in {"buy", "sell"}:
        raise ValueError("Allocation side must be buy or sell")
    data = _settlement_data(view, network=network, variants=variant, agents=agents)
    if window_s is not None:
        data = data[(data.start_s < window_s[1]) & (data.end_s > window_s[0])]
    with publication_style():
        figure, axes = make_figure(1)
        axis = axes[0]
        if data.empty:
            axis.text(0.5, 0.5, "No allocation evidence", transform=axis.transAxes, ha="center")
        else:
            values = data.pivot(index="start_s", columns="agent", values=f"{side}_kwh")  # noqa: PD010
            if values.isna().any().any():
                raise ValueError("Allocation stack requires aligned agent delivery slots")
            values = values.loc[:, values.ne(0).any(axis=0)]
            ends = data.groupby("start_s").end_s.nunique()
            if not ends.eq(1).all():
                raise ValueError("Allocation slots disagree")
            x = np.append(values.index.to_numpy(), data.end_s.max()) / 3600
            y = [np.append(values[column].to_numpy(), values[column].iloc[-1]) for column in values]
            if y:
                axis.stackplot(x, *y, labels=[display_label(name) for name in values], step="post", alpha=0.85)
            else:
                axis.text(0.5, 0.5, "All allocations zero", transform=axis.transAxes, ha="center")
        axis.set_title(
            f"{network} {'supplier' if side == 'sell' else 'BUY'} allocation - {provider_label(variant, style)}"
        )
        if window_s is not None:
            axis.set_xlim(window_s[0] / 3600, window_s[1] / 3600)
        finish_axis(axis, "Allocated slot energy [kWh]")
        axis.set_xlabel("Delivery time [h]; not additional issue-time product energy")
        finish_figure(figure)
        return figure


def plot_market_products(view, *, network, variants, time_view, products=None, agents=None, style=DEFAULT_STYLE):  # noqa: PLR0912 -- separate issue/delivery and absolute/delta panels
    if time_view == "delivery":
        data = _settlement_data(view, network=network, variants=variants, agents=agents)
        groups = [
            (f"{side.upper()} delivery slots (products already distributed)", data, side) for side in ("buy", "sell")
        ]
    elif time_view == "issue":
        data = _product_data(view, network=network, variant=variants, duration_s=None, lead_s=None)
        data = select(data, agent=agents)
        products = products or sorted(set(zip(data.duration_s, data.lead_s, strict=True)))
        groups = [
            (
                f"Product {duration / 60:g} min / lead {lead / 60:g} min",
                select(data, duration_s=duration, lead_s=lead),
                None,
            )
            for duration, lead in products
        ]
    else:
        raise ValueError("Product time view must be issue or delivery")
    with publication_style():
        delta = "F1" in set(data.variant) and len(set(data.variant)) > 1
        figure, axes = make_figure(max(1, len(groups) * (2 if delta else 1)))
        for index, (label, group, delivery_side) in enumerate(groups):
            axis = axes[index * (2 if delta else 1)]
            series = {}
            for variant, variant_label, color in variant_identity(group, style):
                selected = group[group.variant == variant]
                if time_view == "issue":
                    totals = _market_totals(selected)
                    series[variant] = totals.set_index(["issue_s", "duration_s", "lead_s"])
                    for side, line in (("buy", "-"), ("sell", "--")):
                        axis.step(
                            totals.issue_s / 3600,
                            totals[f"cleared_{side}_kwh"],
                            where="post",
                            label=f"{variant_label}: {side.upper()}",
                            linestyle=line,
                            color=color,
                        )
                else:
                    totals = selected.groupby(["start_s", "end_s"], as_index=False)[["buy_kwh", "sell_kwh"]].sum()
                    series[variant] = totals.set_index(["start_s", "end_s"])
                    window_series(axis, totals, f"{delivery_side}_kwh", variant_label, color)
            axis.set_title(f"{network}: {label}")
            finish_axis(axis, "Full product [kWh]" if time_view == "issue" else "Delivery slot [kWh]")
            if group.empty:
                axis.text(0.5, 0.5, "No matching product evidence", transform=axis.transAxes, ha="center")
            if delta:
                difference = axes[index * 2 + 1]
                for variant, variant_label, color in variant_identity(group, style):
                    if variant == "F1":
                        continue
                    if "F1" not in series or not series[variant].index.equals(series["F1"].index):
                        raise ValueError(
                            "Product delta requires exact Persistence issue/product or delivery-slot identity"
                        )
                    columns = (
                        [f"cleared_{side}_kwh" for side in ("buy", "sell")]
                        if time_view == "issue"
                        else [f"{delivery_side}_kwh"]
                    )
                    values = (series[variant][columns] - series["F1"][columns]).reset_index()
                    if time_view == "issue":
                        for side, line in (("buy", "-"), ("sell", "--")):
                            difference.step(
                                values.issue_s / 3600,
                                values[f"cleared_{side}_kwh"],
                                where="post",
                                label=f"{variant_label}: {side.upper()}",
                                color=color,
                                linestyle=line,
                            )
                    else:
                        window_series(difference, values, f"{delivery_side}_kwh", variant_label, color)
                difference.axhline(0, color="black", linewidth=0.6)
                difference.set_title(f"{network}: {label} - delta vs Persistence (F1)", fontsize=9)
                finish_axis(difference, "Delta [kWh]")
        axes[-1].set_xlabel(f"{time_view.title()} time [h]; views must not be added together")
        finish_figure(figure)
        return figure


def _plot_balance_series(view, *, network, variants, agents, cohorts, cumulative, style):
    data = _settlement_data(view, network=network, variants=variants, agents=agents, cohorts=cohorts)
    data["gross_kwh"] = data.balance_kwh.abs()
    with publication_style():
        figure, axes = make_figure(2)
        for variant, label, color in variant_identity(data, style):
            totals = (
                data[data.variant == variant]
                .groupby(["start_s", "end_s"], as_index=False)[["balance_kwh", "gross_kwh"]]
                .sum()
            )
            for axis, column in zip(axes, ("balance_kwh", "gross_kwh"), strict=True):
                if cumulative:
                    values = totals[column].cumsum()
                    axis.plot(totals.end_s / 3600, values, label=label, color=color)
                    if column == "gross_kwh" and not totals.empty:
                        axis.annotate(
                            f"{label}: {values.iloc[-1]:.2f} kWh",
                            (totals.end_s.iloc[-1] / 3600, values.iloc[-1]),
                            xytext=(5, 0),
                            textcoords="offset points",
                            color=color,
                            fontsize=7,
                        )
                else:
                    window_series(axis, totals, column, label, color)
        for axis, meaning in zip(axes, ("Signed balance", "Gross balance"), strict=True):
            finish_axis(axis, f"{meaning}\n[kWh]")
        axes[0].axhline(0, color="black", linewidth=0.6)
        axes[0].set_title(f"{display_label(network)}: {display_label(agents or cohorts or 'all explicit cohorts')}")
        axes[1].set_title("B - Gross: absolute component-period values summed before aggregation", fontsize=8)
        if cumulative and not data.empty:
            axes[1].margins(x=0.3)
        axes[-1].set_xlabel(f"Delivery time [h]; {'cumulative' if cumulative else 'per-period'} balance")
        finish_figure(figure)
        return figure


def plot_component_balance(view, *, network, variants, agents=None, cohorts=None, style=DEFAULT_STYLE):
    return _plot_balance_series(
        view, network=network, variants=variants, agents=agents, cohorts=cohorts, cumulative=False, style=style
    )


def plot_cumulative_balance(view, *, network, variants, agents=None, cohorts=None, style=DEFAULT_STYLE):
    return _plot_balance_series(
        view, network=network, variants=variants, agents=agents, cohorts=cohorts, cumulative=True, style=style
    )
