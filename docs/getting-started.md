# Getting Started

This section describes how to run a first experiment. Install the dependencies and obtain the historical scenario data as described in [Installation](installation.md#get-historical-scenario-data).

## Start an experiment

Open the desktop launcher from the repository root:

```shell
poetry run python main.py
```

1. Select the use case, algorithm, RL variant (if applicable), operating mode, and task. Only available combinations are offered.
2. Review **Parameter overview** for the experiment's time period, duration, sampling time, and other settings. Values from the script override the JSON defaults shown. Settings are read-only; the UI starts the existing experiment unchanged.
3. Click **Start experiment**. Logs and errors appear under **Output** and in the terminal. Answer prompts using the input field and **Send input to experiment (e.g. LIVE)**.
4. To interrupt a run, click **Stop run**. This acts like Ctrl+C and waits for the experiment's cleanup. If the run continues (for example during a Gurobi solve), click **Send Ctrl+C again** to repeat the interruption. Repeated interruption can also interrupt cleanup. The UI stays active while tracked experiment subprocesses are still running, even if the main process has exited. Wait for completion before starting another run or closing the window. Stopping does not guarantee that results or models are saved. On Windows, if the experiment is waiting for input, send an empty input after clicking stop.

For live operation, enter `LIVE` when prompted only if real-system access and safety conditions are available. **Stop run** interrupts the experiment; it is not an emergency stop for the physical plant.

### Run the automatic evaluation directly

The first experiment can be performed once the required packages have been installed and the scenario data is available. To simulate the model with historic scenario data, run:

```shell
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.automatic.evaluate
```

In this configuration, no actions are overwritten and the HNHT runs in automatic mode.

### Include your own control algorithm

Create or adapt a state-variable CSV to define the action and observation interface. State-variable interfaces are stored with their experiment family under `eta_hnht_only/experiments`.
