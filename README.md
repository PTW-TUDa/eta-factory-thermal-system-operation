# ETA Factory Thermal System Operation

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.17399210.svg)](https://doi.org/10.5281/zenodo.17399210)

**ETA Factory Thermal System Operation (EFTSO)** supports the development, simulation, benchmarking, and simulation-to-real transfer of control strategies for industrial thermal energy systems. It includes two use cases from the ETA Research Factory.

The paper introducing EFTSO is [*Real-world benchmarking of control strategies in an industrial energy system*](https://doi.org/10.1016/j.adapen.2026.100300) (Lademann et al., 2026).

## Documentation

The documentation sources are in [docs/](docs/index.md). The default branch (`development`) pipeline publishes the site to GitLab Pages. Project members can find its private URL under **Deploy > Pages** in GitLab. For merge request changes, open the `docs-build` job's **Docs preview** artifact in the merge request pipeline.

## Start an experiment

After [installation](docs/installation.md) and [scenario-data setup](docs/getting-started.md), open the desktop launcher from the repository root:

```shell
poetry run python main.py
```

1. Select the use case, algorithm, RL variant (if applicable), operating mode, and task. Only available combinations are offered.
2. Review **Parameter overview** for the experiment's time period, duration, sampling time, and other settings. Values from the script override the JSON defaults shown. Settings are read-only; the UI starts the existing experiment unchanged.
3. Click **Start experiment**. Logs and errors appear under **Output** and in the terminal. Answer prompts using the input field and **Send input to experiment (e.g. LIVE)**.
4. To interrupt a run, click **Stop run**. This acts like Ctrl+C and waits for the experiment's cleanup. If the run continues (for example during a Gurobi solve), click **Send Ctrl+C again** to repeat the interruption. Repeated interruption can also interrupt cleanup. The UI stays active while tracked experiment subprocesses are still running, even if the main process has exited. Wait for completion before starting another run or closing the window. Stopping does not guarantee that results or models are saved. On Windows, if the experiment is waiting for input, send an empty input after clicking stop.

For live operation, enter `LIVE` when prompted only if real-system access and safety conditions are available. **Stop run** interrupts the experiment; it is not an emergency stop for the physical plant.

The selected experiment still requires its data, trained models, and any algorithm-specific software or licenses. RL evaluation uses the model specified by the experiment, not automatically the latest training result. IQL training uses stored measurements and is labelled **Offline**.

## Citing This Work

See [CITATION.cff](CITATION.cff) for information on how to cite this repository.

The authors further acknowledge contributions to this repository by:

- Giovanna Bottini Ehrmann Fusco
- Jonas Klingelhoefer
