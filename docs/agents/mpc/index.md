# MPC utilities

Reusable Pyomo components, `BaseSystem`, and time-grid helpers live here. HNHT model assembly
is in `eta_hnht_only/experiments/mpc/model`. The model descriptions below document the existing
thermal components. This extraction preserves HNHT interface names, Gurobi settings, and equations;
further generalization is tracked in the parent utilities README.

## Model of the HNHT

The model of the HNHT of the ETA Research Factory consists of models of converters and storages put together in a singular system model. The components modeled in this folder are

the thermal energy producers of the HNHT,
- combined heat and power plants **CHP<sub>1</sub>** and **CHP<sub>2</sub>**
- condesing boiler **CB**

the thermal storages of the HNHT,
- vakuum superisolated storage **VSI**
- buffer storage **BS**

and the thermal energy consumers
- central machine heating **CMH**
- static heating **StH**
- heat exchanger **HEX**

### 1.1. Model of the combined heat and power plants
The thermical power of the CHP is modeled by using linear regression:
$$
    \dot{Q}_{\text{CHP},th}(t) = \dot{Q}^{\text{slope}}_{\text{CHP},th}u_{\text{CHP}}(t) + \dot{Q}^{\text{intercept}}_{\text{CHP},th}b^z_{\text{CHP}}(t).
$$
The electricla power of the CHP is modeled with the help of the linear proportionality with the maximum power output:
$$
    P_{\text{CHP},el}(t) = P^{max}_{\text{CHP},el}u_{\text{CHP}}(t).
$$

### 1.2. Model condensing boiler
The thermical power of the CB is as well modeled by using the maximum power:
$$
    0.1\dot{Q}^{max}_{\text{CB},th}b^z(t) \leq \dot{Q}_{\text{CB},th}(t) \leq \dot{Q}^{max}_{\text{CB},th}b^z(t).
$$

### 1.3. Model storage
The thermical storages are presented as mixed-storage models (1R1C-models) which use only one level of temperature for the whole tank:
$$
    -\dot{Q}_{\text{VSI},th}(t) = m_{\text{VSI}}c_p\frac{T_{\text{VSI}}(t+\Delta t) - T_{\text{VSI}}(t)}{\Delta t} -  UA\big(T_\text{env}(t) - T_{\text{VSI}}(t)\big).
$$
