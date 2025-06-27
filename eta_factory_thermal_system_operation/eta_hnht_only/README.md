# ETA Research Factory Use Case: HNHT Only

The HNHT_only use case is used to develop optimized operating strategies for the thermal supply system of the ETA Research Factory.

For accelerated development and benchmarking in simulation models and the real system, only the Heating Network Hight Temperature (HNHT) is considered in the HNHT_only use case.


## System Overview

![HNHT_only system overview](docs/HNHT_only_system_overview.png)


The figure above shows the hydraulic system of the HNHT only network. It consists of 3 energy converters: two combined heat and power unnits (CHP) and one condensing Boiler (CB). There is a passive buffer storage for hydraulic decoupling. An active VSI storage can be used for decoupling energy production and consumption in time.

## Evaluation Metrics

to be defined

## Simulation Environment

The simulation environment can be used for algorithm development and evaluation. Various scenarios are defined. Real data from EnEffCo database is used as simulation input.

### Scenarios

For every scenario a state variable set is defined as *StateVar_scenario.csv*.

| State variable Set | Configuration |
|:----------|:----------|
| *StateVar_AutomaticMode.csv*          | This set operates all energy convertes in automatic mode, which is realized in the simulation model. No actions from other controllers are set. This condiguration allows benachmarking with the automatic mode.   |
| *StateVar_onlyVSI.csv*                | Data 4   |
| *StateVar_RuleBasedController.csv*    | Data 4   |
| *StateVar_Debugging.csv*    | Data 4   |
| *StateVar_all.csv*    | Data 4   |

### Data

- Unit of electricity is in kW
- Unit of thermal load is in kW
- Unit of mass flow is in m^3/h
- electricity consumption is positive, electricity production is positive

## Real Environment

to be developed

## Code Structure

## ToDos

- find out why heat flow rate of hex1 is in kW not W
- add new state var in all use cases

- having progress bar plot as config input
- gas price as timeseries input
- all Aggregate Training Data .py in one script
- add el load from building for use-case, this is not the correct EnEffCo data yet!
- clean reward function
