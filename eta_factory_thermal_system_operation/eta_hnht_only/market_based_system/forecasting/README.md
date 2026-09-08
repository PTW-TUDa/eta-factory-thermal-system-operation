# Demand forecast providers

`ConsumerAgent` obtains product-aligned demand information through `DemandForecastProvider`. The selected provider is configured through `model_parameters.forecast_provider`.

Currently supported:

- `legacy_scenario_window`: preserves the previous scenario-window lookup and short-product aggregation. Its output is marked as `oracle` because the requested window can extend beyond the forecast issue time.

Planned providers are causal persistence and the externally trained transparent DI-3 model. Unsupported provider identifiers fail explicitly. If a supported provider has no value for a valid request, the consumer retains its meter-derived fallback demand.

The simulation configuration selects the legacy provider explicitly. Live configurations have not been changed.
