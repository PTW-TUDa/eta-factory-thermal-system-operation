"""Independently monitor a live experiment through OPC UA permissions.

The watchdog is deliberately separate from an experiment process.  It only
reads configured permission nodes and sends one email when a previously active
experiment loses any permission.
"""

from __future__ import annotations

import argparse
import logging
import smtplib
import ssl
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import tomllib
from asyncua.sync import Client

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path(__file__).with_suffix(".toml")


@dataclass(frozen=True)
class WatchdogSettings:
    """Connection, polling, and email settings for a live experiment watchdog."""

    opcua_url: str
    permission_node_ids: tuple[str, ...]
    poll_interval_seconds: float
    opcua_username: str | None
    opcua_password: str | None
    smtp_host: str
    smtp_port: int
    smtp_username: str | None
    smtp_password: str | None
    sender: str
    recipients: tuple[str, ...]
    subject_prefix: str

    def __post_init__(self) -> None:
        if not self.permission_node_ids or not all(
            isinstance(node_id, str) and node_id.strip() for node_id in self.permission_node_ids
        ):
            raise ValueError("watchdog.permission_node_ids must contain non-empty node IDs.")


class PermissionWatchdog:
    """Alert once when a running experiment loses any configured permission."""

    def __init__(
        self,
        settings: WatchdogSettings,
        *,
        send_email: Callable[[str, str], None],
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings
        self._send_email = send_email
        self._sleep = sleep
        self._was_healthy = False
        self._alert_sent = False

    def process_permissions(self, permissions: Sequence[object]) -> bool:
        """Process one read and return whether an alert was sent.

        Alerting begins only after all permissions have been true. This lets
        the watchdog start before an experiment without treating its idle
        state as a failure.
        """
        if len(permissions) != len(self.settings.permission_node_ids):
            raise ValueError("Expected one permission value per configured node.")

        healthy = all(bool(permission) for permission in permissions)
        if healthy:
            self._was_healthy = True
            self._alert_sent = False
            return False

        if not self._was_healthy or self._alert_sent:
            return False

        inactive_nodes = [
            node_id
            for node_id, permission in zip(self.settings.permission_node_ids, permissions, strict=True)
            if not bool(permission)
        ]
        message = (
            "A live EFTSO experiment previously indicated as active lost algorithm permission.\n\n"
            f"OPC UA endpoint: {self.settings.opcua_url}\n"
            f"Inactive permission node(s): {', '.join(inactive_nodes)}\n"
            f"Observed values: {list(permissions)!r}"
        )
        self._send_email(f"{self.settings.subject_prefix}: experiment permission lost", message)
        self._alert_sent = True
        return True

    def run_forever(self) -> None:
        """Poll the configured read-only OPC UA nodes and email on a permission loss."""
        while True:
            try:
                client = Client(url=self.settings.opcua_url)
                if self.settings.opcua_username:
                    if not self.settings.opcua_password:
                        raise ValueError("opcua.password is required when opcua.username is configured.")
                    client.set_user(self.settings.opcua_username)
                    client.set_password(self.settings.opcua_password)
                with client:
                    nodes = [client.get_node(node_id) for node_id in self.settings.permission_node_ids]
                    logger.info("Connected to OPC UA endpoint %s.", self.settings.opcua_url)
                    while True:
                        self.process_permissions([node.read_value() for node in nodes])
                        self._sleep(self.settings.poll_interval_seconds)
            except KeyboardInterrupt:
                raise
            except Exception:
                logger.exception(
                    "OPC UA watchdog read failed; reconnecting after %.1f seconds.",
                    self.settings.poll_interval_seconds,
                )
                self._sleep(self.settings.poll_interval_seconds)


def send_smtp_email(settings: WatchdogSettings, subject: str, body: str) -> None:
    """Send an alert using STARTTLS without storing credentials in the repository."""
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.sender
    message["To"] = ", ".join(settings.recipients)
    message.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            if not settings.smtp_password:
                raise ValueError("smtp.password is required when smtp.username is configured.")
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


def _section(config: dict[str, Any], name: str) -> dict[str, Any]:
    section = config.get(name)
    if not isinstance(section, dict):
        raise ValueError(f"TOML section [{name}] must be present.")
    return section


def _required_string(section: dict[str, Any], key: str, section_name: str) -> str:
    value = section.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{section_name}.{key} must be a non-empty string.")
    return value


def _optional_string(section: dict[str, Any], key: str, section_name: str) -> str | None:
    value = section.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{section_name}.{key} must be a string when configured.")
    return value


def settings_from_toml(config_path: Path) -> WatchdogSettings:
    """Load deployment-specific settings from a TOML configuration file."""
    with config_path.open("rb") as config_file:
        config = tomllib.load(config_file)

    opcua = _section(config, "opcua")
    watchdog = _section(config, "watchdog")
    smtp = _section(config, "smtp")
    permission_node_ids = watchdog.get("permission_node_ids")
    if not isinstance(permission_node_ids, list):
        raise ValueError("watchdog.permission_node_ids must be a non-empty list of node IDs.")
    poll_interval_seconds = watchdog.get("poll_interval_seconds", 5)
    if isinstance(poll_interval_seconds, bool) or not isinstance(poll_interval_seconds, (int, float)):
        raise ValueError("watchdog.poll_interval_seconds must be a number.")
    if poll_interval_seconds <= 0:
        raise ValueError("watchdog.poll_interval_seconds must be greater than zero.")

    smtp_port = smtp.get("port", 587)
    if isinstance(smtp_port, bool) or not isinstance(smtp_port, int) or not 0 < smtp_port <= 65535:
        raise ValueError("smtp.port must be an integer from 1 through 65535.")

    recipients = smtp.get("recipients")
    if (
        not isinstance(recipients, list)
        or not recipients
        or not all(isinstance(item, str) and item.strip() for item in recipients)
    ):
        raise ValueError("smtp.recipients must be a non-empty list of email addresses.")

    return WatchdogSettings(
        opcua_url=_required_string(opcua, "url", "opcua"),
        permission_node_ids=tuple(permission_node_ids),
        poll_interval_seconds=float(poll_interval_seconds),
        opcua_username=_optional_string(opcua, "username", "opcua"),
        opcua_password=_optional_string(opcua, "password", "opcua"),
        smtp_host=_required_string(smtp, "host", "smtp"),
        smtp_port=smtp_port,
        smtp_username=_optional_string(smtp, "username", "smtp"),
        smtp_password=_optional_string(smtp, "password", "smtp"),
        sender=_required_string(smtp, "sender", "smtp"),
        recipients=tuple(recipients),
        subject_prefix=str(watchdog.get("subject_prefix", "EFTSO watchdog")),
    )


def main(*, default_config_path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Run the standalone watchdog configured through a TOML file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=default_config_path)
    parser.add_argument("--log-level", default="INFO", choices=("DEBUG", "INFO", "WARNING", "ERROR"))
    args = parser.parse_args()
    logging.basicConfig(level=args.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if not args.config.is_file():
        example_path = default_config_path.with_suffix(".toml.example")
        parser.error(f"Watchdog config not found: {args.config}. Create it from {example_path}.")
    settings = settings_from_toml(args.config)
    watchdog = PermissionWatchdog(settings, send_email=lambda subject, body: send_smtp_email(settings, subject, body))
    watchdog.run_forever()


if __name__ == "__main__":
    main()
