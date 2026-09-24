# HNHT only

The HNHT use case develops and benchmarks operational control strategies for the High Temperature Heating Network (HNHT) of the ETA Research Factory. We provide both, simulation and real-world environment.

## Experiment Layout

Scenario-data tools in `data/` are named `aggregate_scenario_data.py`,
`plot_scenario_data.py`, and `update_scenario_data.py`.
Consumer volume-flow state names use `VolumeFlow_CentralMachineHeating`,
`VolumeFlow_HeatExchanger1`, and `VolumeFlow_StaticHeating`. These replace the
former `MassFlow_` names without changing units, external signal mappings, or values.
Historical episode logs retain their old column names; rename those columns before
using the current plotting code. Source scenario-data columns are unchanged.

Executable experiment definitions are grouped by controller family. Each family owns the entry points, ETA Ctrl JSON configurations, and state-variable interfaces required to run it:

```text
eta_hnht_only/
├── experiments/
│   ├── automatic/
│   │   ├── evaluate.py
│   │   ├── live.py
│   │   ├── real2sim.py
│   │   ├── config.json
│   │   ├── config_live.json
│   │   ├── state_variables.csv
│   │   └── state_variables_live.csv
│   ├── ...
│   └── fmu_parameter_identification/
│       ├── identify.py
│       └── state_variables.csv
└── evaluation/
    ├── evaluate_episode.py
    ├── evaluate_episode_over_time.py
    └── plot_bidding_log.py
```

Scripts named `live.py` can connect to the real ETA Factory automation system. They must only be run when real-system access and the required safety conditions are confirmed.

## System Overview

![HNHT-only system overview](../../assets/hnht-system.svg)

The main components of the system include: two combined heat and power units (CHP1, CHP2), one condensing boiler (CB), a passive buffer storage (BS), and an active vacuum super insulated storage (VSI).

The HNHT supplies the central machine supply (CMS), static heating (SH), and the HNLT heat exchanger (HEX1). CHP and CB systems are treated as producer systems \(p \in \mathcal{P} = \{\mathrm{CHP1}, \mathrm{CHP2}, \mathrm{CB}\}\).

## Operational Control Requirements

The HNHT has two operating modes, selected by \(b^{\mathrm{prod}} \in \{0,1\}\). In production mode, a higher upper buffer storage temperature is required for the production process. In building mode, the target is reduced to improve efficiency:

$$
T^{\mathrm{up,target}}_{\mathrm{BS}} =
\begin{cases}
55\,^\circ\mathrm{C}, & b^{\mathrm{prod}} = 0 \\
70\,^\circ\mathrm{C}, & b^{\mathrm{prod}} = 1
\end{cases}
$$

The control of an advanced control strategy is only allowed, if the algorithm permission is True. If \(T^{\mathrm{mid}}_{\mathrm{BS}}\) leaves the admissible range \(T^{\mathrm{mid,limit}}_{\mathrm{BS}}\), the controller loses control permission and the fallback logic is activated:

$$
T^{\mathrm{mid,limit}}_{\mathrm{BS}} =
\begin{cases}
[40\,^\circ\mathrm{C}, 85\,^\circ\mathrm{C}], & b^{\mathrm{prod}} = 0 \\
[45\,^\circ\mathrm{C}, 85\,^\circ\mathrm{C}], & b^{\mathrm{prod}} = 1
\end{cases}
$$

The CHP units should exceed a mean runtime of 3 hours per start to limit cycling. Both CHP units operate between 50% and 100% of nominal power and require \(T^{\mathrm{return}} \leq 65\,^\circ\mathrm{C}\). The CB feed temperature is limited to \(82\,^\circ\mathrm{C}\). VSI pumps PU305 and PU306 operate between 34% and 100%, while CHP pumps PU312 and PU322 operate between 50% and 100%.

## Simulation and Real-World Environment

The simulation environment is used for controller development, training, and reproducible evaluation. Real-world data is used as scenario input for thermal loads, electrical demand outside the HNHT, tariffs, emissions, ambient temperature, and production mode.

The real-world environment uses the same internal HNHT state representation and maps it to building automation variables via OPC UA. This keeps the simulation and real-world interfaces aligned for sim-to-real transfer.

State-variable configurations are stored beside their experiment entry points under `experiments/`.

### Data Conventions

- Electrical and thermal powers are in kW.
- Energies are evaluated in kWh using the experiment sampling time \(\Delta t\).
- Electrical consumption is positive; electrical generation is negative for net power signals.
- Costs are positive for expenses and negative for remuneration.

## Code Structure

- `experiments/`: controller experiments, their configs, and their state-variable interfaces.
- `evaluation/`: shared episode evaluation and plotting tools.
- `environment/`: simulation and live HNHT environments and FMU parameters.
- `hnht_utils/evaluation.py`: KPI calculation for completed episodes.
- `controller/`: rule-based, MPC, MBC, and supporting controllers.
- `experiments/mpc/model/`: linear HNHT model used by MPC.
- `market_based_system/`: market-based control components.
- `data/`: system metadata and scenario data utilities.
