from __future__ import annotations

import pytest
from eta_ctrl.envs import LiveEnv

from eta_factory_thermal_system_operation.eta_hnht_only.environment.eta_hnht_only_live import (
    HeatingNetworkHighTemperatureLive,
)
from eta_factory_thermal_system_operation.utils.live_utils.live_safety import (
    LiveSystemNotAuthorizedError,
    live_system_confirmation,
    verify_live_system_confirmation,
)


def test_live_system_confirmation_authorizes_only_its_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("_ETA_FACTORY_LIVE_SYSTEM_AUTHORIZED", raising=False)

    with live_system_confirmation(input_fn=lambda _prompt: "LIVE"):
        verify_live_system_confirmation()

    with pytest.raises(LiveSystemNotAuthorizedError, match="not authorized"):
        verify_live_system_confirmation()


@pytest.mark.parametrize("confirmation", ["", "live", "yes", "LIVE "])
def test_live_system_confirmation_rejects_any_other_phrase(confirmation: str) -> None:
    with (
        pytest.raises(LiveSystemNotAuthorizedError, match="was not confirmed"),
        live_system_confirmation(input_fn=lambda _prompt: confirmation),
    ):
        pytest.fail("A rejected confirmation must not enter the live-system scope.")


def test_live_system_confirmation_rejects_missing_console_input() -> None:
    def raise_eof(_prompt: str) -> str:
        raise EOFError

    with (
        pytest.raises(LiveSystemNotAuthorizedError, match="no console input"),
        live_system_confirmation(input_fn=raise_eof),
    ):
        pytest.fail("Missing console input must not enter the live-system scope.")


def test_live_environment_checks_confirmation_before_parent_initialization(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("_ETA_FACTORY_LIVE_SYSTEM_AUTHORIZED", raising=False)
    parent_initialized = False

    def record_parent_initialization(*_args, **_kwargs) -> None:
        nonlocal parent_initialized
        parent_initialized = True

    monkeypatch.setattr(LiveEnv, "__init__", record_parent_initialization)

    with pytest.raises(LiveSystemNotAuthorizedError, match="not authorized"):
        HeatingNetworkHighTemperatureLive(
            env_id=1,
            run_info=None,  # type: ignore[arg-type]
            episode_duration=60,
            sampling_time=60,
            action_space_map="AutomaticActionMap",
            state_config=None,  # type: ignore[arg-type]
            config_name="unused",
            scenario_time_begin="2026-01-01 00:00",
            reward_settings={},
        )

    assert not parent_initialized
