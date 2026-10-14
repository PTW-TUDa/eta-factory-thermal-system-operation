"""Point-forecast figures preserving agent/product/lead identity."""

import numpy as np
import pandas as pd

from .contracts import ForecastView
from .style import (
    DEFAULT_STYLE,
    PROVIDER_LABELS,
    display_label,
    finish_axis,
    finish_figure,
    make_figure,
    provider_label,
    publication_style,
    variant_identity,
    window_series,
)
from .validation import require_spec, select


def forecast_scores(view: ForecastView) -> pd.DataFrame:
    """Only forecast errors are summarized; official system KPIs are never recalculated."""
    require_spec(view, "actual_kw", "kW", kind="power")
    require_spec(view, "prediction_kw", "kW", kind="power")
    if view.frame[["actual_kw", "prediction_kw"]].isna().any().any():
        raise ValueError("Forecast error scores require complete actual/prediction pairs")
    rows = []
    for identity, group in view.frame.groupby(["variant", "network", "agent", "duration_s", "lead_s"], sort=True):
        error = group.prediction_kw - group.actual_kw
        rows.append(
            dict(zip(["variant", "network", "agent", "duration_s", "lead_s"], identity, strict=True))
            | {"mae_kw": float(error.abs().mean()), "rmse_kw": float(np.sqrt((error**2).mean())), "count": len(group)}
        )
    return pd.DataFrame(
        rows, columns=["variant", "network", "agent", "duration_s", "lead_s", "mae_kw", "rmse_kw", "count"]
    )


def plot_forecast_timeline(view, *, network, agent, duration_s, lead_s, variants=None, style=DEFAULT_STYLE):
    require_spec(view, "actual_kw", "kW")
    require_spec(view, "prediction_kw", "kW")
    data = select(view.frame, network=network, agent=agent, duration_s=duration_s, lead_s=lead_s, variant=variants)
    with publication_style():
        figure, axes = make_figure(1)
        axis = axes[0]
        for name, label, color in variant_identity(data, style):
            group = data[data.variant == name]
            display = label if name in PROVIDER_LABELS else f"{label}: {display_label(group.provider.iloc[0])}"
            window_series(axis, group, "prediction_kw", display, color)
        if not data.empty:
            window_series(
                axis, data[data.variant == sorted(data.variant.unique())[0]], "actual_kw", "Actual target mean", "black"
            )
        else:
            axis.text(0.5, 0.5, "No forecast evidence", transform=axis.transAxes, ha="center")
        axis.set_title(f"{network}: {display_label(agent)}; product {duration_s / 60:g} min, lead {lead_s / 60:g} min")
        finish_axis(axis, "Signed demand [kW]")
        axis.set_xlabel("Delivery window [h from evaluation start, UTC]")
        finish_figure(figure)
        return figure


def plot_forecast_horizon_heatmap(view, *, metric="mae_kw", variants=None, style=DEFAULT_STYLE):
    if metric not in {"mae_kw", "rmse_kw"}:
        raise ValueError("Forecast heatmap metric must be mae_kw or rmse_kw")
    require_spec(view, "prediction_kw", "kW")
    require_spec(view, "actual_kw", "kW")
    scores = forecast_scores(view)
    scores = select(scores, variant=variants) if not scores.empty else scores
    names = sorted(scores.variant.unique()) if not scores.empty else []
    with publication_style():
        figure, axes = make_figure(max(1, len(names)), sharex=False)
        if not names:
            axes[0].text(0.5, 0.5, "No forecast scores", transform=axes[0].transAxes, ha="center")
        vmax = max(float(scores[metric].max()), 1e-9) if names else 1.0
        for name, axis in zip(names, axes, strict=False):
            data = scores[scores.variant == name].copy()
            data["horizon"] = [
                f"{duration / 60:g}/{lead / 60:g}" for duration, lead in zip(data.duration_s, data.lead_s, strict=True)
            ]
            values = data.pivot(index=["network", "agent"], columns="horizon", values=metric)  # noqa: PD010 -- duplicates must not be aggregated
            horizons = [
                f"{duration / 60:g}/{lead / 60:g}"
                for duration, lead in sorted(set(zip(data.duration_s, data.lead_s, strict=True)))
            ]
            values = values.reindex(columns=horizons)
            image = axis.imshow(values.to_numpy(), aspect="auto", cmap="cividis", vmin=0, vmax=vmax)
            axis.set_yticks(range(len(values)), [f"{n}: {display_label(a)}" for n, a in values.index], fontsize=7)
            axis.set_xticks(range(len(values.columns)), values.columns)
            axis.set_xlabel("Product / lead [min]")
            axis.set_title(provider_label(name, style))
            figure.colorbar(image, ax=axis, label=f"{metric.split('_')[0].upper()} [kW]")
        return figure
