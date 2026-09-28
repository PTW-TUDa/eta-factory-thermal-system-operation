# Demand forecast providers

`ConsumerAgent` obtains product-aligned demand information through `DemandForecastProvider`. The selected provider is configured through `model_parameters.forecast_provider`.

Providers access time-series inputs through `ForecastDataSource`, not through scenario files directly. Historical observations require an explicit `as_of_time_s` and cannot request a window beyond that decision time. Known-future exogenous inputs use a separate channel and must be registered explicitly. The current `SimulationScenarioDataSource` keeps `DynamicObject` and CSV loading behind this boundary; it does not register any known-future signals. An online data-source implementation is not included yet.

Currently supported:

- `legacy_scenario_window`: preserves the previous scenario-window lookup and short-product aggregation. Its output is marked as `oracle` because the requested window can extend beyond the forecast issue time.
- `oracle_mean`: DI-0 returns the arithmetic target-window mean through the explicitly privileged oracle channel.
- `persistence`: DI-1 uses the last fully completed source value before the forecast issue time and holds it constant over the requested product window. `forecast_source_cadence_s` defines the completed source interval and defaults to 60 seconds.
- `ridge_regression`: DI-3 performs causal NumPy inference from the versioned standardized Ridge artifact and falls back explicitly to DI-1 when required history is unavailable.

Unsupported provider identifiers fail explicitly. If a supported provider has no value for a valid request, the consumer retains its meter-derived fallback demand.

The simulation configuration selects DI-1 for `StaticHeatingSystem` and retains the legacy provider for the other consumers. Live configurations have not been changed.
