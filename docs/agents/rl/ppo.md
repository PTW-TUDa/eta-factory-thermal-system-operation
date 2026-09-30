# PPO

The HNHT use case provides two Proximal Policy Optimization (PPO) variants under `eta_hnht_only/experiments/rl/ppo/`:

- **Vanilla PPO** uses Stable-Baselines3's `PPO`. Its configuration and training entry point are in `vanilla/config.json` and `vanilla/train.py`.
- **Masked PPO** uses `MaskablePPO` from `sb3-contrib`. Its configuration and training entry point are in `masked/config.json` and `masked/train.py`. The environment supplies an action mask that prevents switching off either CHP while it is running and has not reached its three-hour minimum runtime. During evaluation, `MaskableEtaCtrl` passes that mask to the policy when selecting actions.
