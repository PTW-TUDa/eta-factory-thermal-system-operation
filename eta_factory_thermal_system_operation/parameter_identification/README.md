# Parameter Identification

The process of modeling a physical system always necessitates simplifications at some point as it is almost impossible or at least inefficient to reproduce the system's behavior in every detail. This however leads to the so-called Sim2Real gap: the discrepancy between a simulation and real-world system, e.g. for temperature or power consumption curves. There can be various reasons for a Sim2Real gap such as: unmodeled phenomena, uncertainties in physical parameters, discretization errors, scenario uncertainties, programming errors, etc.

Therefore, a possible and powerful tool to reduce the Sim2Real gap is the approach of **Parameter Identification (PI)**, sometimes also referred to as System Identification.

## Implementation

The PI implementation presented here is based on the work of Ranzau [1] and utilizes the curve_fit function from the SciPy library [2]. This function uses non-linear least squares to fit any function f to given data. We extend the implementation of Ranzau [1] by defining a generic class *FMUParameterIdentification* for the PI. We also add the functionality of multiple target functions.


## References

[1] Ranzau H. Anwendung von Deep Reinforcement Learning zur Betriebsoptimierung industrieller Energieversorgungssysteme. Darmstadt; 2025.

[2] Virtanen P, Gommers R, Oliphant T, Haberland M, Reddy T, Cournapeau D et al. SciPy 1.0: fundamental algorithms for scientific computing in Python. Nature methods 2020;17(3):261–72.
