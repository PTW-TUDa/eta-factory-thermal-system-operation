from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from eta_factory_thermal_system_operation.eta_hnht_only.monitoring.live_experiment_watchdog import (
    DEFAULT_CONFIG_PATH as HNHT_CONFIG_PATH,
)
from eta_factory_thermal_system_operation.utils.live_utils import live_experiment_watchdog as watchdog_module
from eta_factory_thermal_system_operation.utils.live_utils.live_experiment_watchdog import (
    DEFAULT_CONFIG_PATH,
    PermissionWatchdog,
    WatchdogSettings,
    settings_from_toml,
)


def test_default_config_is_next_to_watchdog_module() -> None:
    assert DEFAULT_CONFIG_PATH.parent.name == "live_utils"
    assert DEFAULT_CONFIG_PATH.name == "live_experiment_watchdog.toml"


def _settings() -> WatchdogSettings:
    return WatchdogSettings(
        opcua_url="opc.tcp://watchdog.example:4840",
        permission_node_ids=("ns=2;s=System.permission1", "ns=2;s=System.permission2"),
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
    assert _settings().permission_node_ids[1] in alerts[0][1]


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
permission_node_ids = ["ns=2;s=System.permission"]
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
    assert settings.permission_node_ids == ("ns=2;s=System.permission",)


@pytest.mark.parametrize("node_count", [1, 3])
def test_configurable_permission_count(node_count: int) -> None:
    alerts = []
    settings = replace(_settings(), permission_node_ids=tuple(f"ns=2;s=permission{i}" for i in range(node_count)))
    watchdog = PermissionWatchdog(settings, send_email=lambda subject, body: alerts.append(body))
    assert not watchdog.process_permissions([False] * node_count)
    assert not watchdog.process_permissions([True] * node_count)
    assert watchdog.process_permissions([False] + [True] * (node_count - 1))
    assert settings.permission_node_ids[0] in alerts[0]
    with pytest.raises(ValueError, match="one permission value"):
        watchdog.process_permissions([True] * (node_count + 1))


@pytest.mark.parametrize("nodes", [(), ("",), ("  ",)])
def test_invalid_permission_nodes_are_rejected(nodes: tuple[str, ...]) -> None:
    with pytest.raises(ValueError, match="non-empty node IDs"):
        replace(_settings(), permission_node_ids=nodes)


def test_hnht_example_preserves_permission_nodes() -> None:
    settings = settings_from_toml(HNHT_CONFIG_PATH.with_suffix(".toml.example"))
    assert settings.permission_node_ids == (
        "ns=4;s=MAIN.HNHT.CHP1System.control.bAlgorithmModeActivated",
        "ns=4;s=MAIN.HNHT.CondensingBoilerSystem.control.bAlgorithmModeActivated",
    )


@pytest.mark.parametrize("node_value", ["[]", '[""]', '"not-a-list"'])
def test_invalid_node_configuration_is_rejected(tmp_path: Path, node_value: str) -> None:
    config = DEFAULT_CONFIG_PATH.with_suffix(".toml.example").read_text(encoding="utf-8")
    config = config.replace('["ns=2;s=ExampleSystem.control.bAlgorithmModeActivated"]', node_value)
    path = tmp_path / "invalid.toml"
    path.write_text(config, encoding="utf-8")
    with pytest.raises(ValueError, match="permission_node_ids"):
        settings_from_toml(path)


def test_polling_reads_configured_nodes_and_reconnects(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = replace(_settings(), permission_node_ids=("ns=3;s=Custom.permission",))
    client = MagicMock()
    client.__enter__.return_value = client
    client.get_node.return_value.read_value.side_effect = [True, OSError("connection lost"), False]
    factory = MagicMock(return_value=client)
    monkeypatch.setattr(watchdog_module, "Client", factory)
    sleeps = MagicMock(side_effect=[None, None, KeyboardInterrupt])
    alerts = []
    watchdog = PermissionWatchdog(settings, send_email=lambda subject, body: alerts.append(body), sleep=sleeps)

    with pytest.raises(KeyboardInterrupt):
        watchdog.run_forever()

    assert factory.call_count == 2
    assert client.get_node.call_count == 2
    client.get_node.assert_called_with(settings.permission_node_ids[0])
    assert len(alerts) == 1
    assert settings.permission_node_ids[0] in alerts[0]
