from __future__ import annotations

from contextlib import nullcontext

import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.data_sources.real_world import (
    aggregate_eneffco_data,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils import eneffco_connector


def _signal(identifier: str) -> aggregate_eneffco_data.EneffcoSignal:
    return aggregate_eneffco_data.EneffcoSignal(
        eneffco_id=identifier,
        output_name=f"output_{identifier}",
        dtype="float",
        valid_min=None,
        valid_max=None,
        max_change_per_minute=None,
        required_for="observation",
        note="",
        unit="kW",
    )


def test_aggregate_forwards_optional_chunks_to_connector(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_get_eneffco_data(**kwargs: object) -> pd.DataFrame:
        calls.append(kwargs)
        datapoints = kwargs["datapoints"]
        assert isinstance(datapoints, list)
        return pd.DataFrame(
            {identifier: [float(ord(identifier[-1]))] for identifier in datapoints},
            index=pd.DatetimeIndex(["2024-01-01"]),
        )

    monkeypatch.setattr(aggregate_eneffco_data, "get_eneffco_data", fake_get_eneffco_data)

    result = aggregate_eneffco_data.aggregate_eneffco_data(
        signals=[_signal("id_a"), _signal("id_b"), _signal("id_c")],
        from_time="2024-01-01 00:00:00",
        to_time="2024-01-03 00:00:00",
        interval_seconds=60,
        signal_batch_size=2,
        time_chunk_days=1,
        username="user",
        password="secret",
    )

    assert len(calls) == 1
    assert calls[0]["datapoints"] == ["id_a", "id_b", "id_c"]
    assert calls[0]["username"] == "user"
    assert calls[0]["password"] == "secret"
    assert calls[0]["use_cache"] is False
    assert calls[0]["signal_batch_size"] == 2
    assert calls[0]["time_chunk_days"] == 1
    assert result.columns.tolist() == ["output_id_a", "output_id_b", "output_id_c"]


@pytest.mark.parametrize(
    ("signal_batch_size", "time_chunk_days", "message"),
    [(0, 7, "signal_batch_size"), (8, 0, "time_chunk_days")],
)
def test_connector_rejects_invalid_chunk_sizes(
    signal_batch_size: int,
    time_chunk_days: int,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        eneffco_connector.get_eneffco_data(
            ["id_a"],
            "2024-01-01",
            "2024-01-02",
            signal_batch_size=signal_batch_size,
            time_chunk_days=time_chunk_days,
            username="user",
            password="secret",
        )


def test_connector_can_bypass_cache_and_primes_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []
    expected = pd.DataFrame({"id_a": [1.0]}, index=pd.DatetimeIndex(["2024-01-01"]))

    class FakeSession:
        def cache_disabled(self) -> nullcontext[None]:
            events.append("cache_disabled")
            return nullcontext()

    class FakeConnection:
        _session = FakeSession()

        def id_from_code(self, identifier: str) -> int:
            events.append(f"metadata:{identifier}")
            return 1

        def read_series(self, *args: object, **kwargs: object) -> pd.DataFrame:
            events.append("read_series")
            return expected

    monkeypatch.setattr(
        eneffco_connector.EneffcoConnection,
        "from_ids",
        lambda *args, **kwargs: FakeConnection(),
    )

    result = eneffco_connector.get_eneffco_data(
        ["id_a"],
        "2024-01-01",
        "2024-01-02",
        username="user",
        password="secret",
        use_cache=False,
    )

    pd.testing.assert_frame_equal(result, expected)
    assert events == ["cache_disabled", "metadata:id_a", "read_series"]


def test_connector_batches_signals_and_time_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[list[str], pd.Timestamp, pd.Timestamp]] = []

    class FakeSession:
        def cache_disabled(self) -> nullcontext[None]:
            return nullcontext()

    class FakeConnection:
        _session = FakeSession()

        def __init__(self, identifiers: list[str]) -> None:
            self.identifiers = identifiers

        def id_from_code(self, identifier: str) -> int:
            return 1

        def read_series(self, start: pd.Timestamp, end: pd.Timestamp, **kwargs: object) -> pd.DataFrame:
            calls.append((self.identifiers, pd.Timestamp(start), pd.Timestamp(end)))
            return pd.DataFrame(
                {identifier: [1.0, 1.0] for identifier in self.identifiers},
                index=pd.DatetimeIndex([start, end]),
            )

    monkeypatch.setattr(
        eneffco_connector.EneffcoConnection,
        "from_ids",
        lambda identifiers, **kwargs: FakeConnection(identifiers),
    )

    result = eneffco_connector.get_eneffco_data(
        ["id_a", "id_b", "id_c"],
        "2024-01-01",
        "2024-01-03",
        username="user",
        password="secret",
        use_cache=False,
        signal_batch_size=2,
        time_chunk_days=1,
    )

    assert [(identifiers, start, end) for identifiers, start, end in calls] == [
        (["id_a", "id_b"], pd.Timestamp("2024-01-01"), pd.Timestamp("2024-01-02")),
        (["id_c"], pd.Timestamp("2024-01-01"), pd.Timestamp("2024-01-02")),
        (["id_a", "id_b"], pd.Timestamp("2024-01-02"), pd.Timestamp("2024-01-03")),
        (["id_c"], pd.Timestamp("2024-01-02"), pd.Timestamp("2024-01-03")),
    ]
    assert result.columns.tolist() == ["id_a", "id_b", "id_c"]
    assert result.index.tolist() == list(pd.date_range("2024-01-01", "2024-01-03", freq="D"))
    assert not result.index.has_duplicates
