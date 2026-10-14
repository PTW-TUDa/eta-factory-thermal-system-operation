"""Raw-unit small multiples using saved official or declared supplemental KPIs."""

import pandas as pd

from .contracts import KPIView
from .style import (
    DEFAULT_STYLE,
    display_label,
    finish_axis,
    finish_figure,
    make_figure,
    publication_style,
    variant_identity,
)
from .validation import select


def metrics_from_evaluation(evaluation: dict, variant: str, *, scope: str) -> list[dict]:
    """Adapt existing value/unit leaves, without calculating any metric."""
    return [
        {
            "variant": variant,
            "metric": f"{category}/{metric}",
            "value": leaf["value"],
            "unit": leaf["unit"],
            "origin": "official",
            "scope": scope,
        }
        for category, metrics in evaluation.items()
        for metric, leaf in metrics.items()
        if isinstance(leaf, dict) and "value" in leaf and "unit" in leaf
    ]


def metrics_from_result(result, variant: str) -> KPIView:
    """Accept an already loaded EvaluationResult, never an experiment runner."""
    rows = []
    for episode in result.episodes:
        rows.extend(
            metrics_from_evaluation(
                episode.metrics, f"{variant}/episode-{episode.episode}", scope=result.scenario or "unspecified"
            )
        )
    frame = pd.DataFrame(rows, columns=KPIView.required).sort_values(list(KPIView.identity)).reset_index(drop=True)
    return KPIView(frame, {})


def plot_kpi_comparison(view, *, metrics, variants=None, style=DEFAULT_STYLE):
    with publication_style():
        figure, axes = make_figure(max(1, len(metrics)), sharex=False)
        for metric, axis in zip(metrics, axes, strict=False):
            data = select(view.frame, metric=metric, variant=variants)
            if data.empty:
                axis.text(0.5, 0.5, "KPI unavailable", transform=axis.transAxes, ha="center")
                axis.set_ylabel("Unavailable [unit unknown]")
                continue
            if any(len(set(data[column])) != 1 for column in ("unit", "origin", "scope")):
                raise ValueError(f"Incompatible KPI unit/origin/scope: {metric}")
            for i, (name, label, color) in enumerate(variant_identity(data, style)):
                axis.bar(i, data[data.variant == name].value.iloc[0], color=color, label=label)
            axis.set_xticks(range(len(data)), [label for _, label, _ in variant_identity(data, style)])
            axis.set_title(f"{style.labels.get(metric, display_label(metric))} ({data.origin.iloc[0]})")
            finish_axis(axis, f"Metric [{data.unit.iloc[0]}]")
        finish_figure(figure)
        return figure
