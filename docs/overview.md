# Overview

ETA Factory Thermal System Operation (EFTSO) is designed to enable the benchmarking of advanced control strategies in industrial energy systems through the comparison of control strategies under reproducible experimental conditions using standardized evaluation metrics. To achieve this, EFTSO covers the lifecycle of a control experiment, including (i) system representation and controller development, (ii) deployment and execution, and (iii) data analysis and performance evaluation.

EFTSO extends and implements the abstract classes of our control framework ETA Ctrl [1](#ref-1). ETA Ctrl implements a modular agent–environment abstraction based on Gymnasium [2](#ref-2) and is compatible with the interface of Stable-Baselines3 [3](#ref-3). Within this abstraction, a control strategy is represented as an Agent that computes actions based on Environment observations.

The deployment and execution phase is orchestrated by an instance of the `EtaCtrl` class. The following figure illustrates the simplified control sequence.

`EtaCtrl` invokes `Env.reset()`, which initializes the system state and retrieves initial data from the backend. The environment then returns the initial observations. Within the control loop, observations are passed to the agent, which computes actions that are then applied via `Environment.step()`, which advances the system state. Internally, the environment queries the `Scenario Manager`, updates the state and then interacts with the backend to either simulate system dynamics or apply actions to a real system. Updated observations are returned, and the loop continues until the experiment ends. After the control loop, data analysis and evaluation are performed. `Environment.render()` triggers the performance evaluation module of EFTSO, which returns the performance indicators, visualizes the experiment, and generates reports.


![Sequence diagram of agent and environment interaction](assets/eftso_sequence_diagram.svg)

## Repository layout

The Python package is located in `eta_factory_thermal_system_operation/`. The most relevant parts are:

- `eta_hnht_only/`: the HNHT use case. It contains controller implementations, environment definitions, scenario data utilities, evaluation code, and result folders.
- `eta_hnht_only/experiments/`: self-contained experiment families for automatic control, rule-based debugging, the multi-agent market-based controller (MBC), MPC, RL, and FMU parameter identification, together with their experiment-specific configs and state-variable CSVs.
- `eta_hnht_only/evaluation/`: shared episode evaluation and plotting scripts.
- `eta_hnht_only/environment/`: simulation and live environments, the FMU, FMU parameter files, and live OPC UA mappings.
- `eta_hnht_only/controller/`: controller-side code and configuration for rule-based, MPC, DRL, and market-based control experiments.
- `eta_hnht_only/experiments/mpc/model/`: the linear HNHT model used by the MPC controller.
- `eta_hnht_only/market_based_system/`: market-based control components, including traders, market models, pricing models, and message utilities.
- `utils/`: use-case independent evaluation, data, live, RL, MPC, and FMU identification utilities.
- `utils/rl_utils/`: utilities for RL experiments, including action masking, reward helpers, trajectory recording, and Weights and Biases support for callbacks and sweeps.
- `utils/fmu_parameter_identification/`: reusable FMU parameter-identification workflow and helper functions.
- `simulation_models/`: Modelica package for the ETA Factory thermal supply system and the HNHT FMU export model.
- `tests/`: pytest tests for the market-based control components and related helpers.

## References

- <a id="ref-1"></a> **[1]** *ETA Ctrl.* Andreas Clement, Jan Stock, Jan-Niklas Balzer, and Matthias Weigold, 2026. DOI: [10.5281/zenodo.18670778](https://doi.org/10.5281/zenodo.18670778).
- <a id="ref-2"></a> **[2]** *Gymnasium: A Standard Interface for Reinforcement Learning Environments.* Mark Towers, Ariel Kwiatkowski, Jordan Terry, John U. Balis, Gianluca De Cola, Tristan Deleu, Manuel Goulão, Andreas Kallinteris, Markus Krimmel, Arjun KG, Rodrigo Perez-Vicente, Andrea Pierré, Sander Schulhoff, Jun Jet Tai, Hannah Tan, and Omar G. Younis, 2024. DOI: [10.48550/arXiv.2407.17032](https://doi.org/10.48550/arXiv.2407.17032).
- <a id="ref-3"></a> **[3]** *Stable-Baselines3: Reliable Reinforcement Learning Implementations.* Antonin Raffin, Ashley Hill, Adam Gleave, Anssi Kanervisto, Maximilian Ernestus, and Noah Dormann, 2021. No DOI assigned; [Journal of Machine Learning Research article](https://jmlr.org/papers/v22/20-1364.html).
