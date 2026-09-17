# QR-DQN hyperparameter sweep

Run the sweep from the repository root with:

```bash
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.qrdqn.sweep
```

The script creates a random W&B sweep and executes **10 runs**. Every run uses the same number of training episodes and is evaluated with the deterministic 14-day benchmark from `evaluate.py`. The objective is to minimize `eval/reward_total`, which is the accumulated operating-cost signal (the environment returns its negative as the RL reward).

## Searched hyperparameters

| Hyperparameter | Range | Meaning |
| --- | --- | --- |
| `buffer_size` | `{10,000, 100,000, 1,000,000}` | Maximum number of transitions retained in the replay buffer. A larger buffer provides more varied and older experience but requires more memory and can retain behavior from earlier policies longer. |
| `learning_starts` | `{1,000, 5,000, 10,000}` | Number of environment steps collected before gradient updates begin. Higher values give the first updates a larger and more varied replay dataset. |
| `learning_rate` | log-uniform `[3e-5, 3e-4]` | Optimizer step size. A logarithmic range is appropriate because useful learning rates commonly differ by multiplicative factors. |
| `gamma` | uniform `[0.99, 0.999]` | Discount factor for future rewards. The high range emphasizes long-term effects in the thermal system while avoiding a value of exactly one. |
| `batch_size` | `{128, 256, 512}` | Replay samples used for one gradient update. Larger batches reduce gradient noise but require more memory and computation. |
| `train_freq` | `{1, 4, 8}` | Number of environment steps between training phases. Lower values update more frequently; higher values collect more fresh experience first. |
| `gradient_steps` | `{1, 4, 8}` | Gradient updates performed in each training phase. Together with `train_freq`, this controls the update-to-data ratio. |
| `target_update_interval` | `{500, 2,000, 20,000}` | Environment steps between target-network updates. The broad range compares frequent updates against a slowly changing, more stable target. |
| `exploration_fraction` | uniform `[0.05, 0.30]` | Fraction of training over which epsilon decays from its initial to final value. It controls how long broad exploration lasts. |
| `exploration_final_eps` | uniform `[0.01, 0.10]` | Probability of a random action after the exploration schedule finishes. It balances continued exploration against deterministic control. |
| `policy_kwargs.n_quantiles` | `{50, 100, 200}` | Quantiles used to represent the return distribution. More quantiles provide finer resolution but increase update cost. |

Eleven parameters are broad for a 10-run random sweep. The result should therefore be treated as an initial exploration of the search space, not proof that the selected configuration is globally optimal.

## Fixed agent hyperparameters

| Hyperparameter | Fixed value | Why it is fixed |
| --- | ---: | --- |
| `tau` | `1.0` | Uses the standard hard target-network update; its cadence is searched separately. |
| `exploration_initial_eps` | `1.0` | Makes every run begin with the same fully exploratory policy. |
| `max_grad_norm` | `10` | Retains the QR-DQN default clipping limit while other optimization parameters are searched. |
| `policy_kwargs.net_arch` | `[500, 400, 300]` | Keeps model capacity constant so the small sweep focuses on learning dynamics. |
| `verbose` | `1` | Changes logging only, not learning behavior. |
| `device` | `cuda` | Changes execution hardware only and matches `train.py`. |

The environment count, episode count, seed, reward definition, action map, observation definition, sampling time, and evaluation setup are also fixed. This preserves comparability between trials; repeat the selected configuration with multiple seeds before reporting it as the final QR-DQN result.
