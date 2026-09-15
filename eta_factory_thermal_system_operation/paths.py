"""Repository-wide filesystem locations."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WANDB_ROOT = PROJECT_ROOT / "wandb"
