"""Offline input-boundary evidence using installed ETA-Ctrl methods, never native FMI."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
import zipfile
from types import MethodType, SimpleNamespace

import numpy as np
import pandas as pd
from eta_ctrl.envs import BaseEnv, StateConfig
from eta_ctrl.simulators import FMUSimulator
from eta_ctrl.timeseries.scenario_manager import ConfigCsvScenario, CsvScenarioManager
from fmpy.fmi2 import FMU2Slave

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_analysis import (
    INPUT_SIGNALS,
    ROOT,
    require,
    sha256,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import ReplayScenarioManager

MODEL_ROOT = ROOT.parent / "simulation_models/ETAFactoryThemalSupplySystems"
INTERNAL_LOADS = {
    "StaticHeatingSystem": ("HNHT.HNHT_Consumer.Q_flow", "HNHT.kW_to_W3.k", "ThermalNetworks/HNHT.mo"),
    "CentralMachineHeatingSystem": ("HNHT.HNHT_Consumer.Q_flow", "HNHT.kW_to_W3.k", "ThermalNetworks/HNHT.mo"),
    "CentralMachineSupplySystem": ("HNLT.HNLT_Producer.Q_flow", "HNLT.kW_to_W2.k", "ThermalNetworks/HNLT.mo"),
    "CompressorSystem": ("HNLT.HNLT_Producer.Q_flow", "HNLT.kW_to_W2.k", "ThermalNetworks/HNLT.mo"),
    "UnderfloorHeatingSystem": ("HNLT_CN.UnderfloorHeating.Q_flow", None, "ThermalNetworks/HNLT_CN_simple.mo"),
    "InnerCapillaryTubeMatsSystem": (
        "HNLT_CN.InnerCapillaryTubeMats.Q_flow",
        None,
        "ThermalNetworks/HNLT_CN_simple.mo",
    ),
}


def compiled_metadata() -> tuple[dict, dict]:
    with zipfile.ZipFile(ROOT / "environment/eta_heating_networks.fmu") as archive:
        root = ET.fromstring(archive.read("modelDescription.xml"))
        sources = [name for name in archive.namelist() if name.startswith("sources/")]
    types = {item.get("name"): item[0].attrib for item in root.find("TypeDefinitions")}
    variables = {}
    for variable in root.find("ModelVariables"):
        real = variable[0]
        attributes = types.get(real.get("declaredType"), {}) | real.attrib
        variables[variable.get("name")] = {
            **variable.attrib,
            **attributes,
            "type": real.tag,
            "causality": variable.get("causality", "local"),
            "variability": variable.get("variability", "continuous"),
        }
    return variables, dict(root.attrib) | {"embedded_sources": sources, "source_revision": "NOT RECORDED"}


class RecordingFMI:
    """A terminal recorder, not an FMU instance or physical simulator."""

    def __init__(self):
        self.captured = {}
        self.component = None

    def setReal(self, refs, values):  # noqa: N802
        FMU2Slave.setReal(self, refs, values)

    def fmi2SetReal(self, component, refs, count, values):  # noqa: N802
        self.captured.update({int(refs[index]): float(values[index]) for index in range(count)})


def capture_inputs(manager, state_vars, variables: dict, *, step: int = 0) -> tuple[dict, dict]:
    """Run actual scenario-state and setter assembly, ending at a Python recorder."""
    config = StateConfig(*state_vars)
    env = SimpleNamespace(state_config=config, scenario_manager=manager, state={}, n_steps=step, _scenario_offset=0)
    BaseEnv.set_scenario_state(env)
    assembled = BaseEnv.get_external_inputs(env)
    require(set(assembled).issubset(variables), "Unknown FMI input mapping")
    require(all(variables[name]["causality"] == "input" for name in assembled), "Mapping is not an FMI input")
    require(all(variables[name]["type"] == "Real" for name in assembled), "Non-Real thermal power input")
    recorder = RecordingFMI()
    wrapper = SimpleNamespace(
        model_vars_names=list(variables),
        _model_vars={name: {"ref": int(var["valueReference"]), "type": "real"} for name, var in variables.items()},
        fmu=recorder,
    )
    wrapper._validate_names = MethodType(FMUSimulator._validate_names, wrapper)
    FMUSimulator.set_values(wrapper, assembled)
    captured = {name: recorder.captured[int(variables[name]["valueReference"])] for name in assembled}
    require(assembled == captured, "FMI recorder differs from assembled inputs")
    return {name: value.item() for name, value in env.state.items()}, captured


def required_multiplier(source_unit: str | None, target_unit: str | None) -> float:
    factors = {"W": 1.0, "kW": 1000.0}
    require(source_unit in factors and target_unit in factors, "Unknown/missing power-unit metadata")
    return factors[source_unit] / factors[target_unit]


def validate_multiplier(actual: float, expected: float) -> None:
    require(
        np.isclose(actual, expected, rtol=0, atol=1e-12), f"Unit-contract violation: {actual:g}, required {expected:g}"
    )


def ordinary_manager(dataset):
    settings = json.loads((ROOT / "experiments/mbc/config.json").read_text())["settings"]
    config = ConfigCsvScenario(**settings["scenario_files"][0], scenarios_path=ROOT / "data")
    first = pd.Timestamp(min(dataset.source_mapping.source_timestamp_utc)).tz_localize(None).floor("D")
    last = pd.Timestamp(max(dataset.source_mapping.source_timestamp_utc)).tz_localize(None).ceil("D")
    return CsvScenarioManager(
        [config],
        start_time=first.to_pydatetime(),
        end_time=last.to_pydatetime(),
        total_time=(last - first).total_seconds(),
        resample_time=180,
        use_random_time_slice=False,
    )


def input_trace(run, dataset) -> tuple[pd.DataFrame, dict]:
    variables, provenance = compiled_metadata()
    full = StateConfig.from_file(ROOT, "experiments/mbc/state_variables.csv")
    by_name = {agent["name"]: agent for agent in run.config["agents"]}
    state_vars = [
        full.vars[by_name[name]["config"]["base_config"]["env_inputs"]["fHeatEnergy"]] for name in INPUT_SIGNALS
    ]
    replay, ordinary = ReplayScenarioManager(dataset), ordinary_manager(dataset)
    source_path = ROOT.parent.parent / dataset.manifest["source"]["csv"]
    source = pd.read_csv(
        source_path, sep=";", decimal=",", float_precision="round_trip", usecols=["Time (UTC)", *INPUT_SIGNALS.values()]
    ).set_index("Time (UTC)")
    rows = []
    for agent, signal in INPUT_SIGNALS.items():
        state_var = next(var for var in state_vars if var.scenario_id == signal)
        internal, gain, model_file = INTERNAL_LOADS[agent]
        require(state_var.ext_id in variables and internal in variables, f"Unknown input/internal mapping for {agent}")
        model = MODEL_ROOT / model_file
        effective = run.report["effective_initial_fmu_parameters"]
        visible_gain = float(effective.get(gain, variables[gain]["start"])) if gain else 1.0
        if gain is None:
            component = internal.split(".")[1]
            require(
                f"connect({component}.Q_flow, {state_var.ext_id})" in model.read_text(), "Source connection changed"
            )
        for tag, step in (("first", 0), ("peak_applied", int(replay.scenarios[signal].abs().to_numpy().argmax()))):
            elapsed = step * 180
            stamp = pd.Timestamp(dataset.source_mapping.iloc[elapsed // 60].source_timestamp_utc).tz_localize(None)
            original = float(source.loc[stamp.strftime("%Y-%m-%d %H:%M:%S"), signal])
            replay_value = float(dataset.minute_data.iloc[elapsed // 60][signal])
            require(original == replay_value, "Original source and replay differ")
            for context, manager, index in (
                ("replay", replay, step),
                (
                    "ordinary_historical",
                    ordinary,
                    int((stamp.to_pydatetime() - ordinary.start_time).total_seconds() / 180),
                ),
            ):
                state, fmi = capture_inputs(manager, state_vars, variables, step=index)
                manager_value = float(manager.get_scenario_state_var(index, state_var)[0])
                expected = required_multiplier("kW", variables[internal].get("unit"))
                rows.append(
                    {
                        "agent": agent,
                        "context": context,
                        "sample": tag,
                        "synthetic_time_s": elapsed,
                        "source_timestamp_utc": stamp.tz_localize("UTC").isoformat(),
                        "source_column": signal,
                        "source_unit_contract": "kW",
                        "source_sign": "signed injection",
                        "source_value": original,
                        "replay_value": replay_value,
                        "manager_value": manager_value,
                        "state_name": state_var.name,
                        "state_value": state[state_var.name],
                        "scenario_scale_add": state_var.scenario_scale_add,
                        "scenario_scale_mult": state_var.scenario_scale_mult,
                        "ext_scale_add": state_var.ext_scale_add,
                        "ext_scale_mult": state_var.ext_scale_mult,
                        "fmi_input": state_var.ext_id,
                        "fmi_unit": variables[state_var.ext_id].get("unit"),
                        "fmi_causality": variables[state_var.ext_id]["causality"],
                        "fmi_variability": variables[state_var.ext_id]["variability"],
                        "fmi_value_reference": int(variables[state_var.ext_id]["valueReference"]),
                        "same_reference_names": " | ".join(
                            name
                            for name, variable in variables.items()
                            if variable["valueReference"] == variables[state_var.ext_id]["valueReference"]
                        ),
                        "offline_setReal_value": fmi[state_var.ext_id],
                        "internal_variable": internal,
                        "internal_unit": variables[internal].get("unit"),
                        "internal_value_reference": int(variables[internal]["valueReference"]),
                        "internal_causality": variables[internal]["causality"],
                        "internal_variability": variables[internal]["variability"],
                        "visible_internal_gain": visible_gain,
                        "required_kw_to_internal_multiplier": expected,
                        "conversion_gain_overridden_at_initialization": gain in effective if gain else False,
                        "visible_contract_ok": bool(visible_gain == expected),
                        "inferred_internal_value": fmi[state_var.ext_id] * visible_gain,
                        "required_internal_value": original * expected,
                        "modelica_file": model_file,
                        "modelica_sha256": sha256(model),
                        "boundary_evidence": "VERIFIED BY OFFLINE TEST: installed ETA-Ctrl to recorder, not native FMI",
                        "internal_evidence": "STRONG STATIC INFERENCE: exact FMU source linkage incomplete",
                    }
                )
    provenance.update(
        classification="COMPILED FMU PROVENANCE INCOMPLETE",
        source_path=str(source_path),
        source_sha256=sha256(source_path),
        ordinary_audit_clock="Original source timestamps; read-only loading window extended to cover selected days",
        input_unit_missing=[var.ext_id for var in state_vars if not variables[var.ext_id].get("unit")],
        evidence_note="No original-run raw FMI setter capture and no embedded source revision/equations",
    )
    return pd.DataFrame(rows), provenance
