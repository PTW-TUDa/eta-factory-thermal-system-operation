"""ETA Ctrl inference adapters for trained IQL checkpoints."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
from eta_ctrl.core import EtaCtrl
from stable_baselines3.common.base_class import BaseAlgorithm

from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import IQLTrainer


class IQLPolicy(BaseAlgorithm):
    """Expose a checkpointed IQL actor through ETA Ctrl's prediction interface.

    The adapter deliberately implements only inference. It loads the complete
    trainer so observation ordering and normalization come from the checkpoint,
    then presents the familiar ``predict`` method consumed by ETA Ctrl. The
    ``BaseAlgorithm`` inheritance satisfies ETA Ctrl's setup validation; ETA
    Ctrl cannot construct it itself, so experiments use :class:`IQLEtaCtrl`.
    """

    def __init__(self, checkpoint_path: Path, *, device: str = "auto") -> None:
        """Load network weights and preprocessing state without optimizer data.

        Args:
            checkpoint_path: IQL checkpoint produced by ``IQLTrainer.save``.
            device: Inference device such as ``"cpu"``, ``"cuda"``, or
                ``"auto"``.
        """

        self.trainer = IQLTrainer.load(checkpoint_path, device=device, restore_optimizers=False)
        self.policy = self.trainer.loss_module.actor_network

    def _setup_model(self) -> None:
        """Reject Stable-Baselines model setup, which is not used for offline IQL."""
        raise NotImplementedError("IQL models must be loaded from an offline-training checkpoint.")

    def learn(self, *args: Any, **kwargs: Any) -> IQLPolicy:
        """Reject Stable-Baselines training, which is not used for offline IQL."""
        del args, kwargs
        raise NotImplementedError("Use the offline IQL training workflow instead of ETA Ctrl learn().")

    def predict(
        self,
        observation: np.ndarray | Mapping[str, np.ndarray],
        deterministic: bool = True,
    ) -> tuple[np.ndarray, None]:
        """Return greedy integer actions for one or more environment observations.

        Offline IQL trains a stochastic categorical actor, but reproducible
        simulation evaluation uses the maximum-probability action. The second
        tuple item is ``None`` for compatibility with the SB3-style prediction
        interface; IQL has no recurrent state.

        Args:
            observation: One observation, a batch matrix, or ETA Ctrl's mapping
                of named batched observation values.
            deterministic: Must remain true for this evaluation adapter.

        Returns:
            Greedy action IDs and ``None`` in place of recurrent policy state.
        """

        if not deterministic:
            raise ValueError("IQL simulation evaluation is deterministic.")
        return self.trainer.predict(observation), None


class IQLEtaCtrl(EtaCtrl):
    """Load an explicit IQL checkpoint through ETA Ctrl's model hook."""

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
