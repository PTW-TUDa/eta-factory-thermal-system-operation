# Getting Started

This section briefly describes how to run a first experiment.

### Get Historical Scenario Data

Historical scenario data is used for simulation inputs such as thermal loads, electrical demand outside the HNHT, energy prices, emissions, ambient temperature, and production mode. The dataset used in this repository covers 10 August 2024 to 8 December 2025 in a 60-second resolution and is available from [TUDataLib](https://doi.org/10.48328/tudatalib-2210).

Place `ETAFactory_HNHT_ScenarioData.csv` in `eta_factory_thermal_system_operation/eta_hnht_only/data`.

### Include Your Own Control Algorithm

The first experiment can be performed once the required packages have been installed and the scenario data is available. To simulate the model with historic scenario data, run:

```shell
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.automatic.evaluate
```

In this configuration, no actions are overwritten and the HNHT runs in automatic mode.

Create or adapt a state-variable CSV to define the action and observation interface. State-variable interfaces are stored with their experiment family under `eta_hnht_only/experiments`.
