# HNHT only

The HNHT use case benchmarks control strategies for the ETA Research Factory's high-temperature heating network in simulation and real-world operation.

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

## Experiment layout

Controller experiments are grouped by family under `eta_hnht_only/experiments/`.
Each family keeps its run settings and state-variable interface together, so a
simulation or real-world experiment uses the configuration for that controller.

For comparisons in simulation, select a shared
[evaluation scenario](evaluation-scenarios.md): `single_14_day` provides one
fixed 14-day run, while `randomized_7_day` samples 32 seven-day episodes with
measured storage temperatures and varied FMU parameters. The
[HNHT metrics](metrics.md) page defines the reported performance measures.
Results are collected and plotted by the shared evaluation workflow.

Real-world experiments use separate live configurations and require confirmed
system access and safety conditions. See
[Real-World Experiments](../live.md) before starting one.

### Data conventions

- Electrical and thermal powers are in kW.
- Energies are evaluated in kWh using the experiment sampling time \(\Delta t\).
- Electrical consumption is positive; electrical generation is negative for net power signals.
- Costs are positive for expenses and negative for remuneration.
