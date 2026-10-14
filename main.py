"""Desktop launcher: ``poetry run python main.py``; list entries with ``--list``.

Extend EXPERIMENTS to expose another existing entry point. Previewing reads source
and JSON only; experiment imports and execution happen in a separate process.
"""

from __future__ import annotations

import _thread
import argparse
import ast
import importlib
import json
import operator
import os
import queue
import runpy
import signal
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
PACKAGE = "eta_factory_thermal_system_operation"
HNHT = "HNHT - High-temperature heating network"
NETWORKS = "ETA Heating Networks"
SIM = "Simulation"
LIVE = "Live - physical plant"
OFFLINE = "Offline - recorded measurements"
EVALUATE = "Evaluation / operation"
TRAIN = "Training"
USE_CASES = {HNHT: "eta_hnht_only", NETWORKS: "eta_heating_networks"}
SCENARIO_DEFAULTS = "Experiment defaults"
SCENARIO_DIRECTORY = ROOT / PACKAGE / "eta_hnht_only" / "evaluation" / "scenarios"


@dataclass(frozen=True)
class Experiment:
    """One supported selection; module and config paths are relative to the use case."""

    key: str
    use_case: str
    algorithm: str
    variant: str
    mode: str
    task: str
    entry: str
    config: str | None
    note: str = ""
    mpc_live: bool = False
    preview_helper: str | None = None

    @property
    def case_dir(self) -> Path:
        return ROOT / PACKAGE / USE_CASES[self.use_case]

    @property
    def source(self) -> Path:
        return self.case_dir / "experiments" / self.entry

    @property
    def module(self) -> str:
        return ".".join(self.source.relative_to(ROOT).with_suffix("").parts)


# Explicit registration avoids accidentally exposing utility scripts or live modes.
EXPERIMENTS = [
    Experiment(
        "hnht-auto-sim", HNHT, "Automatic", "Standard", SIM, EVALUATE, "automatic/evaluate.py", "automatic/config.json"
    ),
    Experiment(
        "hnht-auto-live",
        HNHT,
        "Automatic",
        "Standard",
        LIVE,
        EVALUATE,
        "automatic/live.py",
        "automatic/config_live.json",
    ),
    Experiment(
        "hnht-rule-sim",
        HNHT,
        "Rule-based",
        "Debug baseline",
        SIM,
        EVALUATE,
        "rule_based/debug.py",
        "rule_based/config.json",
        "Runs the existing debug entry point for rule-based control.",
    ),
    Experiment(
        "hnht-mbc-sim",
        HNHT,
        "MBC - Market-based control",
        "Standard",
        SIM,
        EVALUATE,
        "mbc/evaluate.py",
        "mbc/config.json",
    ),
    Experiment(
        "hnht-mbc-live",
        HNHT,
        "MBC - Market-based control",
        "Standard",
        LIVE,
        EVALUATE,
        "mbc/live.py",
        "mbc/config_live.json",
    ),
    Experiment(
        "hnht-mpc-sim",
        HNHT,
        "MPC - Model predictive control",
        "Script selection",
        SIM,
        EVALUATE,
        "mpc/evaluate.py",
        "mpc/config.json",
        "Requires Gurobi and a valid license.",
    ),
    Experiment(
        "hnht-mpc-live",
        HNHT,
        "MPC - Model predictive control",
        "Script selection",
        LIVE,
        EVALUATE,
        "mpc/evaluate.py",
        "mpc/config_live.json",
        "Uses run_variants(live=True) with the same variants as main(). Requires Gurobi.",
        mpc_live=True,
    ),
    Experiment(
        "networks-auto-sim",
        NETWORKS,
        "Automatic",
        "Standard",
        SIM,
        EVALUATE,
        "automatic/evaluate.py",
        "automatic/config.json",
    ),
]

for _slug, _label, _folder, _train, _evaluate in (
    ("ppo", "PPO - Vanilla", "ppo/vanilla", "train.py", "evaluate.py"),
    ("masked-ppo", "PPO - Masked", "ppo/masked", "train.py", "evaluate.py"),
    (
        "frame-ppo",
        "PPO - Masked + Frame Stack",
        "ppo/masked",
        "train_enriched_frame_stack.py",
        "evaluate_enriched_frame_stack.py",
    ),
    ("sac", "SAC", "sac", "train.py", "evaluate.py"),
    ("qrdqn", "QR-DQN", "qrdqn", "train.py", "evaluate.py"),
    ("buffer-qrdqn", "QR-DQN - Replay Buffer", "qrdqn", "train_buffer_init.py", "evaluate.py"),
):
    for _task, _script in ((TRAIN, _train), (EVALUATE, _evaluate)):
        EXPERIMENTS.append(
            Experiment(
                f"hnht-{_slug}-{'train' if _task == TRAIN else 'eval'}",
                HNHT,
                "RL - Reinforcement Learning",
                _label,
                SIM,
                _task,
                f"rl/{_folder}/{_script}",
                f"rl/{_folder}/config.json",
                "Model paths and run names follow the script; training and evaluation are not automatically linked."
                + (
                    " The existing QR-DQN evaluation script loads the qrdqn_buffer_init series."
                    if "qrdqn" in _slug
                    else ""
                ),
            )
        )

EXPERIMENTS.extend(
    [
        Experiment(
            "hnht-masked-ppo-live",
            HNHT,
            "RL - Reinforcement Learning",
            "PPO - Masked",
            LIVE,
            EVALUATE,
            "rl/ppo/masked/live.py",
            "rl/ppo/vanilla/config_live.json",
            "The existing Masked PPO live entry point uses the live configuration from ppo/vanilla.",
        ),
        Experiment(
            "hnht-iql-train",
            HNHT,
            "RL - Reinforcement Learning",
            "IQL",
            OFFLINE,
            TRAIN,
            "rl/iql/train.py",
            None,
            "Offline training: requires the prepared real_world dataset; no access to the plant.",
        ),
        Experiment(
            "hnht-iql-eval",
            HNHT,
            "RL - Reinforcement Learning",
            "IQL",
            SIM,
            EVALUATE,
            "rl/iql/evaluate_simulation.py",
            "rl/iql/config.json",
            "Requires the IQL checkpoint specified in the script.",
            preview_helper="rl/iql/simulation_evaluation.py",
        ),
    ]
)


def experiment_by_key(key: str) -> Experiment:
    return next(item for item in EXPERIMENTS if item.key == key)


def available_scenarios() -> list[str]:
    """Return valid named HNHT simulation scenarios without importing experiment code."""
    scenarios = []
    for path in sorted(SCENARIO_DIRECTORY.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("name") != path.stem or data.get("mode") not in ("simulation", "live"):
            raise ValueError(f"Invalid evaluation scenario: {path}")
        if data["mode"] == "live":
            continue
        scenarios.append(path.stem)
    return scenarios


def supports_scenario_selection(experiment: Experiment) -> bool:
    """Only HNHT simulation evaluations accept the launcher's scenario override."""
    return experiment.use_case == HNHT and experiment.mode == SIM and experiment.task == EVALUATE


def install_scenario_override(scenario_name: str) -> None:
    """Apply the UI scenario last to every EtaCtrl instance in this child process."""
    from eta_ctrl.core import EtaCtrl  # noqa: PLC0415 - child-process execution only.
    from eta_ctrl.util.utils import deep_mapping_update  # noqa: PLC0415

    scenario_module = importlib.import_module(f"{PACKAGE}.eta_hnht_only.evaluation.scenario_evaluation")
    original_loader = scenario_module.load_evaluation_scenario
    scenario = original_loader(scenario_name)
    scenario_overwrite = scenario_module.HNHTEvaluationRunner(scenario_name).config_overwrite()
    original_init = EtaCtrl.__init__

    def load_selected_scenario(_name: str) -> Any:
        return scenario

    def init_with_scenario(
        instance: Any,
        config_name: str,
        root_path: Path | None = None,
        config_overwrite: Any = None,
        config_relpath: Path | None = None,
    ) -> None:
        merged = deep_mapping_update(config_overwrite or {}, scenario_overwrite)
        original_init(
            instance,
            config_name=config_name,
            root_path=root_path,
            config_overwrite=merged,
            config_relpath=config_relpath,
        )

    # Entrypoints that use HNHTEvaluationRunner must also report the UI selection,
    # while direct EtaCtrl entrypoints receive the same settings through __init__.
    scenario_module.load_evaluation_scenario = load_selected_scenario
    EtaCtrl.__init__ = init_with_scenario


def mpc_selection(source: Path) -> list[str] | None:
    """Read main's selection without importing the solver or running the experiment."""
    tree = ast.parse(source.read_text(encoding="utf-8-sig"))
    main_node = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    calls = [
        node
        for node in ast.walk(main_node)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "run_variants"
    ]
    if len(calls) != 1 or calls[0].args:
        raise ValueError("MPC main() has changed; review the launcher entry.")
    keywords = {kw.arg: kw.value for kw in calls[0].keywords}
    if set(keywords) - {"variant_names"}:
        raise ValueError("New MPC startup parameters: review the launcher entry.")
    selected = ast.literal_eval(keywords["variant_names"]) if keywords else None
    if selected is not None and (not isinstance(selected, list) or not all(isinstance(x, str) for x in selected)):
        raise ValueError("The MPC variant selection cannot be read as a literal list.")
    return selected


def run_experiment(experiment: Experiment, scenario_name: str | None = None) -> None:
    """Child-process dispatch; retain each existing entry point's live confirmation."""
    os.chdir(ROOT)
    sys.argv = [str(experiment.source)]
    if scenario_name is not None:
        install_scenario_override(scenario_name)
    if experiment.mpc_live:
        selected = mpc_selection(experiment.source)
        importlib.import_module(experiment.module).run_variants(variant_names=selected, live=True)
    else:
        runpy.run_module(experiment.module, run_name="__main__", alter_sys=True)


def watch_stop_requests(path: Path, finished: threading.Event) -> None:
    """Gurobi consumes native Ctrl+C; also queue a Python-level interrupt for MPC."""
    previous = ""
    while not finished.wait(0.05):
        try:
            request = path.read_text(encoding="ascii")
        except OSError:
            continue
        if request and request != previous:
            previous = request
            _thread.interrupt_main()


def run_with_stop_requests(experiment: Experiment, path: Path | None, scenario_name: str | None = None) -> None:
    if path is None:
        run_experiment(experiment, scenario_name)
        return
    finished = threading.Event()
    handled = ""

    def on_interrupt(_signum: int, _frame: Any) -> None:
        nonlocal handled
        request = path.read_text(encoding="ascii")
        # Native Ctrl+C and the queued Python interrupt belong to one button press.
        # Do not interrupt finally blocks twice unless the user presses stop again.
        if request and request == handled:
            return
        handled = request
        raise KeyboardInterrupt

    previous_handler = signal.signal(signal.SIGINT, on_interrupt)
    try:
        threading.Thread(target=watch_stop_requests, args=(path, finished), daemon=True).start()
        run_experiment(experiment, scenario_name)
    finally:
        finished.set()
        signal.signal(signal.SIGINT, previous_handler)


class ExperimentProcesses:
    """Keep process identities so workers remain reachable after their parent exits."""

    def __init__(self, pid: int) -> None:
        import psutil  # noqa: PLC0415 - only needed when starting an experiment.

        self.psutil = psutil
        self.tracked: dict[int, Any] = {}
        try:
            self.tracked[pid] = psutil.Process(pid)
        except psutil.NoSuchProcess:
            pass

    def living(self) -> list[Any]:
        for process in list(self.tracked.values()):
            try:
                if process.is_running():
                    for child in process.children(recursive=True):
                        # Windows console hosts are infrastructure, not experiment workers.
                        if os.name == "nt" and child.name().lower() in {"conhost.exe", "openconsole.exe"}:
                            continue
                        self.tracked[child.pid] = child
            except self.psutil.NoSuchProcess:
                pass
        return [process for process in self.tracked.values() if process.is_running()]


def windows_ctrl_c(pid: int) -> None:
    """Helper-process only: send Ctrl+C to the experiment's isolated console."""
    import ctypes  # noqa: PLC0415 - Windows-only API.

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.FreeConsole()
    if not kernel.AttachConsole(pid):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        # Attaching resets handlers. Ignore Ctrl+C in this helper, not in the experiment.
        if not kernel.SetConsoleCtrlHandler(None, True):
            raise ctypes.WinError(ctypes.get_last_error())
        members = (ctypes.c_ulong * 4096)()
        count = kernel.GetConsoleProcessList(members, len(members))
        if count == 0 or count > len(members):
            raise RuntimeError("Could not enumerate all console processes.")
        if not kernel.GenerateConsoleCtrlEvent(0, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        sys.stdout.write(json.dumps(list(members[:count])))
    finally:
        kernel.FreeConsole()


def experiment_process_options() -> dict[str, Any]:
    """Isolate console signals from the launcher and its original terminal."""
    if os.name != "nt":
        return {"start_new_session": True}
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    return {"creationflags": subprocess.CREATE_NEW_CONSOLE, "startupinfo": startup}


def interrupt_experiment(process: subprocess.Popen[str], targets: list[Any] | None = None) -> None:
    """Request normal Ctrl+C handling; never escalate to a forced termination."""
    import psutil  # noqa: PLC0415 - process identities are needed only for active runs.

    if targets is None:
        targets = ExperimentProcesses(process.pid).living() if process.poll() is None else []
    signalled: set[int] = set()
    errors = []
    for target in targets:
        if target.pid in signalled or not target.is_running():
            continue
        try:
            signalled.update(interrupt_target(target))
        except (OSError, RuntimeError, subprocess.TimeoutExpired, psutil.Error) as exc:
            if target.is_running():
                errors.append(f"PID {target.pid}: {exc}")
    if errors:
        raise RuntimeError("\n".join(errors))


def interrupt_target(target: Any) -> list[int]:
    """Send once per Windows console, or to each identity-checked POSIX process."""
    if not target.is_running():
        return []
    if os.name != "nt":
        target.send_signal(signal.SIGINT)
        return [target.pid]
    result = subprocess.run(
        [sys.executable, str(ROOT / "main.py"), "--interrupt", str(target.pid)],
        capture_output=True,
        text=True,
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=15,
        check=False,
    )
    if result.returncode != 0:
        if target.is_running():
            raise RuntimeError((result.stderr or result.stdout).strip() or "Could not send Ctrl+C.")
        return []
    return json.loads(result.stdout)


def terminal_output(text: str) -> None:
    """Mirror output when a terminal exists; a closed terminal must not break the UI."""
    if sys.stdout is None:
        return
    try:
        encoding = sys.stdout.encoding or "utf-8"
        sys.stdout.write(text.encode(encoding, errors="replace").decode(encoding))
        sys.stdout.flush()
    except (OSError, ValueError):
        pass


def source_value(node: ast.AST, names: dict[str, Any]) -> Any:  # noqa: PLR0911 - one return per AST expression type.
    """Read a small whitelist of static expressions; never eval or import source."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "int"
        and len(node.args) == 1
        and not node.keywords
    ):
        value = source_value(node.args[0], names)
        if isinstance(value, (int, float)):
            return int(value)
    if isinstance(node, (ast.List, ast.Tuple)):
        return [source_value(value, names) for value in node.elts]
    if isinstance(node, ast.Dict):
        return {
            str(source_value(key, names)): source_value(value, names)
            for key, value in zip(node.keys, node.values, strict=True)
            if key is not None
        }
    if isinstance(node, ast.BinOp) and type(node.op) in (ast.Mult, ast.Add, ast.Sub, ast.Div):
        left, right = source_value(node.left, names), source_value(node.right, names)
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            operation = {
                ast.Mult: operator.mul,
                ast.Add: operator.add,
                ast.Sub: operator.sub,
                ast.Div: operator.truediv,
            }
            return operation[type(node.op)](left, right)
    return f"[Script expression: {ast.unparse(node)}]"


def source_parameters(path: Path) -> tuple[dict[str, Any], list[tuple[str, Any]]]:
    """Extract assignments and important call arguments from top level and main only."""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    names: dict[str, Any] = {}
    main_node = next((node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main"), None)
    statements = [*tree.body, *(main_node.body if main_node else [])]
    for node in statements:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names[target.id] = source_value(node.value, names)
    arguments = []
    if main_node:
        for node in ast.walk(main_node):
            if isinstance(node, ast.Call):
                arguments.extend(
                    (kw.arg, source_value(kw.value, names))
                    for kw in node.keywords
                    if kw.arg
                    in {
                        "series_name",
                        "run_name",
                        "dataset_path",
                        "checkpoint_path",
                        "n_steps",
                        "config_values",
                        "config_overwrite",
                        "variant_names",
                    }
                )
    return names, arguments


PARAMETERS = {
    "scenario_time_begin": "Scenario start",
    "scenario_time_end": "Scenario end",
    "episode_duration": "Episode duration [s]",
    "sampling_time": "Sampling time [s]",
    "prediction_horizon": "Prediction horizon [s]",
    "n_episodes_learn": "Training episodes",
    "n_episodes_play": "Evaluation episodes",
    "n_environments": "Parallel environments",
    "use_random_time_slice": "Random start time",
    "seed": "Random seed",
    "device": "Compute device",
    "scenario_files": "Scenario files",
    "series_name": "Results / model series",
    "run_name": "Run name",
    "dataset_path": "Training dataset",
    "checkpoint_path": "Model checkpoint",
    "REPLAY_BUFFER_PATH": "Replay Buffer",
    "n_steps": "Training / rollout steps",
    "variant_names": "MPC variants",
}


def parameter_lines(values: dict[str, Any], prefix: str = "") -> list[str]:
    lines = []
    for key, value in values.items():
        if isinstance(value, dict):
            lines.extend(parameter_lines(value, f"{prefix}{key}."))
        elif key in PARAMETERS:
            rendered = str(value)
            if key in {"episode_duration", "sampling_time", "prediction_horizon"} and isinstance(value, (int, float)):
                rendered += f"  ({value / 3600:g} h)"
            lines.append(f"{PARAMETERS[key]}: {rendered}  [{prefix}{key}]")
    return lines


def scenario_preview_lines(scenario_name: str | None) -> list[str]:
    if scenario_name is None:
        return []
    scenario_path = SCENARIO_DIRECTORY / f"{scenario_name}.json"
    scenario_data = json.loads(scenario_path.read_text(encoding="utf-8"))
    return [
        "",
        f"UI scenario override ({scenario_path.relative_to(ROOT)})",
        "These values take precedence over the experiment defaults and script overrides.",
        *parameter_lines(scenario_data["settings"]),
    ]


def preview(experiment: Experiment, scenario_name: str | None = None) -> tuple[str, str, str]:
    """Show base values and overrides separately, preserving their source and uncertainty."""
    source = experiment.source.read_text(encoding="utf-8-sig")
    names, arguments = source_parameters(experiment.source)
    lines = [
        f"{experiment.use_case} | {experiment.algorithm} | {experiment.variant}",
        f"{experiment.mode} | {experiment.task}",
        "",
        experiment.note,
        f"Entry point: {experiment.source.relative_to(ROOT)}",
        "",
        "Read-only preview. Script values override JSON defaults.",
        "Dynamic expressions are displayed without being executed.",
        "Run names, model selection, and existing overwrite behavior remain unchanged.",
    ]
    config_text = "This entry point does not use an ETA Ctrl JSON configuration."
    if experiment.config:
        config_path = experiment.case_dir / "experiments" / experiment.config
        config_text = config_path.read_text(encoding="utf-8-sig")
        lines.extend(["", f"JSON defaults ({experiment.config})", *parameter_lines(json.loads(config_text))])
    lines.extend(["", "Script values / overrides"])
    for name, value in names.items():
        if name in {"config", "config_overwrite", "config_experiment", "CONFIG_EXPERIMENT_PLAY"} and isinstance(
            value, dict
        ):
            lines.extend(parameter_lines(value))
        elif name.lower() in PARAMETERS or name in PARAMETERS:
            lines.extend(parameter_lines({name if name in PARAMETERS else name.lower(): value}))
    for name, value in arguments:
        lines.extend(parameter_lines(value) if isinstance(value, dict) else parameter_lines({name: value}))
    lines.extend(scenario_preview_lines(scenario_name))
    if experiment.algorithm.startswith("MPC"):
        selected = mpc_selection(experiment.source)
        lines.append(f"MPC variants: {selected if selected is not None else 'all'}")
        variants = names.get("MPC_VARIANTS", {})
        for name in selected if selected is not None else variants:
            lines.extend([f"Variant {name}", *parameter_lines(variants.get(name, {}))])
    if experiment.preview_helper:
        helper_path = experiment.case_dir / "experiments" / experiment.preview_helper
        helper_source = helper_path.read_text(encoding="utf-8-sig")
        helper_names, _ = source_parameters(helper_path)
        tree = ast.parse(helper_source)
        function = next(
            node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "evaluation_config"
        )
        for node in function.body:
            if isinstance(node, ast.Return) and node.value is not None:
                values = source_value(node.value, helper_names)
                if isinstance(values, dict):
                    lines.extend(["", "IQL evaluation_config() - overrides", *parameter_lines(values)])
        source += f"\n\n# Additional source: {experiment.preview_helper}\n{helper_source}"
    if experiment.mode == LIVE:
        lines.extend(
            [
                "",
                "LIVE: Access to the physical plant. The existing safety confirmation remains active.",
                "When prompted, enter LIVE in the input field below Output.",
            ]
        )
    return "\n".join(lines), source, config_text


class Launcher:
    """Tk widgets are created only when the desktop application is requested."""

    def __init__(self, root: Any) -> None:
        import tkinter as tk  # noqa: PLC0415 - keep terminal mode usable without Tk.
        from tkinter import messagebox, scrolledtext, ttk  # noqa: PLC0415

        self.root, self.messagebox = root, messagebox
        self.process: subprocess.Popen[str] | None = None
        self.processes: ExperimentProcesses | None = None
        self.stop_directory: tempfile.TemporaryDirectory[str] | None = None
        self.stop_file: Path | None = None
        self.stop_count = 0
        self.events: queue.Queue[str | None] = queue.Queue(maxsize=32768)
        self.finished_output = False
        self.stopping = False
        self.stop_requested = False
        self.stop_results: queue.Queue[str | None] = queue.Queue()
        self.current: Experiment | None = None
        root.title("ETA Factory - Experiment launcher")
        root.geometry("1080x800")
        root.minsize(820, 650)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        panel = ttk.Frame(root, padding=18)
        panel.grid(sticky="nsew")
        panel.columnconfigure(1, weight=1)
        panel.rowconfigure(9, weight=1)
        ttk.Label(panel, text="ETA Factory · Experiment selection", font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8)
        )
        ttk.Label(panel, text="Run existing experiments · Settings remain in their scripts").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )
        self.fields = ("use_case", "algorithm", "variant", "mode", "task")
        self.boxes = []
        for index, label in enumerate(
            (
                "Use-Case",
                "Algorithm",
                "RL algorithm / variant",
                "Operating mode",
                "Task",
            )
        ):
            ttk.Label(panel, text=label).grid(row=index + 2, column=0, sticky="w", padx=(0, 20), pady=4)
            box = ttk.Combobox(panel, state="readonly", width=58)
            box.grid(row=index + 2, column=1, sticky="ew", pady=4)
            box.bind("<<ComboboxSelected>>", lambda _event, level=index: self.refresh(level + 1))
            self.boxes.append(box)
        ttk.Label(panel, text="Evaluation scenario").grid(row=7, column=0, sticky="w", padx=(0, 20), pady=4)
        self.scenario_box = ttk.Combobox(panel, state="disabled", width=58)
        self.scenario_box.grid(row=7, column=1, sticky="ew", pady=4)
        self.scenario_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh(len(self.fields)))
        self.hint = tk.StringVar(value="Only implemented combinations are available.")
        ttk.Label(panel, textvariable=self.hint, wraplength=980).grid(
            row=8, column=0, columnspan=2, sticky="w", pady=10
        )
        self.tabs = ttk.Notebook(panel)
        self.tabs.grid(row=9, column=0, columnspan=2, sticky="nsew")
        self.texts = []
        for title in ("Parameter overview", "Script (source)", "JSON (defaults)", "Output"):
            text = scrolledtext.ScrolledText(self.tabs, wrap="word", font=("Consolas", 10), state="disabled")
            self.tabs.add(text, text=title)
            self.texts.append(text)
        self.input_value = tk.StringVar()
        entry = ttk.Entry(panel, textvariable=self.input_value)
        entry.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        entry.bind("<Return>", lambda _event: self.send_input())
        self.send_button = ttk.Button(
            panel, text="Send input to experiment (e.g. LIVE)", command=self.send_input, state="disabled"
        )
        self.send_button.grid(row=11, column=0, columnspan=2, sticky="w", pady=4)
        self.status = tk.StringVar(value="Ready. Review the selection and parameters, then start.")
        ttk.Label(panel, textvariable=self.status, wraplength=760).grid(row=12, column=0, sticky="w", pady=8)
        self.start_button = ttk.Button(panel, text="Start experiment", command=self.start)
        self.start_button.grid(row=12, column=1, sticky="e")
        self.stop_button = ttk.Button(panel, text="Stop run", command=self.stop, state="disabled")
        self.stop_button.grid(row=13, column=1, sticky="e")
        self.refresh(0)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)

    def refresh(self, start: int) -> None:
        candidates = EXPERIMENTS
        for index, (field, box) in enumerate(zip(self.fields, self.boxes, strict=True)):
            options = list(dict.fromkeys(getattr(item, field) for item in candidates))
            if index >= start:
                box.configure(values=options)
                if box.get() not in options:
                    box.set(options[0])
            candidates = [item for item in candidates if getattr(item, field) == box.get()]
        self.current = candidates[0]
        scenario_name = None
        if supports_scenario_selection(self.current):
            scenario_options = [SCENARIO_DEFAULTS, *available_scenarios()]
            self.scenario_box.configure(values=scenario_options, state="readonly")
            if self.scenario_box.get() not in scenario_options:
                self.scenario_box.set(SCENARIO_DEFAULTS)
            if self.scenario_box.get() != SCENARIO_DEFAULTS:
                scenario_name = self.scenario_box.get()
        else:
            self.scenario_box.configure(values=[SCENARIO_DEFAULTS], state="disabled")
            self.scenario_box.set(SCENARIO_DEFAULTS)
        try:
            contents = preview(self.current, scenario_name)
        except (OSError, ValueError, SyntaxError, StopIteration) as exc:
            self.start_button.configure(state="disabled")
            contents = (f"Could not load preview: {exc}", "", "")
        else:
            self.start_button.configure(state="normal")
        for widget, content in zip(self.texts, contents, strict=False):
            self.replace_text(widget, content)
        self.hint.set("Only existing combinations. " + self.current.note)

    @staticmethod
    def replace_text(widget: Any, content: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("end", content)
        widget.configure(state="disabled")

    def start(self) -> None:
        if self.process is not None or self.current is None:
            return
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        command = [sys.executable, "-u", str(ROOT / "main.py"), "--run", self.current.key]
        scenario_name = self.scenario_box.get()
        if supports_scenario_selection(self.current) and scenario_name != SCENARIO_DEFAULTS:
            command.extend(["--scenario", scenario_name])
        if self.current.algorithm.startswith("MPC"):
            self.stop_directory = tempfile.TemporaryDirectory(prefix="eta-launcher-stop-")
            self.stop_file = Path(self.stop_directory.name) / "request"
            self.stop_file.write_text("", encoding="ascii")
            command.extend(["--stop-file", str(self.stop_file)])
        try:
            self.process = subprocess.Popen(
                command,
                cwd=ROOT,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                **experiment_process_options(),
            )
        except OSError as exc:
            self.clear_stop_file()
            self.messagebox.showerror("Start failed", str(exc))
            return
        self.processes = ExperimentProcesses(self.process.pid)
        self.finished_output = False
        self.stop_requested = False
        self.stop_count = 0
        self.replace_text(self.texts[3], "")
        selected_scenario = scenario_name if scenario_name != SCENARIO_DEFAULTS else "experiment defaults"
        self.append_output(f"Start: {self.current.module}\nScenario: {selected_scenario}\n\n")
        self.tabs.select(3)
        self.input_value.set("")
        for box in self.boxes:
            box.configure(state="disabled")
        self.scenario_box.configure(state="disabled")
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.send_button.configure(state="normal")
        self.status.set("Running: " + self.current.key + " · Prompts appear in Output.")
        threading.Thread(target=self.read_output, args=(self.process,), daemon=True).start()

    def stop(self) -> None:
        if self.process is None or self.stopping:
            return
        if (
            self.current is not None
            and self.current.mode == LIVE
            and not self.stop_requested
            and not self.messagebox.askyesno(
                "Stop live run",
                "Interrupt the live run with Ctrl+C and wait for existing cleanup? "
                "The experiment determines which plant actions are reset. "
                "This does not guarantee a safe shutdown of the plant.",
                default="no",
            )
        ):
            return
        self.stopping = True
        self.stop_requested = True
        self.stop_button.configure(state="disabled")
        self.status.set("Ctrl+C requested. Waiting for interruption and existing cleanup ...")
        self.append_output("\nStop requested (Ctrl+C). Waiting for existing cleanup without forced termination.\n")
        if os.name == "nt":
            self.append_output(
                "If the experiment is waiting for input, send an empty input "
                "to let the pending read return and process the interruption.\n"
            )
        targets = self.processes.living() if self.processes is not None else None
        threading.Thread(target=self.stop_worker, args=(self.process, targets), daemon=True).start()

    def stop_worker(self, process: subprocess.Popen[str], targets: list[Any] | None = None) -> None:
        try:
            if self.stop_file is not None:
                self.stop_count += 1
                pending = self.stop_file.with_suffix(".pending")
                pending.write_text(str(self.stop_count), encoding="ascii")
                pending.replace(self.stop_file)
            interrupt_experiment(process, targets)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            self.stop_results.put(str(exc))
        else:
            self.stop_results.put(None)

    def clear_stop_file(self) -> None:
        if self.stop_directory is not None:
            self.stop_directory.cleanup()
        self.stop_directory = None
        self.stop_file = None

    def check_stop_result(self) -> None:
        if not self.stopping:
            return
        try:
            error = self.stop_results.get_nowait()
        except queue.Empty:
            return
        self.stopping = False
        self.stop_button.configure(state="normal", text="Send Ctrl+C again")
        if error is not None:
            self.append_output(f"\nStop failed: {error}\n")
            self.status.set("Stop failed. See Output; you can try again.")
            self.stop_button.configure(state="normal")
            self.send_button.configure(state="normal")
        else:
            self.status.set("Ctrl+C sent. Still running? Press again if needed; this may interrupt cleanup.")

    def append_output(self, text: str) -> None:
        terminal_output(text)
        widget = self.texts[3]
        widget.configure(state="normal")
        widget.insert("end", text)
        if int(widget.index("end-1c").split(".")[0]) > 5000:
            widget.delete("1.0", "1000.0")
        widget.see("end")
        widget.configure(state="disabled")

    def read_output(self, process: subprocess.Popen[str]) -> None:
        try:
            if process.stdout is not None:
                # Read prompts without a trailing newline as well as ordinary log lines.
                for character in iter(lambda: process.stdout.read(1), ""):
                    self.events.put(character)
        finally:
            self.events.put(None)

    def poll(self) -> None:
        self.check_stop_result()
        living = self.processes.living() if self.processes is not None else []
        output = []
        for _ in range(20000):
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            if event is None:
                self.finished_output = True
            else:
                output.append(event)
        if output:
            self.append_output("".join(output))
        if self.process is not None and self.process.poll() is not None and living and not self.stopping:
            self.status.set(f"Main process exited; {len(living)} subprocess(es) still active. Stop remains available.")
        if (
            self.process is not None
            and not living
            and not self.stopping
            and self.finished_output
            and self.process.poll() is not None
        ):
            code = self.process.returncode
            for stream in (self.process.stdin, self.process.stdout):
                if stream:
                    stream.close()
            self.process = None
            self.processes = None
            self.clear_stop_file()
            self.status.set(
                "Experiment finished." if code == 0 else f"Experiment failed (exit code {code}). See Output."
            )
            if self.stop_requested:
                self.status.set(f"Run ended after Ctrl+C request (exit code {code}). See cleanup output above.")
            self.append_output(f"\n{self.status.get()}\n")
            for box in self.boxes:
                box.configure(state="readonly")
            self.send_button.configure(state="disabled")
            self.stop_button.configure(state="disabled", text="Stop run")
            self.refresh(0)
        self.root.after(100, self.poll)

    def send_input(self) -> None:
        if self.process is None or self.process.poll() is not None or self.process.stdin is None:
            return
        try:
            self.process.stdin.write(self.input_value.get() + "\n")
            self.process.stdin.flush()
        except OSError as exc:
            self.messagebox.showerror("Input failed", str(exc))
        self.input_value.set("")

    def close(self) -> None:
        if self.process is not None:
            self.messagebox.showinfo(
                "Experiment running",
                "Please use 'Stop run' first "
                "or wait for the experiment to finish. "
                "You can minimize the window. Closing it would disconnect input and output; "
                "forced termination does not ensure a safe plant shutdown, "
                "especially during live operation.",
            )
            return
        self.root.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--list",
        action="store_true",
        help="List available experiments without importing them.",
    )
    group.add_argument(
        "--run", choices=[item.key for item in EXPERIMENTS], help="Run an experiment directly in the terminal."
    )
    group.add_argument("--interrupt", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--stop-file", type=Path, help=argparse.SUPPRESS)
    parser.add_argument(
        "--scenario",
        choices=available_scenarios(),
        help="Override the configuration of an HNHT simulation evaluation with a named scenario.",
    )
    args = parser.parse_args()
    if args.stop_file is not None and (not args.run or not experiment_by_key(args.run).algorithm.startswith("MPC")):
        parser.error("--stop-file is only supported for MPC runs.")
    if args.scenario is not None and (not args.run or not supports_scenario_selection(experiment_by_key(args.run))):
        parser.error("--scenario is only supported for HNHT simulation evaluations.")
    if args.list:
        for item in EXPERIMENTS:
            sys.stdout.write(
                f"{item.key}: {item.use_case} | {item.algorithm} | {item.variant} | {item.mode} | {item.task}\n"
            )
    elif args.interrupt is not None:
        if os.name != "nt" or args.interrupt <= 0:
            parser.error("--interrupt requires a positive process ID on Windows.")
        windows_ctrl_c(args.interrupt)
    elif args.run:
        run_with_stop_requests(experiment_by_key(args.run), args.stop_file, args.scenario)
    else:
        try:
            import tkinter as tk  # noqa: PLC0415 - keep terminal mode usable without Tk.
        except ImportError:
            parser.exit(
                1,
                "Tkinter is missing. Install Python with Tcl/Tk, or use --list and --run.\n",
            )
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            parser.exit(1, f"Could not open the UI: {exc}\nAlternatively, use --list and --run.\n")
        Launcher(root)
        root.mainloop()


if __name__ == "__main__":
    main()
