## Weights & Biases Integration

### Overview
Weights & Biases (W&B) is a powerful tool for experiment tracking, visualization, and collaboration. It allows you to monitor training metrics (e.g., episode rewards, policy loss) in real-time, visualize results, and share experiments with your team. The framework includes a callback and sweep class for EtaCtrl.

### Setup

1. **Log in to W&B**: Log in via the terminal using your API key (found in your [W&B account settings](https://wandb.ai/settings)):
   ```bash
   wandb login
   ```
2. **Verify Setup**: Ensure your W&B team (entity) and project names are ready for use.

### Usage

The W&B functions are located in `utils.rl_utils.wandb_functions.py`.

#### Callback

- The callback **`EtaCtrlWandbCallback`** can be initialized according to the class description and passed to the `learn()` method.
- Remember to define `tags`. This is extremely useful for filtering and grouping experiments in the W&B dashboard (e.g., distinguishing between "production", "test", or specific algorithm versions).
- Ensure an internet connection for W&B logging.
- Metrics logged include:
  - **Training Performance**: Episode rewards, timesteps, episode average lengths.
  - **Algorithm-Specific**: e.g. Policy loss, value loss, entropy loss, KL divergence, clipping ratio, explained variance, learning rate.
- Each training run uploads the environment source to W&B as an artifact; you can view and download it from the run’s Artifacts tab in the W&B project UI.

#### Hyperparameter Sweeps
W&B sweeps enable automated hyperparameter optimization (e.g., tuning learning rates or gamma values). Sweeps are integrated with the `WandbSweep` and can run on a single machine or distributed across multiple machines for parallel execution.

The search space (parameters) and method (grid, random, bayes) are defined with a sweep config. `sweep_example.yaml` provides an example file.


#### Running Sweeps on a Single Machine
For local testing or small sweeps:
  - Create an instance of the `WandbSweep`.
  - Call the class method `create_and_run_sweep()`, which initializes and starts the sweep.

#### Running Distributed Sweeps (Multiple Machines)
For large-scale parallel sweeps:
1. **On the Controller Machine** (e.g., your local machine):
   - Create an instance of the `WandbSweep`.
   - Call the class method `create_sweep()`: It creates the sweep and prints the `sweep_id` on the terminal (e.g., `ab12cd3e`).
   - Copy the `sweep_id` for workers.
2. **Worker Machines** (e.g. servers):
   - Ensure the code, configs, and dependencies are synced (e.g. via Git pull and `poetry install`).
   - All worker machines must be running **the exact same code and dependencies**. If you make a change in one repo, you must update and sync **all machines** before starting agents. Mismatched codebases will cause inconsistent results or failed runs.
   - Log in to W&B on each worker: `wandb login`.
   - Call `run_sweep()` with providing the sweep id from the init process.
   - Run the script on each worker: Each acts as an independent agent, pulling and executing trials in parallel.
   - Workers will continue until the sweep completes (all trials done).
