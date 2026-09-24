import numpy as np
from eta_ctrl.core import EtaCtrl
from sb3_contrib.common.maskable.utils import get_action_masks
from stable_baselines3.common.vec_env.base_vec_env import VecEnvObs


class MaskableEtaCtrl(EtaCtrl):
    """
    EtaCtrl variant that applies action masks during play for sb3-contrib MaskablePPO.

    This class calls self.model.predict with action masks obtained from get_action_masks, and then steps the environment
    with the predicted actions.
    """

    def _play_step(
        self, _round_actions: int | None, _scale_actions: float, observations: VecEnvObs
    ) -> tuple[VecEnvObs, np.ndarray]:
        action_masks = get_action_masks(self.environments)
        action, _ = self.model.predict(
            observation=observations,
            deterministic=True,
            action_masks=action_masks,
        )
        # Round and scale actions if required
        if _round_actions is not None:
            action = np.round(action * _scale_actions, _round_actions)
        else:
            action *= _scale_actions
        observations, _rewards, dones, _info = self.environments.step(action)
        return observations, dones
