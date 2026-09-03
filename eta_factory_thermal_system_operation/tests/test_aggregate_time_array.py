import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.linear_model.utils.utils import (
    aggregate_to_variable_time_grid,
)


def test_aggregate_to_variable_time_grid_uses_means_between_target_times():
    minute_index = range(0, 31 * 60, 60)
    ts_data = pd.DataFrame({"value": range(31)}, index=minute_index)

    result = aggregate_to_variable_time_grid(ts_data, [0, 5 * 60, 15 * 60, 30 * 60])

    assert result.index.tolist() == [0, 300, 900, 1800]
    assert result["value"].tolist() == [0.0, 3.0, 10.5, 23.0]
