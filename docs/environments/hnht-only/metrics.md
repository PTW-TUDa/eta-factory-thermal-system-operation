# HNHT evaluation metrics

The evaluation uses strategy-independent KPIs for comparing different controllers. The evlauation metrics are implemented in the *EpisodeEvaluator* class.

### Energy Efficiency

The overall energy efficiency \(\eta\) relates useful HNHT output consisting of thermal energy and electrical energy.
$$
\eta =
\frac{\sum_{p \in \mathcal{P}} E^{\mathrm{th}}_{p} + E^{\mathrm{el,out}}}
{E^{\mathrm{gas}} + E^{\mathrm{el,in}}}
$$

The implementation also considers \(E^{\mathrm{th}}_{\mathrm{stored}}\) implicitly as we assume all thermal energy produced as useful. This is useful for interpreting episodes with different initial or final storage temperatures, but the paper KPI above uses produced thermal energy in the numerator.

### Operating Costs

Specific thermal energy costs \(C^{\mathrm{th}}\) normalize total operating costs by the thermal energy produced in the HNHT.

$$
C^{\mathrm{th}} = \sum_{t \in \mathcal{T}}\frac{C^{\mathrm{el}}_{t} + C^{\mathrm{gas}}_{t} + C^{\mathrm{maint}}_{t}}{\sum_{p \in \mathcal{P}} E_{p,t}^{\mathrm{th}}}
$$

Electricity-related costs include grid purchase, CHP feed-in remuneration, and CHP self-consumption remuneration:

$$
C^{\mathrm{el}}_{t} = C^{\mathrm{el,net}}_{t} + C^{\mathrm{el,feed\text{-}in}}_{t} + C^{\mathrm{el,self}}_{t}
$$

Gas costs use the gas tariff time series and measured gas energy. Maintenance costs are calculated from the CHP operating time and the maintenance price per operating hour.

Cost and CO2 per thermal kWh are unavailable when total thermal production is at
or below `1e-6 kWh` (default value).

### Security of Supply

The HNHT target temperature is defined for the upper buffer storage sensor and depends on the production mode.Only undersupply is penalized. The KPI is therefore a one-sided RMSE of the negative deviation from the target temperature:

$$
\mathrm{RMSE}^{\mathrm{temp}} =
\sqrt{\frac{1}{|\mathcal{T}|} \sum_{t \in \mathcal{T}}
\left(\min\left(0, T^{\mathrm{up}}_{\mathrm{BS},t} - T^{\mathrm{up,target}}_{\mathrm{BS},t}\right)\right)^2}
$$

The relative downtime \(f^{\mathrm{downtime}}\) measures how long the fallback condition is active because the safety-critical middle buffer temperature leaves its admissible range:

$$
f^{\mathrm{downtime}} =
\frac{\sum_{t\in\mathcal{T}}\mathbb{1}_{\{ t \mid T^{\mathrm{mid}}_{\mathrm{BS},t} \notin T^{\mathrm{mid,limit}}_{\mathrm{BS},t}\}}}
{|\mathcal{T}|}
$$

### System Wear

The CHP units should exceed a mean runtime of 3 hours per start. The benchmark reports each CHP runtime and the mean value over both CHP units, considering only fully observed operating periods within the episode.

$$
\bar{r}_{\mathrm{CHP}} =
\frac{1}{|\mathcal{P}_{\mathrm{CHP}}|}
\sum_{p \in \mathcal{P}_{\mathrm{CHP}}}
\frac{\Delta t \sum_{t \in \mathcal{T}} b^{\mathrm{state}}_{p,t}}
{n^{\mathrm{starts}}_{p}},
\quad
\mathcal{P}_{\mathrm{CHP}} = \{\mathrm{CHP1}, \mathrm{CHP2}\}
$$

Runtime violations are counted for completed on-periods that are shorter than the required minimum runtime.

### Emissions

Specific emissions \(I^{\mathrm{th}}\) are calculated per unit of thermal energy produced:

$$
I^{\mathrm{th}} = \sum_{t \in \mathcal{T}}\frac{\left( E^{\mathrm{el}}_t\, e^{\mathrm{el}}_t + E^{\mathrm{gas}}_t\, e^{\mathrm{gas}} \right)}{\sum_{p \in \mathcal{P}} E^{\mathrm{th}}_{p,t}}
$$

The electricity emission factor \(e^{\mathrm{el}}_t\) is time-dependent. The gas emission factor \(e^{\mathrm{gas}}\) is constant in the scenario data.


### Unavailable metrics

When the calculation of a metric is not possible (e.g. for costs per thermal energy or minimum CHP runtime) calculations return `NaN` and JSON files store `null`. Historical `-1` sentinels remain supported when aggregating old results.
