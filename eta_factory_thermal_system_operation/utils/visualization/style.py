"""Scoped figure styling and deterministic semantic identities."""

from contextlib import contextmanager
from hashlib import sha256
from textwrap import fill

import matplotlib as mpl
from matplotlib.figure import Figure

from .contracts import PlotStyle

COLORS = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#444444")
DEFAULT_STYLE = PlotStyle()


@contextmanager
def publication_style():
    with mpl.rc_context(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9,
            "axes.labelsize": 9,
            "legend.fontsize": 7,
            "axes.titlesize": 10,
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.hashsalt": "eftso-v1",
        }
    ):
        yield


def make_figure(rows: int, *, sharex: bool = True):
    figure = Figure(figsize=(10, max(2.6, rows * 1.65)), layout="constrained")
    axes = figure.subplots(rows, 1, sharex=sharex, squeeze=False)[:, 0]
    return figure, axes


def variant_identity(frame, style: PlotStyle):
    return [
        (
            name,
            style.labels.get(name, name),
            style.colors.get(name, COLORS[sha256(name.encode()).digest()[0] % len(COLORS)]),
        )
        for name in sorted(frame.variant.unique())
    ]


def finish_axis(axis, ylabel: str) -> None:
    axis.set_ylabel(ylabel)
    axis.grid(alpha=0.2)


def finish_figure(figure) -> None:
    handles = {}
    for axis in figure.axes:
        items, labels = axis.get_legend_handles_labels()
        for item, label in zip(items, labels, strict=True):
            handles.setdefault(label, item)
    if handles:
        labels = [fill(label, width=40, break_long_words=False, break_on_hyphens=False) for label in handles]
        figure.legend(list(handles.values()), labels, loc="outside lower center", ncol=2, fontsize=7)


def window_series(axis, frame, value, label, color):
    """Draw each half-open window separately; overlapping horizons are filtered upstream."""
    x, y = [], []
    for row in frame.sort_values("start_s").itertuples():
        x.extend([row.start_s / 3600, row.end_s / 3600, float("nan")])
        y.extend([getattr(row, value), getattr(row, value), float("nan")])
    axis.plot(x, y, label=label, color=color, linewidth=1.1)
