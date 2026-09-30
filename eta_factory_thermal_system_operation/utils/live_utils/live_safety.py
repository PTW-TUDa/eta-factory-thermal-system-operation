from __future__ import annotations

import os
from collections.abc import Callable, Generator
from contextlib import contextmanager

LIVE_SYSTEM_CONFIRMATION_PHRASE = "LIVE"

_LIVE_SYSTEM_AUTHORIZATION_ENV = "_ETA_FACTORY_LIVE_SYSTEM_AUTHORIZED"
_LIVE_SYSTEM_AUTHORIZATION_VALUE = "confirmed"
_CONFIRMATION_PROMPT = (
    "WARNING: This experiment can read from, and more critically, write to, the real ETA Research Factory system.\n"
    "Confirm that real-system access and safety conditions are available.\n"
    f"Type {LIVE_SYSTEM_CONFIRMATION_PHRASE} to continue: "
)


class LiveSystemNotAuthorizedError(RuntimeError):
    """Raised when access to a live environment has not been confirmed."""


@contextmanager
def live_system_confirmation(*, input_fn: Callable[[str], str] | None = None) -> Generator[None, None, None]:
    """Prompt once and temporarily authorize live environments created in this scope.

    The temporary environment marker is inherited by subprocess-based vectorized
    environments. It is an internal transport mechanism, not a user-facing
    configuration option or an authentication mechanism.
    """

    read_input = input if input_fn is None else input_fn
    try:
        confirmation = read_input(_CONFIRMATION_PROMPT)
    except EOFError as exc:
        raise LiveSystemNotAuthorizedError(
            "Live-system operation requires interactive confirmation, but no console input was available."
        ) from exc

    if confirmation != LIVE_SYSTEM_CONFIRMATION_PHRASE:
        raise LiveSystemNotAuthorizedError("Live-system operation was not confirmed; no live environment was started.")

    previous_authorization = os.environ.get(_LIVE_SYSTEM_AUTHORIZATION_ENV)
    os.environ[_LIVE_SYSTEM_AUTHORIZATION_ENV] = _LIVE_SYSTEM_AUTHORIZATION_VALUE
    try:
        yield
    finally:
        if previous_authorization is None:
            os.environ.pop(_LIVE_SYSTEM_AUTHORIZATION_ENV, None)
        else:
            os.environ[_LIVE_SYSTEM_AUTHORIZATION_ENV] = previous_authorization


def verify_live_system_confirmation() -> None:
    """Reject live-environment construction outside a confirmed scope."""

    if os.environ.get(_LIVE_SYSTEM_AUTHORIZATION_ENV) != _LIVE_SYSTEM_AUTHORIZATION_VALUE:
        raise LiveSystemNotAuthorizedError(
            "Live-system operation is not authorized. Start the experiment through a live entry point "
            f"and type {LIVE_SYSTEM_CONFIRMATION_PHRASE} when prompted."
        )
