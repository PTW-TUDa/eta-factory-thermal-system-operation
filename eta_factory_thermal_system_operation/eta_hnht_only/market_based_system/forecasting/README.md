# Demand forecast providers

`ConsumerAgent` obtains product-aligned demand information through `DemandForecastProvider`. The selected provider is configured through `model_parameters.forecast_provider`.

Currently supported:

- `legacy_scenario_window`: preserves the previous scenario-window lookup and short-product aggregation. Its output is marked as `oracle` because the requested window can extend beyond the forecast issue time.
- `persistence`: DI-1 uses the last fully completed source value before the forecast issue time and holds it constant over the requested product window. `forecast_source_cadence_s` defines the completed source interval and defaults to 60 seconds.

The externally trained transparent DI-3 model remains planned. Unsupported provider identifiers fail explicitly. If a supported provider has no value for a valid request, the consumer retains its meter-derived fallback demand.

The simulation configuration selects DI-1 for `StaticHeatingSystem` and retains the legacy provider for the other consumers. Live configurations have not been changed.
