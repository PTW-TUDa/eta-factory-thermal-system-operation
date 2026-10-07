# FMU Parameter Identification

A simulation model simplifies the physical system. Differences in parameters, unmodeled behavior, discretization, and input data can produce a simulation-to-real gap in temperatures or power. Parameter identification adjusts selected FMU parameters against measured trajectories to reduce that gap. The workflow builds on Ranzau's work <a href="#ref-1">[1]</a> and uses SciPy's `curve_fit` <a href="#ref-2">[2]</a> for bounded nonlinear least squares.

## Inputs and mappings

The reusable `FMUParameterIdentification` class lives in `utils/fmu_parameter_identification/fmu_parameter_identification.py`. It accepts an FMU, a scenario CSV or pandas DataFrame, and optionally a separate results CSV or DataFrame containing measured targets. Scenario columns are mapped to FMU inputs with `scenario_to_fmu_inputs`; one scenario column can feed multiple FMU inputs. `fmu_output_to_scenario_target` pairs each simulated output with its measurement column. The class checks that selected parameters and mapped inputs exist in the FMU model description before fitting.

Fixed initial states, such as buffer and VSI storage temperatures, come from the first selected scenario row through `model_parameters`. The mapping can apply an offset and multiplier for unit conversion. Optional `csv_scaling_factors` scale input columns. `start_csv_index`, `step_size`, and `episode_duration` select the data window and simulation resolution.

## Fitting and validation

The caller supplies the parameters to fit, an initial guess, and lower and upper bounds in `variances`. For each trial parameter vector, the class instantiates the FMI 2.0 co-simulation FMU, sets fixed initial values and trial parameters, and steps through the scenario inputs. It collects each requested output at every time step. Outputs and measured targets are stacked by output before they are passed to `curve_fit`, allowing several target trajectories to contribute to the same fit. A failed FMU step returns a large penalty to the optimizer.

The fit stores the identified parameters, overall and per-output RMSE before and after fitting, and source settings in `results_<run_name>.json`. The optimizer's covariance estimate is available as `pcov` on the class instance. Optional plots compare simulated and measured trajectories. When `sim2real_cvrmse_groups` are configured and the relevant columns are available, the results also include grouped CVRMSE and relative energy error before and after fitting. `simulate_single_episode()` evaluates a supplied parameter set without fitting it; the HNHT example uses this to compare baseline and identified parameters on a separate validation period.

The HNHT configuration is in `eta_hnht_only/experiments/fmu_parameter_identification/identify.py`. It defines parameter bounds, scenario and FMU variable mappings, output groups, and separate identification and validation runs. Its current identification run uses a 60-second step and a two-day window; the validation run uses a separate one-day window. Both require the configured experiment data files.

## References

- <a id="ref-1"></a> **[1]** *Anwendung von Deep Reinforcement Learning zur Betriebsoptimierung industrieller Energieversorgungssysteme.* Heiko Ranzau, 2025. DOI: [10.26083/tuprints-00030077](https://doi.org/10.26083/tuprints-00030077).
- <a id="ref-2"></a> **[2]** *SciPy 1.0: Fundamental Algorithms for Scientific Computing in Python.* Pauli Virtanen, Ralf Gommers, Travis E. Oliphant, Matt Haberland, Tyler Reddy, David Cournapeau, et al., 2020. DOI: [10.1038/s41592-019-0686-2](https://doi.org/10.1038/s41592-019-0686-2).
