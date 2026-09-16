"""Versioned persistence helpers for complete IQL training state."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import torch

CHECKPOINT_VERSION = "v0.1"


def save_checkpoint(path: Path, payload: dict[str, Any]) -> Path:
    """Write a versioned Torch checkpoint and create missing parent folders.

    The caller supplies algorithm state, optimizers, normalization, interface
    metadata, and RNG state. Adding the format version here gives the loader one
    central compatibility check when the payload evolves.

    Args:
        path: Destination file.
        payload: Complete trainer state excluding ``checkpoint_version``, which
            this helper inserts.

    Returns:
        Destination path after the checkpoint has been written.
    """

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"checkpoint_version": CHECKPOINT_VERSION, **payload}, path)
    return path


def load_checkpoint(path: Path, *, map_location: str | torch.device = "cpu") -> dict[str, Any]:
    """Load and validate an IQL checkpoint before reconstructing a trainer.

    Loading on CPU by default makes checkpoints portable between CPU-only
    machines and CUDA training hosts. The caller can move reconstructed modules
    to its requested device afterwards.

    Args:
        path: Existing versioned checkpoint.
        map_location: Torch device mapping used while deserializing tensors.

    Returns:
        Validated checkpoint payload including its version field.
    """

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"IQL checkpoint not found: {path}")
    payload = torch.load(path, map_location=map_location, weights_only=False)
    if not isinstance(payload, dict) or payload.get("checkpoint_version") != CHECKPOINT_VERSION:
        raise ValueError(f"Unsupported IQL checkpoint: {path}")
    return payload
