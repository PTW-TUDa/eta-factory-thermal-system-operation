import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.linear_model.utils.utils import (
    aggregate_to_variable_time_grid,
)


def test_aggregate_to_variable_time_grid_uses_forward_interval_means():
    timestep_seconds = 300
    ts_data = pd.DataFrame({"value": range(7)}, index=range(0, 7 * timestep_seconds, timestep_seconds))

    result = aggregate_to_variable_time_grid(ts_data, [0, 600, 1500, 1800], timestep_seconds)

    assert result.index.tolist() == [0, 600, 1500, 1800]
    assert result["value"].tolist() == [0.5, 3.0, 5.0, 6.0]
