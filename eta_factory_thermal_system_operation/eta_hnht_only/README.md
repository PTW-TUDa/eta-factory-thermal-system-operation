# ETA Research Factory Use Case: HNHT Only

The HNHT_only use case is used to develop optimized operating strategies for the thermal supply system of the ETA Research Factory.

For accelerated development and benchmarking in simulation models and the real system, only the Heating Network Hight Temperature (HNHT) is considered in the HNHT_only use case.


## System Overview

![HNHT_only system overview](docs/HNHT_only_system_overview.png)


The figure above shows the hydraulic system of the HNHT only network. It consists of 3 energy converters: two combined heat and power unnits (CHP) and one condensing Boiler (CB). There is a passive buffer storage for hydraulic decoupling. An active VSI storage can be used for decoupling energy production and consumption in time.

## Evaluation Metrics

The performance of various operation strategies should be evaluated using common metrics. These are independent of a strategy cost function. For this purpose we introduce different categories.

**1. Energy Efficiency**

The gas and electricity consumption is calculated and evaluated in kWh. Since this energy consumption depends heavily on whether a thermal storage is full or empty at the beginning and end of the episode, the change in thermal energy stored within the system boundary is also calculated.

The relevant factor is then the ratio of consumed energy (gas and electricity) and stored thermal energy plus supplied thermal energy.

$$
\text{energy efficiency} = \frac{E_{\text{gas}} + E_{\text{el}}}{E_{\text{th, stored}} + E_{\text{th, load}}} * 100 \%
$$

**2. Costs**

*Electrical Energy Costs:*

The CHPs produce electrical energy, white the pumps are consumers. For this use case, we assume that there is no remuneration for feed-in due to the low electrical CHP power output (6 and 9 kW). This leads to a more complex relationship between CHP operation and electrical costs, as the power consumption of the rest of the factory, including other energy supply systems, production machines and the building, must be considered.

If no electricity is fed into the grid at the level of the entire factory, the electricity costs are calculated as follows:

$$
\text{costs}_{\mathrm{el}} = hnht_{\mathrm{electricity\_consumption}} \times C_{\mathrm{el}}
$$

Otherwise, we just calculate costs for the amount of overall electrical energy, which the CHPs compensate for:

$$
\mathrm{costs}_{\mathrm{el}} = \eta_{\mathrm{electricity\_consumption}} \times C_{\mathrm{el}}
$$

This leads to the fact that electrical energy fed into the grid does not generate any income. Note, thate $\text{costs_{el}}$ is mostly negative due to the CHPs. We assume Day-Ahead prices.

*Gas Energy Costs:*

To calculate the gas costs we assume a constant gas price:

$$
\mathrm{costs}_{\mathrm{gas}} = hnht_{\mathrm{gas\_consumption}} \times C_{\mathrm{gas}}
$$

*Maintanance:*

The CHP (combined heat and power units) have a maintenance contract under which they are billed per operating hour. This is taken into account accordingly in the evaluation.

$$
\mathrm{costs}_{\mathrm{maintenance}} = CHP_{\mathrm{runtime}} \times C_{\mathrm{maintenance}}
$$

*Total Costs:*

While we do calculate the total costs, we do compare strategies based on the stored thermal energy plus supplied thermal energy as described above.

$$
\mathrm{costs\ of\ thermal\ energy} = \frac{C_{\mathrm{total}}}{E_{\mathrm{th,\ stored}} + E_{\mathrm{th,\ load}}}
$$


**3. Security of Supply**

The security of supply is measured based on the uppter buffer temperature, since this equals the consumer feed temperature. To ensure security of supply, this temperature should be greater than the target temperatre. The target temperature is dependent on the operation mode:
- production mode: 70 °C
- building mode: 55 °C

Since a greater deviation from this target value means a greater loss in terms of security of supply, we consider the RMSE. This is only calculated for downward deviations, as a higher temperature does not restrict the security of supply.
$$
e_i = \mathrm{temperature}_i - \mathrm{target\_temperature}
$$

$$
\mathrm{RMSE} = \sqrt{\frac{1}{n} \sum_{i=1}^{n} e_i^2} \quad \text{for } e_i < 0
$$

**4. Wear and Tear**

While there are specifications for the CHPs regarding the minimum runtime per start (3 hours per start on average), the longer the running time per start, the better.

Therefore we calculate minimum runtime violations as well as the average runtime per start.

$$
\mathrm{CHP\ mean\ runtime} = \frac{\mathrm{total\_runtime}}{n_{\mathrm{switches}}}
$$

## Simulation Environment

The simulation environment can be used for algorithm development and evaluation. Various scenarios are defined. Real data from EnEffCo database is used as simulation input.

### Scenarios

For every scenario a state variable set is defined as *StateVar_scenario.csv*.

| State variable Set | Configuration |
|:----------|:----------|
| *StateVar_AutomaticMode.csv*          | This set operates all energy convertes in automatic mode, which is realized in the simulation model. No actions from other controllers are set. This configuration allows benachmarking with the automatic mode.   |
| *StateVar_RuleBasedController.csv*    | This set can be used when actions are defined within a controller.   |
| *StateVar_Debugging.csv*    | This set allow to add more state variable for debugging, without changing the actual state var condiguration. It can be passed additionally when defining the experiment.   |
| *StateVar_DRL.csv*    | This set is used for a DRL agent, whereby 5 actions are defined to control all hnht only systems on a system level.  |

### Data

- Unit of electricity is in kW
- Unit of thermal load is in kW
- Unit of mass flow is in m^3/h
- electricity consumption is positive, electricity production is positive
- costs are positive - if money is earned, the costs get negetive

## Real Environment

to be developed

## Code Structure

## ToDos

- gas price as timeseries input
- get actual Day-Ahead prices instead of sin()
