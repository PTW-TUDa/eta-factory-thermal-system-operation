# Simulation model

The simulation environments are modeled in Modelica using the ThermalSystemsControlLibrary (TSCL) <a href="#ref-1">[1]</a>. The library provides standardized modeling of industrial energy systems, integrating physical system models with a generic data model for control modeling for both supervisory and local control. The models are exported through the Functional Mock-up Interface (FMI).

The Modelica package is available in `eta_factory_thermal_system_operation/simulation_models/ETAFactoryThemalSupplySystems`. To open the model in Dymola, clone the [ThermalSystemsControlLib](https://doi.org/10.5281/zenodo.19823023) and adjust `eta_factory_thermal_system_operation/simulation_models/Dymola_setup.mos` according to your local system paths.

The model to export as an FMU is `ETAFactoryThemalSupplySystems.ETA_HNHT_Producers_Only`. The exported FMU used by the simulation environment is stored as `eta_factory_thermal_system_operation/eta_hnht_only/environment/eta_hnht_only.fmu`. Additional information can be found in the Modelica model documentation.


## References

- <a id="ref-1"></a> **[1]** *ThermalSystemsControlLibrary: A Modelica Library for Developing Control Strategies of Industrial Energy Systems.* Fabian Borst, Michael Georg Frank, Lukas Theisinger, and Matthias Weigold, 2023. DOI: [10.3384/ecp204209](https://doi.org/10.3384/ecp204209).
