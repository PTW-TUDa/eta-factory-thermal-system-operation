# Overview

ETA Factory Thermal System Operation (EFTSO) is designed to enable the benchmarking of advanced control strategies in industrial energy systems through the comparison of control strategies under reproducible experimental conditions using standardized evaluation metrics. To achieve this, EFTSO covers the lifecycle of a control experiment, including (i) system representation and controller development, (ii) deployment and execution, and (iii) data analysis and performance evaluation.

EFTSO extends and implements the abstract classes of our control framework ETA Ctrl <a href="#ref-1">[1]</a>. ETA Ctrl implements a modular agent–environment abstraction based on Gymnasium <a href="#ref-2">[2]</a> and is compatible with the interface of Stable-Baselines3 <a href="#ref-3">[3]</a>. Within this abstraction, a control strategy is represented as an Agent that computes actions based on Environment observations.

The deployment and execution phase is orchestrated by an instance of the `EtaCtrl` class. The following figure illustrates the simplified control sequence.

`EtaCtrl` invokes `Env.reset()`, which initializes the system state and retrieves initial data from the backend. The environment then returns the initial observations. Within the control loop, observations are passed to the agent, which computes actions that are then applied via `Environment.step()`, which advances the system state. Internally, the environment queries the `Scenario Manager`, updates the state and then interacts with the backend to either simulate system dynamics or apply actions to a real system. Updated observations are returned, and the loop continues until the experiment ends. After the control loop, data analysis and evaluation are performed. `Environment.render()` triggers the performance evaluation module of EFTSO, which returns the performance indicators, visualizes the experiment, and generates reports.


![Sequence diagram of agent and environment interaction](assets/eftso_sequence_diagram.svg)

## Package layout

The Python package is in `eta_factory_thermal_system_operation/`:

- `eta_hnht_only/` contains the HNHT controllers, simulation and real-world environments, and performance evaluation. Its `experiments/` directory groups run settings and state-variable interfaces by controller family.
- `eta_heating_networks/` extends the simulated HNHT use case with the low-temperature heating network (HNLT). It contains the combined-network environment, scenario-data tools, and an automatic-controller evaluation.
- `agents/` contains reusable agent implementations. Offline reinforcement-learning algorithms are grouped under `agents/offline_rl/`, including `iql/` and the shared `common/` package.
- `utils/` holds evaluation, data, live-operation, RL, MPC, market-based control, and FMU identification components shared across use cases.
- `simulation_models/` contains the Modelica system models used for simulation and FMU export.
- `tests/` contains automated checks for both use cases and reusable components.

## References

- <a id="ref-1"></a> **[1]** *ETA Ctrl.* Andreas Clement, Jan Stock, Jan-Niklas Balzer, and Matthias Weigold, 2026. DOI: [10.5281/zenodo.18670778](https://doi.org/10.5281/zenodo.18670778).
- <a id="ref-2"></a> **[2]** *Gymnasium: A Standard Interface for Reinforcement Learning Environments.* Mark Towers, Ariel Kwiatkowski, Jordan Terry, John U. Balis, Gianluca De Cola, Tristan Deleu, Manuel Goulão, Andreas Kallinteris, Markus Krimmel, Arjun KG, Rodrigo Perez-Vicente, Andrea Pierré, Sander Schulhoff, Jun Jet Tai, Hannah Tan, and Omar G. Younis, 2024. DOI: [10.48550/arXiv.2407.17032](https://doi.org/10.48550/arXiv.2407.17032).
- <a id="ref-3"></a> **[3]** *Stable-Baselines3: Reliable Reinforcement Learning Implementations.* Antonin Raffin, Ashley Hill, Adam Gleave, Anssi Kanervisto, Maximilian Ernestus, and Noah Dormann, 2021. No DOI assigned; [Journal of Machine Learning Research article](https://jmlr.org/papers/v22/20-1364.html).
