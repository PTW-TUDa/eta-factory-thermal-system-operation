from __future__ import annotations

from pathlib import Path

from eta_factory_thermal_system_operation.common.live_experiment_watchdog import (
    DEFAULT_CONFIG_PATH,
    PERMISSION_NODE_IDS,
    PermissionWatchdog,
    WatchdogSettings,
    settings_from_toml,
)


def test_default_config_is_next_to_watchdog_module() -> None:
    assert DEFAULT_CONFIG_PATH.parent.name == "common"
    assert DEFAULT_CONFIG_PATH.name == "live_experiment_watchdog.toml"


def _settings() -> WatchdogSettings:
    return WatchdogSettings(
        opcua_url="opc.tcp://watchdog.example:4840",
        poll_interval_seconds=5,
        opcua_username=None,
        opcua_password=None,
        smtp_host="smtp.example",
        smtp_port=587,
        smtp_username=None,
        smtp_password=None,
        sender="watchdog@example",
        recipients=("recipient@example",),
        subject_prefix="EFTSO watchdog",
    )


def test_permission_loss_alerts_once_after_experiment_became_active() -> None:
    alerts: list[tuple[str, str]] = []
    watchdog = PermissionWatchdog(_settings(), send_email=lambda subject, body: alerts.append((subject, body)))

    assert not watchdog.process_permissions([False, False])
    assert not watchdog.process_permissions([True, True])
    assert watchdog.process_permissions([True, False])
    assert not watchdog.process_permissions([True, False])

    assert len(alerts) == 1
    assert PERMISSION_NODE_IDS[1] in alerts[0][1]


def test_permission_recovery_arms_a_new_alert() -> None:
    alerts: list[tuple[str, str]] = []
    watchdog = PermissionWatchdog(_settings(), send_email=lambda subject, body: alerts.append((subject, body)))

    watchdog.process_permissions([True, True])
    watchdog.process_permissions([False, True])
    watchdog.process_permissions([True, True])
    watchdog.process_permissions([False, False])

    assert len(alerts) == 2


def test_settings_are_loaded_from_toml(tmp_path: Path) -> None:
    config_path = tmp_path / "watchdog.toml"
    config_path.write_text(
        """[opcua]
url = "opc.tcp://watchdog.example:4840"

[watchdog]
poll_interval_seconds = 2.5
subject_prefix = "EFTSO alert"

[smtp]
host = "smtp.example"
sender = "watchdog@example"
recipients = ["recipient@example"]
""",
        encoding="utf-8",
    )

    settings = settings_from_toml(config_path)

    assert settings.opcua_url == "opc.tcp://watchdog.example:4840"
    assert settings.poll_interval_seconds == 2.5
    assert settings.smtp_port == 587
    assert settings.subject_prefix == "EFTSO alert"
