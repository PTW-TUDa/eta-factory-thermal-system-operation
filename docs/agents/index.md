# Agents

Reusable agent implementations live under `agents/`, with offline reinforcement-learning algorithms grouped under `agents/offline_rl/`. Each algorithm has its own package, such as `iql/`. Building blocks shared by offline agents (dataset format, normalization, network specifications, checkpoint I/O) live in `agents/offline_rl/common/`.

Experiment entry points, controller configurations, and state-variable interfaces are grouped by agent family under `eta_hnht_only/experiments/`. The state-variable CSV defines the action and observation interface.
