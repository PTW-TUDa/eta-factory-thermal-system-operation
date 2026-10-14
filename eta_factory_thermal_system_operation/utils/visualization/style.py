"""Scoped figure styling and deterministic semantic identities."""

from contextlib import contextmanager
from hashlib import sha256
from textwrap import fill

import matplotlib as mpl
from matplotlib.figure import Figure

from .contracts import PlotStyle

COLORS = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#444444")
DEFAULT_STYLE = PlotStyle()

PROVIDER_LABELS = {
    "B0": "Current heuristic (B0)",
    "F1": "Persistence (F1)",
    "F2": "Ridge (F2)",
    "F3": "Oracle (F3)",
}
DISPLAY_LABELS = {
    "CHP1System": "CHP1",
    "CHP2System": "CHP2",
    "CondensingBoilerSystem": "Condensing Boiler",
    "HeatPump1System": "HP1",
    "HeatExchanger1System": "HEX1",
    "VSIStorageSystem": "VSI",
    "HVFAStorageSystem": "HVFA",
    "OuterCapillaryTubeMatsSystem": "OCTM",
    "StaticHeatingSystem": "Static Heating",
    "UnderfloorHeatingSystem": "Underfloor Heating",
    "InnerCapillaryTubeMatsSystem": "Inner Capillary Tube Mats",
    "CentralMachineHeatingSystem": "Central Machine Heating",
    "CentralMachineSupplySystem": "Central Machine Supply",
    "CompressorSystem": "Compressor",
    "selected_consumer": "forecast-selected consumers",
    "unchanged_consumer": "unchanged consumers",
    "structural": "structural components",
    "consumer_product": "Consumer forecast/product decisions",
    "component_step": "Component control steps",
    "component_period": "Component delivery decisions",
    "A: forecast -> bid": "Forecast difference lost before bid (A)",
    "B: bid -> clearing": "Bid difference lost at clearing (B)",
    "C: allocation -> local request": "Allocation difference lost before local request (C)",
    "D: local request / written adapter": "Information lost at local request / action adapter (D)",
    "unchanged allocation": "Allocation unchanged",
    "continues beyond clearing": "Difference propagates beyond clearing",
    "no forecast difference": "No forecast difference",
    "continues beyond written (not causal)": "Difference propagates beyond written action (not causal)",
    "lower_bound_clipped": "lower-bound clipped",
    "fixed_temperature": "fixed temperature",
    "legacy_scenario_window": "Future-informed scenario heuristic",
    "persistence": "Persistence",
    "ridge": "Ridge",
    "di3_ridge": "Ridge",
    "oracle": "Oracle (non-deployable)",
    "costs/costs_total": "Total energy costs",
    "costs/total": "Total energy costs",
    "CO2_emissions/CO2_emissions_sum": "CO2 emissions",
    "energy_efficiency/energy_gas_consumption": "Gas energy consumption",
    "energy_efficiency/energy_electrical_consumption": "Electrical energy consumption",
    "security_of_supply/hnht_rmse": "HNHT temperature RMSE",
    "security_of_supply/hnlt_heating_rmse": "HNLT heating temperature RMSE",
    "balancing/HNHT/selected_consumer": "HNHT selected-consumer gross balancing",
    "balancing/HNLT/selected_consumer": "HNLT selected-consumer gross balancing",
    "boiler/absolute_delivery_error": "Boiler absolute interval delivery error",
}
DISPLAY_LABELS.update(
    {
        f"{network}: {key}": f"{network}: {label}"
        for network in ("HNHT", "HNLT")
        for key, label in tuple(DISPLAY_LABELS.items())
        if key.endswith("System")
    }
)


def display_label(value):
    """Map explicit identities, including selections, without rewriting evidence keys."""
    if isinstance(value, (tuple, list)):
        return ", ".join(display_label(item) for item in value)
    return DISPLAY_LABELS.get(value, value)


def provider_label(name, style=DEFAULT_STYLE):
    return style.labels.get(name, PROVIDER_LABELS.get(name, name))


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
            provider_label(name, style),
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
