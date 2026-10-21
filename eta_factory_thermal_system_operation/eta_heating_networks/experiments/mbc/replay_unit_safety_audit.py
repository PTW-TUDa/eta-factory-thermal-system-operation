"""Phase 2F: read-only unit/safety audit of existing physical evidence; no execution route."""

from __future__ import annotations

import argparse
import inspect
import json
import subprocess
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd
from eta_ctrl.envs import BaseEnv, StateConfig
from eta_ctrl.simulators import FMUSimulator
from eta_ctrl.timeseries.scenario_manager import ScenarioManager
from fmpy.fmi2 import FMU2Slave

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_analysis import (
    ROOT,
    require,
    sha256,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import (
    ReplayScenarioManager,
    load_replay_dataset,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_safety_analysis import (
    authorization_review,
    hnlt_peak_review,
    hp_energy_review,
    timing_review,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_unit_trace import (
    capture_inputs,
    compiled_metadata,
    input_trace,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week_analysis import (
    DEFAULT_RUN,
    audit_provenance,
    audit_settlements,
    load_week,
)

REPOSITORY = ROOT.parent.parent


def git_read(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPOSITORY, check=True, capture_output=True, text=True).stdout.strip()


def protected_hashes() -> dict:
    paths = [REPOSITORY / path for path in git_read("ls-files").splitlines()]
    paths += [path for path in (ROOT / "data").rglob("*") if path.is_file()]
    for directory in (ROOT / "results").glob("replay*"):
        if directory.is_dir():
            paths += [path for path in directory.rglob("*") if path.is_file()]
    return {str(path.relative_to(REPOSITORY)): sha256(path) for path in sorted(set(paths))}


def scaling_cases(dataset) -> pd.DataFrame:
    full = StateConfig.from_file(ROOT, "experiments/mbc/state_variables.csv")
    var = full.vars["fHeatFlowRate_UnderfloorHeating"]
    variables, _ = compiled_metadata()
    manager = ReplayScenarioManager(dataset)
    rows = []
    for label, changes in (
        ("actual_default", {}),
        ("scenario_mult_1000_copy", {"scenario_scale_mult": 1000}),
        ("external_mult_1000_copy", {"ext_scale_mult": 1000}),
        ("external_mult_0p001_copy", {"ext_scale_mult": 0.001}),
    ):
        changed = var.model_copy(update=changes)
        state, captured = capture_inputs(manager, [changed], variables)
        rows.append(
            {
                "case": label,
                "source_kw": manager.scenarios[var.scenario_id].iloc[0],
                "scenario_scale_mult": changed.scenario_scale_mult,
                "ext_scale_mult": changed.ext_scale_mult,
                "state_value": state[var.name],
                "offline_FMI_number": captured[var.ext_id],
                "effect": "Offline StateVar copy only; actual configuration unchanged",
            }
        )
    return pd.DataFrame(rows)


def scenario_impact(dataset) -> pd.DataFrame:
    rows = []
    columns = ["underfloor_heating_thermal_load", "inner_capillary_tube_mats_thermal_load"]
    for variant in ("ORIGINAL", "CORRECTED_AMBIENT"):
        for scenario in dataset.manifest["scenarios"]:
            path = dataset.directory.parent / variant / f"{scenario}.csv"
            frame = pd.read_csv(path, sep=";", decimal=",", usecols=columns)
            for signal in columns:
                rows.append(
                    {
                        "scenario": scenario,
                        "variant": variant,
                        "signal": signal,
                        "nonzero_minutes": int(frame[signal].abs().gt(1e-10).sum()),
                        "maximum_abs_kw": float(frame[signal].abs().max()),
                        "file_sha256": sha256(path),
                        "shared_contract": "Same model-specific load path; source day selection unchanged",
                    }
                )
    return pd.DataFrame(rows)


def scientific_impact() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "evidence": "Frozen source days / minute payloads / ambient derivative",
                "status": "RETAIN",
                "qualification": "Independent of physical interface audit; no reselection or edits",
                "destination": "Private methodology: frozen Revision A design and provenance",
            },
            {
                "evidence": "Persistence causality / product identity / terminal exactly-once tests",
                "status": "RETAIN",
                "qualification": "Valid software/information evidence, not physical load correctness",
                "destination": "EFTSO technical contracts; private experimental information policy",
            },
            {
                "evidence": "S1 weekly temperatures / efficiency / cost / physical forecast benefit",
                "status": "BLOCKED",
                "qualification": "Diagnostic-only pending unit contract and physical validity review",
                "destination": "Private model validation, experiment register and threats to validity",
            },
            {
                "evidence": "Existing 30-minute S1/S2/S3 and 24.5-hour S1 physical checks",
                "status": "QUALIFY",
                "qualification": "Execution results retained; not physical validation of nonzero UFH/ICTM load scaling",
                "destination": "EFTSO validation note; private historical evidence classification",
            },
            {
                "evidence": "Ordinary coupled MBC evaluations using the same interface",
                "status": "REVIEW",
                "qualification": "Not introduced by replay; validity depends on affected load activity",
                "destination": "EFTSO model-specific unit contract and private simulation assumptions",
            },
            {
                "evidence": "Authorization and HP accounting",
                "status": "QUALIFY",
                "qualification": "Composite controller with local safety; HP cold ledger is not an independent meter",
                "destination": "Private control architecture, metric boundaries, discussion and limitations",
            },
        ]
    )


def _json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(type(value).__name__)


def analyze(directory: Path) -> Path:
    before = protected_hashes()
    run = load_week(directory)
    dataset = load_replay_dataset(run.report["scenario"], run.report["variant"])
    causal = audit_provenance(run)
    financial, _ = audit_settlements(run)
    trace, fmu = input_trace(run, dataset)
    authorization, tables = authorization_review(run, dataset)
    hp, hp_table, hp_periods = hp_energy_review(run)
    peak, context = hnlt_peak_review(run, dataset)
    tables.update(
        input_unit_trace=trace,
        scaling_cases=scaling_cases(dataset),
        hp_energy=hp_table,
        hp_periods=hp_periods,
        profile_timing=timing_review(run),
        hnlt_peak_context=context,
        scenario_impact=scenario_impact(dataset),
        scientific_impact=scientific_impact(),
    )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    output = ROOT / "results/unit_safety_audit" / f"audit_{stamp}_{uuid4().hex[:8]}"
    output.mkdir(parents=True, exist_ok=False)
    for name, table in tables.items():
        table.to_csv(output / f"{name}.csv", index=False)
    for name, data in (("integrity_before", before), ("compiled_FMU", fmu)):
        (output / f"{name}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_unit_audit_plots import (  # noqa: PLC0415
        save_plots,
    )

    save_plots(run, tables, output, peak["time_s"])
    tracked = git_read("ls-files").splitlines()
    evidence_paths = [
        Path(inspect.getfile(cls)) for cls in (BaseEnv, StateConfig, ScenarioManager, FMUSimulator, FMU2Slave)
    ]
    evidence_paths += [Path(inspect.getfile(ReplayScenarioManager))]
    status = {
        "unit_contract": "ERROR CONFIRMED in visible Modelica/source contract; original binary internals NOT VERIFIED",
        "factor_1000": "STRONG STATIC EVIDENCE internally; Python-to-FMI numbers VERIFIED BY OFFLINE TEST",
        "compiled_fmu_provenance": "INCOMPLETE",
        "algorithm_authorization": authorization["classification"],
        "heat_pump_energy_balance": hp["classification"],
        "scientific_reference": "BLOCKED",
        "git": {
            "head": git_read("rev-parse", "HEAD"),
            "branch": git_read("branch", "--show-current"),
            "working_tree": git_read("status", "--short"),
            "tracked_files": len(tracked),
        },
        "run_directory": str(directory),
        "run_execution_git": run.report["git"],
        "versions": {name: version(name) for name in ("eta-ctrl", "fmpy")},
        "current_dependency_source_sha256": {str(path): sha256(path) for path in evidence_paths},
        "original_dependency_source_hashes": "NOT RECORDED; versions match, exact installed source build not attested",
        "source_since_fmu_commit_diff": git_read(
            "diff", "cc7e6cc", "HEAD", "--stat", "--", str((ROOT.parent / "simulation_models").relative_to(REPOSITORY))
        ),
        "authorization": authorization,
        "hp": hp,
        "hnlt_peak": peak,
        "causality": causal,
        "market": financial,
        "physics_contract_failures": trace.loc[~trace.visible_contract_ok, "agent"].unique().tolist(),
        "source_unit_evidence": "Declared project kW contract and preprocessing rename/sign path; "
        "original PLC calibration and raw pre-export unit certificate unavailable",
        "effective_scaling_equation": "state=(manager+ext_add)*ext_mult; FMI=state/ext_mult-ext_add; "
        "scenario_scale_mult is not consumed on the inspected installed path",
        "no_native_fmu_execution": True,
        "no_training": True,
    }
    after = protected_hashes()
    require(before == after, "Protected original data, source or previous results changed")
    status["protected_files_unchanged"] = len(before)
    (output / "integrity_after.json").write_text(json.dumps(after, indent=2), encoding="utf-8")
    (output / "audit.json").write_text(
        json.dumps(status, indent=2, default=_json_default, allow_nan=False), encoding="utf-8"
    )
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    args = parser.parse_args(argv)
    output = analyze(args.run_dir)
    print(f"Read-only Phase 2F audit saved: {output}; scientific reference BLOCKED")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
