"""Settlement figures; net cancellation is not balancing effort."""

from .style import DEFAULT_STYLE, finish_axis, finish_figure, make_figure, publication_style, variant_identity
from .validation import require_spec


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
                axis.set_xticks(range(len(identities)), [name for name, _, _ in identities])
                axis.set_title(f"{network}: {cohort.replace('_', ' ')}; gross = bars, signed = black diamonds")
                finish_axis(axis, "Balancing [kWh]")
        if not networks:
            axes[0].text(0.5, 0.5, "No settlement evidence", transform=axes[0].transAxes, ha="center")
        finish_figure(figure)
        return figure
