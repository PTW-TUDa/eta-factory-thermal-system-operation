"""ETA Ctrl checkpoint adapter shared by IQL use cases."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.agents.offline_rl.iql.policy import IQLPolicy


class IQLEtaCtrl(EtaCtrl):
    """Load an IQL checkpoint through ETA Ctrl's model hook."""

    def __init__(
        self,
        config_name: str,
        *,
        checkpoint_path: Path,
        root_path: Path | None = None,
        config_relpath: str | Path | None = None,
        config_overwrite: Mapping[str, Any] | None = None,
        device: str = "auto",
    ) -> None:
        """Use standard EtaCtrl configuration and load the explicit IQL checkpoint."""
        self.checkpoint_path = Path(checkpoint_path)
        self.iql_device = device
        super().__init__(
            config_name=config_name,
            root_path=root_path,
            config_relpath=config_relpath,
            config_overwrite=config_overwrite,
        )

    def _prepare_model(self, *, reset: bool = False) -> None:
        del reset
        self.model = IQLPolicy(self.checkpoint_path, device=self.iql_device)
