from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from eta_ctrl.agents.rule_based import RuleBased

if TYPE_CHECKING:
    from typing import Any

    from stable_baselines3.common.base_class import BasePolicy
    from stable_baselines3.common.vec_env import VecEnv


class RuleBasedController(RuleBased):
    """
    Simple rule based controller for supplysystem_a.

    :param policy: Agent policy. Parameter is not used in this agent and can be set to NoPolicy.
    :param env: Environment to be controlled.
    :param verbose: Logging verbosity.
    :param kwargs: Additional arguments as specified in stable_baselins3.common.base_class.
    """

    def __init__(self, policy: type[BasePolicy], env: VecEnv, verbose: int = 1, **kwargs: Any):
        super().__init__(policy=policy, env=env, verbose=verbose, **kwargs)

        # extract action and observation names from the environments state_config
        self.action_names = self.env.envs[0].state_config.actions
        self.observation_names = self.env.envs[0].state_config.observations

        # set initial state
        self.initial_state = np.zeros(self.action_space.shape)

    def control_rules(self, observation: np.ndarray) -> np.ndarray:
        """
        This is a dummy controller, which returns no actions.

        :param observation: Observation from the environment (not needed).
        :returns: Resulting action from the controller.
        """
        action = dict.fromkeys(self.action_names, None)  # get a dict with all action names set to None

        action["HNHT_CHP1System_control_bSetStatusOnAlgorithm"] = 1
        action["HNHT_CHP2System_control_bSetStatusOnAlgorithm"] = 0
        action["HNHT_CondensingBoilerSystem_control_bSetStatusOnAlgorithm"] = 0
        action["HNHT_VSIStorageSystem_control_bSetStatusOnAlgorithm"] = 0
        action["HNHT_VSIStorageSystem_localSetParameters_bLoadingAlgorithm"] = 0

        return self._aggregate_actions(action)

    def _aggregate_actions(self, action: dict) -> np.ndarray:
        """Aggregate actions from multiple environments.

        :param actions: dictionary of actions.
        :returns: Aggregated actions as np array, which is accepted by eta-ctrl rule based controller.
        """
        # check that all actions have been set
        for key, value in action.items():
            if value is None:
                raise ValueError(f"Action '{key}' has not been set in the control_rules function.")
        actions = []
        actions.append(list(action.values()))
        actions = actions[0]

        return np.array(actions)
