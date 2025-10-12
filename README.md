# ETA Factory Thermal System Operation

The energy- and cost-efficient operation of industrial energy supply systems is challenging for conventional control strategies. Control strategies, such as Deep Reinforcement Learning or Model Predictive Control, can optimize the operation, but are often benchmarked in simulation without the transfer to the real world. The **ETA Factory Thermal System Operation** framework is suitable for the development, benchmarking and simulation-to-real (Sim2Real) transfer of optimized control strategies. We implement the Heating Network High Temperature (HNHT) of the ETA Research Factory as a real, industrial use case.

## Framework Structure

The framework consists of the following main packages:
- **common**: Contains use case independent functions and helpers.
- **eta_hnht_only**: Implements the HNHT use case, including the live and simulation environment.
- **parameter_identification**: Provides generic functionality for parameter identification of FMU models, independent of any use case.
- **simulation**: Contains the Modelica models of the various use-cases. For now, this includes only the HNHT.


## Development

If you want to perform experiments or development work, you have to install Poetry. See the [ETA Ctrl docs](https://eta-ctrl.readthedocs.io/en/latest/guide/development.html) for more information.

### Install required packages

To install the project along with its development dependencies, navigate to the project folder and execute the following command:

    poetry install

Followed by

    poetry run pre-commit install

After this you are ready to perform the first commits to the repository.

Pre-commit ensures that the repository accepts your commit, automatically fixes some code styling problems and provides some hints for better coding.

### Recommended Extensions

To adhere to the code style, it is recommended that you use the VS Code *Ruff* extension.

The *Edit CSV* extension is also useful for specifying a state variable configuration.

### Adding dependencies
Adding dependencies to the project can be done via

    poetry add <package-name>@latest

## Getting Started

This section briefly describes the process to run a first experiment.

### Get Historical Scenario Data

Aggregate the scenario data, currently available from 10 August 2024–1 October 2025 in a 60-second resolution from *TUDataLib*.

Place the file *ETAFactory_HNHT_ScenarioData.csv* inside the directory *eta_factory_thermal_system_operation/eta_hnht_only/data*.

### Include Your Own Control Algorithm

The first experiment can be performed once the required packages have been installed and the data has been aggregated as described above. To simulate the model with historic scenario data, run  *eta_factory_thermal_system_operation/eta_hnht_only/automatic_mode_sim.py*. In this configuration, no actions are overwritten and the HNHT runs in automatic mode.

Create a state variable file in *eta_factory_thermal_system_operation/eta_hnht_only/environment/state_variables* to define your own action space and observation space for rule-based controllers, deep reinforcement learning algorithms or model predictive control.

### Perform live experiment

Run *eta_factory_thermal_system_operation/eta_hnht_only/automatic_mode_live.py* to run a live experiment in automatic mode, without any actions set in the real system.

## Simulation

The simulation model HNHT_Producers_Only is available in the folder *eta_factory_thermal_system_operation/simulation*. To open the model in Dymola, install the `ThermalSystemsControlLib <https://git.ptw.maschinenbau.tu-darmstadt.de/eta-fabrik/public/thermalsystemscontrollib/>`_ and adjust the file *Dymola_setup.mos* according to your local system paths.

The model to export as a FMU file is the following: *ETAFactoryThemalSupplySystems.ETAFactory_HeatingSystems_HNHT_Producers_Only*. Additional information can be found in the model documentation.
