from __future__ import annotations

from pathlib import Path

import yaml

from eta_factory_thermal_system_operation.agents.offline_rl.iql import callbacks
from eta_factory_thermal_system_operation.agents.offline_rl.iql.callbacks import (
    IQLRunMetadata,
    IQLWandbCallback,
    IQLWandbSweep,
)


class _FakeConfig(dict):
    def update(self, values, *, allow_val_change=False) -> None:
        del allow_val_change
        super().update(values)


class _FakeArtifact:
    def __init__(self, *, name: str, metadata: dict, **kwargs) -> None:
        self.name = name
        self.type = kwargs["type"]
        self.metadata = metadata
        self.files: list[str] = []

    def add_file(self, path: str) -> None:
        self.files.append(path)


class _FakeRun:
    def __init__(self, config: dict) -> None:
        self.id = "fake-run-id"
        self.config = _FakeConfig(config)
        self.config["expectile"] = 0.9
        self.summary: dict = {}
        self.logged: list[dict] = []
        self.artifacts: list[_FakeArtifact] = []
        self.metric_definitions: list[tuple[tuple, dict]] = []
        self.exit_code: int | None = None

    def define_metric(self, *args, **kwargs) -> None:
        self.metric_definitions.append((args, kwargs))

    def log(self, values: dict) -> None:
        self.logged.append(values)

    def log_artifact(self, artifact: _FakeArtifact) -> None:
        self.artifacts.append(artifact)

    def finish(self, *, exit_code: int) -> None:
        self.exit_code = exit_code


class _FakeWandb:
    Artifact = _FakeArtifact

    def __init__(self) -> None:
        self.run: _FakeRun | None = None
        self.init_kwargs: dict | None = None
        self.sweep_kwargs: dict | None = None
        self.agent_kwargs: dict | None = None

    def init(self, **kwargs) -> _FakeRun:
        self.init_kwargs = kwargs
        self.run = _FakeRun(kwargs["config"])
        return self.run

    def sweep(self, sweep_config: dict, **kwargs) -> str:
        self.sweep_kwargs = {"config": sweep_config, **kwargs}
        return "fake-sweep-id"

    def agent(self, sweep_id: str, *, function, **kwargs) -> None:
        self.agent_kwargs = {"sweep_id": sweep_id, **kwargs}
        function()


def _metadata(tmp_path: Path) -> IQLRunMetadata:
    return IQLRunMetadata(
        dataset_path=tmp_path / "dataset.npz",
        dataset_hash="dataset-hash",
        checkpoint_path=tmp_path / "model.pt",
        requested_steps=100,
        log_interval=10,
        transition_count=200,
        episode_count=4,
        observation_dim=19,
        represented_action_count=49,
        python_version="3.12.10",
        torch_version="2.10.0",
        torchrl_version="0.11.1",
        tensordict_version="0.11.0",
    )


def test_wandb_callback_owns_run_lifecycle(monkeypatch, tmp_path: Path) -> None:
    fake_wandb = _FakeWandb()
    monkeypatch.setattr(callbacks.importlib, "import_module", lambda name: fake_wandb)
    callback = IQLWandbCallback(
        project="test-project",
        run_name="test-run",
        directory=tmp_path,
    )

    resolved = callback.start(
        {"expectile": 0.7, "temperature": 3.0},
        _metadata(tmp_path),
    )
    assert resolved == {"expectile": 0.9, "temperature": 3.0}
    assert callback.start({"expectile": 0.1}, _metadata(tmp_path)) == resolved

    callback.on_train_metrics(10, {"loss_actor": 1.5})
    checkpoint = tmp_path / "model.pt"
    history = tmp_path / "model.history.json"
    checkpoint.write_bytes(b"checkpoint")
    history.write_text("[]", encoding="utf-8")
    callback.on_checkpoint_saved(checkpoint, history)
    callback.on_evaluation_end({"eval_primary/reward_total": 42.0}, step=50_000)
    callback.on_evaluation_end({"eval_primary/reward_total": 40.0}, step=100_000)
    callback.on_evaluation_end({"eval_primary/reward_total": 45.0}, step=150_000)
    callback.finish()

    run = fake_wandb.run
    assert run is not None
    assert run.logged[0] == {"trainer/step": 10, "train/loss_actor": 1.5}
    assert run.logged[-3:] == [
        {"eval_primary/reward_total": 42.0, "trainer/step": 50_000},
        {"eval_primary/reward_total": 40.0, "trainer/step": 100_000},
        {"eval_primary/reward_total": 45.0, "trainer/step": 150_000},
    ]
    assert run.summary["eval_primary/reward_total"] == 45.0
    assert run.summary["eval_primary/best_reward_total"] == 40.0
    assert run.summary["eval_primary/best_step"] == 100_000
    assert run.summary["run/status"] == "completed"
    assert run.exit_code == 0
    assert len(run.artifacts) == 1
    assert set(run.artifacts[0].files) == {str(checkpoint), str(history)}


def test_wandb_callback_resolves_sampled_architecture(monkeypatch, tmp_path: Path) -> None:
    class _ArchitectureWandb(_FakeWandb):
        def init(self, **kwargs) -> _FakeRun:
            run = super().init(**kwargs)
            run.config.update(
                {
                    "hidden_layer_count": 2,
                    "hidden_dim": 50,
                    "hidden_activation": "silu",
                    "hidden_layer_norm": True,
                }
            )
            return run

    fake_wandb = _ArchitectureWandb()
    monkeypatch.setattr(callbacks.importlib, "import_module", lambda name: fake_wandb)
    callback = IQLWandbCallback(project="test-project", directory=tmp_path)
    resolved = callback.start({"hidden_dims": [256, 256]}, _metadata(tmp_path))

    assert resolved == {
        "hidden_dims": [50, 50],
        "hidden_activations": ["silu", "silu"],
        "hidden_layer_norms": [True, True],
    }
    assert fake_wandb.run.config["resolved_iql_config"] == resolved


def test_unavailable_evaluation_clears_previous_checkpoint_metric(monkeypatch, tmp_path: Path) -> None:
    fake_wandb = _FakeWandb()
    monkeypatch.setattr(callbacks.importlib, "import_module", lambda name: fake_wandb)
    callback = IQLWandbCallback(project="test-project", directory=tmp_path)
    callback.start({}, _metadata(tmp_path))
    metric = "eval_primary/costs_of_thermal_energy"
    callback.on_evaluation_end({metric: 0.1}, step=50_000)
    callback.on_evaluation_end({metric: float("nan")}, step=100_000)
    assert fake_wandb.run.summary[metric] is None
    assert fake_wandb.run.logged[-1][metric] is None


def test_wandb_callback_resolves_independent_network_architectures(monkeypatch, tmp_path: Path) -> None:
    class _ArchitectureWandb(_FakeWandb):
        def init(self, **kwargs) -> _FakeRun:
            run = super().init(**kwargs)
            run.config.update(
                {
                    "hidden_layer_count": 1,
                    "hidden_dim": 50,
                    "hidden_activation": "silu",
                    "hidden_layer_norm": True,
                }
            )
            return run

    fake_wandb = _ArchitectureWandb()
    monkeypatch.setattr(callbacks.importlib, "import_module", lambda name: fake_wandb)
    sweep_path = Path(__file__).parents[1] / "eta_hnht_only" / "experiments" / "rl" / "iql" / "sweeps" / "sweep.yaml"
    parameters = yaml.safe_load(sweep_path.read_text(encoding="utf-8"))["parameters"]
    callback = IQLWandbCallback(project="test-project", directory=tmp_path)
    callback.configure_architecture_sampling(parameters)
    resolved = callback.start({"hidden_dims": [256, 256]}, _metadata(tmp_path))

    assert resolved["actor_hidden_dims"] == [50]
    assert resolved["actor_hidden_activations"] == ["silu"]
    assert resolved["actor_hidden_layer_norms"] == [True]
    architectures = []
    for network in ("actor", "critic", "value"):
        dims = resolved[f"{network}_hidden_dims"]
        activations = resolved[f"{network}_hidden_activations"]
        norms = resolved[f"{network}_hidden_layer_norms"]
        assert len(dims) in parameters["hidden_layer_count"]["values"]
        assert len(activations) == len(norms) == len(dims)
        assert all(width in parameters["hidden_dim"]["values"] for width in dims)
        assert all(activation in parameters["hidden_activation"]["values"] for activation in activations)
        assert all(norm in parameters["hidden_layer_norm"]["values"] for norm in norms)
        architectures.append((tuple(dims), tuple(activations), tuple(norms)))
    assert len(set(architectures)) > 1
    assert fake_wandb.run.config["resolved_iql_config"] == resolved


def test_wandb_sweep_coordinator_owns_sweep_api(monkeypatch, tmp_path: Path) -> None:
    fake_wandb = _FakeWandb()
    monkeypatch.setattr(callbacks.importlib, "import_module", lambda name: fake_wandb)
    observed_callbacks: list[IQLWandbCallback] = []
    coordinator = IQLWandbSweep(
        sweep_config={"method": "random"},
        sweep_name="test-sweep",
        project="test-project",
        entity=None,
        directory=tmp_path,
        first_trial_number=7,
    )

    sweep_id = coordinator.create_sweep()
    coordinator.run_sweep(
        sweep_id=sweep_id,
        trial=observed_callbacks.append,
        count=2,
    )

    assert sweep_id == "fake-sweep-id"
    assert len(observed_callbacks) == 1
    assert fake_wandb.sweep_kwargs == {
        "config": {"method": "random", "name": "test-sweep"},
        "project": "test-project",
        "entity": None,
    }
    assert observed_callbacks[0].run_name == "test-sweep/007"
    assert fake_wandb.agent_kwargs == {
        "sweep_id": "fake-sweep-id",
        "count": 2,
        "project": "test-project",
        "entity": None,
    }
