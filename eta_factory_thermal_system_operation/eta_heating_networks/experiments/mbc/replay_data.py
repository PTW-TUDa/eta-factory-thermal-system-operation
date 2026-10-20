"""Read-only verification and finite-horizon ETA-Ctrl ScenarioManager for Revision A."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from eta_ctrl import timeseries
from eta_ctrl.timeseries.scenario_manager import ConfigCsvScenario, ScenarioManager

from eta_factory_thermal_system_operation.eta_heating_networks.data import scenario_replay as builder
from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT

CONTROL_SECONDS = 180
CONTROL_STEPS = builder.EPISODE_SECONDS // CONTROL_SECONDS
CORRECTED_S2_HASH = "b60879d8bf7240c0282c182d9d25f7105570b59011007eae39d5edfb0a77e632"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


@dataclass
class ReplayDataset:
    scenario: str
    variant: str
    directory: Path
    manifest: dict[str, Any]
    provenance: dict[str, Any]
    minute_data: pd.DataFrame
    source_mapping: pd.DataFrame

    @property
    def path(self) -> Path:
        return self.directory / f"{self.scenario}.csv"

    @property
    def start(self) -> pd.Timestamp:
        return self.minute_data.index[0]


def _validate_correction_audit(audit: list[dict], manifest: dict) -> None:
    expected = [
        (event, stamp, before, after)
        for event in manifest["ambient_correction"]["events"]
        for stamp, before, after in zip(
            event["original_timestamps_utc"],
            event["expected_original_values_c"],
            event["approved_derived_values_c"],
            strict=True,
        )
    ]
    require(len(audit) == len(expected) == 6, "Exactly six audited corrections required")
    origin = pd.Timestamp(manifest["time_contract"]["synthetic_origin_utc_proposal"])
    source_day = manifest["ambient_correction"]["original_source_date"]
    position = manifest["scenarios"]["S2"]["source_days_utc"].index(source_day)
    for record, (event, stamp, before, after) in zip(audit, expected, strict=True):
        timestamp = pd.Timestamp(stamp)
        offset = position * 86400 + timestamp.hour * 3600 + timestamp.minute * 60
        checks = {
            "scenario_id": "S2",
            "variant_id": "CORRECTED_AMBIENT",
            "source_timestamp_utc": stamp,
            "synthetic_timestamp_utc": (origin + pd.Timedelta(seconds=offset)).isoformat(),
            "synthetic_time_s": offset,
            "ambient_column": manifest["ambient_correction"]["field"],
            "original_value_c": before,
            "corrected_value_c": after,
            "delta_c": after - before,
            "event_id": event["id"],
            "protocol_id": builder.EXPECTED_CORRECTION_PROTOCOL["protocol_id"],
            "protocol_version": 1,
            "anchor_timestamps_utc": [a["timestamp_utc"] for a in event["anchors"]],
            "observed_anchor_values_c": [a["expected_observed_value_c"] for a in event["anchors"]],
            "approved_interpolation_anchor_values_c": [a["approved_interpolation_value_c"] for a in event["anchors"]],
            "original_source_sha256": manifest["source"]["sha256"],
            "generated_output_sha256": CORRECTED_S2_HASH,
        }
        require(all(record[key] == value for key, value in checks.items()), "Correction audit/source mapping mismatch")


def _validate_bundle(directory: Path, manifest: dict, variant: str) -> dict:
    provenance = json.loads((directory / "provenance.json").read_text(encoding="utf-8"))
    require(provenance["data_variant"] == variant, "Requested variant differs from bundle provenance")
    require(
        provenance["manifest_identity"] == manifest["scenario_design_id"]
        and provenance["manifest_schema_version"] == 1
        and provenance["original_input_sha256"] == manifest["source"]["sha256"]
        and provenance["manifest_sha256"] == builder.sha256(directory / "source_manifest.json"),
        "Replay manifest/source provenance mismatch",
    )
    require(provenance["scenario_input_mapping"] == builder.scenario_input_mapping(), "Scenario input mapping changed")
    require(provenance["fmu_scenario_input_count"] == 23, "Expected 23 scenario-fed FMU inputs")
    require(
        provenance["simulation_executed"] is False and provenance["resampling_performed"] is False,
        "Bundle must be the unchanged offline minute archive",
    )
    if variant == "ORIGINAL":
        builder._verify_original_bundle(directory, manifest)
    else:
        builder._load_correction_protocol(manifest)
        reference = directory.parent / "ORIGINAL"
        require(
            builder._verify_original_bundle(reference, manifest) == provenance["original_bundle_file_hashes"],
            "ORIGINAL reference differs from derivative provenance",
        )
        protocol = directory / "correction_protocol.json"
        audit_path = directory / "correction_audit.json"
        require(
            builder.sha256(protocol) == provenance["correction_protocol_sha256"], "Correction protocol hash mismatch"
        )
        require(json.loads(protocol.read_text()) == builder.EXPECTED_CORRECTION_PROTOCOL, "Correction protocol changed")
        require(builder.sha256(audit_path) == provenance["correction_audit_sha256"], "Correction audit hash mismatch")
        audit = json.loads(audit_path.read_text())
        _validate_correction_audit(audit, manifest)
        require(
            provenance["correction_applied"] is True
            and provenance["correction_status"] == "APPROVED_SIX_SAMPLE_AMBIENT_DERIVATIVE",
            "Incorrect derivative provenance",
        )
        builder._verify_ambient_derivative(directory, reference, audit)
        receipt = (directory / "SHA256SUMS").read_text(encoding="ascii").splitlines()
        entries = [line.split("  ", 1) for line in receipt]
        require(all(len(entry) == 2 for entry in entries), "Malformed checksum receipt")
        recorded = {name: digest for digest, name in entries}
        actual = {name: digest for name, digest in builder._bundle_hashes(directory).items() if name != "SHA256SUMS"}
        require(len(recorded) == len(entries) and recorded == actual, "Bundle checksum receipt mismatch")
    require([r["scenario_id"] for r in provenance["scenarios"]] == ["S1", "S2", "S3"], "Invalid scenario records")
    for record in provenance["scenarios"]:
        scenario = record["scenario_id"]
        expected = (
            CORRECTED_S2_HASH
            if variant == "CORRECTED_AMBIENT" and scenario == "S2"
            else builder.ORIGINAL_DATA_HASHES[scenario]
        )
        require(
            record["data_file"] == f"{scenario}.csv" and record["time_mapping_file"] == f"{scenario}_time_mapping.csv",
            "Invalid bundle artifact names",
        )
        require(
            builder.sha256(directory / record["data_file"]) == record["data_sha256"] == expected,
            "Generated scenario data hash mismatch",
        )
        require(
            builder.sha256(directory / record["time_mapping_file"]) == record["time_mapping_sha256"],
            "Generated source mapping hash mismatch",
        )
        require(
            record["sample_count"] == 10080
            and record["nominal_episode_duration_s"] == 604800
            and record["ordered_source_dates_utc"] == manifest["scenarios"][scenario]["source_days_utc"]
            and record["terminal_observation_created"] is False,
            "Scenario coverage/day order changed",
        )
        origin = pd.Timestamp(manifest["time_contract"]["synthetic_origin_utc_proposal"])
        require(
            record["first_synthetic_timestamp_utc"] == origin.isoformat()
            and record["last_synthetic_timestamp_utc"] == (origin + pd.Timedelta(seconds=604740)).isoformat()
            and record["nominal_episode_end_exclusive_utc"] == (origin + pd.Timedelta(seconds=604800)).isoformat(),
            "Scenario endpoint provenance changed",
        )
    return provenance


def _validate_time_mapping(dataset: ReplayDataset) -> None:
    data, mapping = dataset.minute_data, dataset.source_mapping
    expected_index = pd.date_range(dataset.start, periods=10080, freq="min")
    require(data.index.equals(expected_index), "Synthetic timestamps missing, duplicate or out of order")
    require(list(mapping.columns) == builder.MAPPING_FIELDS and len(mapping) == 10080, "Invalid mapping schema/count")
    days = dataset.manifest["scenarios"][dataset.scenario]["source_days_utc"]
    source = [timestamp for day in days for timestamp in pd.date_range(day, periods=1440, freq="min", tz="UTC")]
    expected = {
        "scenario_design_id": [dataset.manifest["scenario_design_id"]] * 10080,
        "scenario_id": [dataset.scenario] * 10080,
        "data_variant": ["ORIGINAL"] * 10080,  # Both variants share this immutable coordinate reference.
        "sample_index": [str(i) for i in range(10080)],
        "synthetic_time_s": [str(i * 60) for i in range(10080)],
        "synthetic_timestamp_utc": [t.tz_localize("UTC").isoformat() for t in data.index],
        "source_timestamp_utc": [t.isoformat() for t in source],
        "source_date_europe_berlin": [t.tz_convert("Europe/Berlin").date().isoformat() for t in source],
        "source_local_timestamp_europe_berlin": [t.tz_convert("Europe/Berlin").isoformat() for t in source],
        "source_day_position": [str(i // 1440 + 1) for i in range(10080)],
        "is_evaluation": ["True"] * 10080,
    }
    require(
        mapping.equals(pd.DataFrame(expected, columns=builder.MAPPING_FIELDS)), "Source-to-synthetic mapping mismatch"
    )


def load_replay_dataset(
    scenario: str,
    variant: str,
    *,
    directory: Path | None = None,
    manifest_path: Path = builder.DEFAULT_MANIFEST,
    design_id: str = "MAS-PAPER-REVISION-A-2026-10-19-v1",
) -> ReplayDataset:
    require(scenario in ("S1", "S2", "S3") and variant in ("ORIGINAL", "CORRECTED_AMBIENT"), "Invalid replay selection")
    manifest = builder.load_manifest(manifest_path)
    require(
        manifest["scenario_design_id"] == design_id == builder.EXPECTED_CORRECTION_PROTOCOL["scenario_design_id"],
        "Unexpected replay manifest identity",
    )
    require(
        builder.scientific_digest(manifest) == builder.EXPECTED_CORRECTION_PROTOCOL["scientific_content_sha256"],
        "Replay requires the exact frozen scientific design",
    )
    directory = Path(directory or HEATING_NETWORKS_ROOT / "data/generated_scenarios" / design_id / variant).resolve()
    transferred = builder.load_manifest(directory / "source_manifest.json")
    require(
        builder.scientific_digest(transferred) == builder.scientific_digest(manifest), "Transferred manifest differs"
    )
    source = HEATING_NETWORKS_ROOT.parent.parent / manifest["source"]["csv"]
    require(builder.sha256(source) == manifest["source"]["sha256"], "Authoritative source hash mismatch")
    provenance = _validate_bundle(directory, manifest, variant)
    path = directory / f"{scenario}.csv"
    frame = pd.read_csv(path, sep=";", decimal=",", keep_default_na=False, float_precision="round_trip")
    schema = list(pd.read_csv(source, sep=";", nrows=0).columns)
    require(
        list(frame.columns) == provenance["original_column_schema"] == schema and len(schema) == 38,
        "Replay must preserve all 38 source columns",
    )
    frame.index = pd.DatetimeIndex(pd.to_datetime(frame.pop("Time (UTC)"), utc=True).dt.tz_localize(None))
    require(len(frame) == 10080 and np.isfinite(frame.to_numpy(dtype=float)).all(), "Invalid replay minute payload")
    origin = pd.Timestamp(manifest["time_contract"]["synthetic_origin_utc_proposal"]).tz_localize(None)
    require(frame.index[0] == origin, "Synthetic origin differs from manifest")
    mapping = pd.read_csv(directory / f"{scenario}_time_mapping.csv", sep=";", dtype=str, keep_default_na=False)
    dataset = ReplayDataset(scenario, variant, directory, manifest, provenance, frame, mapping)
    _validate_time_mapping(dataset)
    required = {r["source_column"] for r in builder.scenario_input_mapping()}
    require(required.issubset(frame.columns), "Missing mapped replay inputs")
    return dataset


class ReplayScenarioManager(ScenarioManager):
    """3360 existing 180-s ffill ticks, plus one observation-only terminal hold."""

    def __init__(self, dataset: ReplayDataset) -> None:
        self.dataset = dataset
        self.start_time = dataset.start.to_pydatetime()  # Naive UTC, matching DynamicObject's existing file clock.
        self.end_time = self.start_time + pd.Timedelta(seconds=604800)
        self.total_time, self.resample_time = 604800, 180
        config = json.loads((HEATING_NETWORKS_ROOT / "experiments/mbc/config.json").read_text())
        expected_hash = next(
            r["data_sha256"] for r in dataset.provenance["scenarios"] if r["scenario_id"] == dataset.scenario
        )
        require(builder.sha256(dataset.path) == expected_hash, "Replay payload changed after validation")
        file_config = config["settings"]["scenario_files"][0] | {"path": str(dataset.path)}
        require(
            file_config["interpolation_method"] == "ffill" and not file_config["scale_factors"],
            "Unexpected baseline resampling/scaling policy",
        )
        self.scenarios = timeseries.scenario_from_csv(
            [ConfigCsvScenario(**file_config, scenarios_path=dataset.directory)],
            start_time=self.start_time,
            end_time=self.start_time + pd.Timedelta(seconds=604620),
            resample_time=180,
        )
        require(
            self.scenarios.index.equals(dataset.minute_data.index[::3]), "Runtime does not match 180-s control ticks"
        )
        self.total_df_length = self.scenario_steps = CONTROL_STEPS
        require(builder.sha256(dataset.path) == expected_hash, "Replay payload changed during loading")

    def __repr__(self) -> str:
        return f"ReplayScenarioManager({self.dataset.scenario}, {self.dataset.variant}, 3360 ticks, terminal hold)"

    def _get_data(self, n_step: int, duration: int = 1, names: list[str] | None = None) -> dict[str, np.ndarray]:
        if type(n_step) is not int or type(duration) is not int or duration < 1 or n_step < 0:
            raise IndexError("Replay lookup requires nonnegative integer step and positive duration")
        terminal = n_step == CONTROL_STEPS and duration == 1
        if not terminal and n_step + duration > CONTROL_STEPS:
            raise IndexError("Replay lookup exceeds finite horizon; no future-profile extrapolation")
        columns = list(self.scenarios.columns) if names is None else names
        if not set(columns).issubset(self.scenarios.columns):
            raise KeyError("Unknown replay scenario column")
        start = CONTROL_STEPS - 1 if terminal else n_step
        return {name: self.scenarios[name].iloc[start : start + duration].to_numpy(copy=True) for name in columns}
