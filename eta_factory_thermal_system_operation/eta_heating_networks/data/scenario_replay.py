"""Offline frozen historical-day variants. No ETA-Ctrl, controller or FMU execution."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT

BUILDER_VERSION = "1.1.0"
DEFAULT_MANIFEST = Path(__file__).parent / "scenario_manifests" / "revision-a-v1.json"
CORRECTION_PROTOCOL_PATH = DEFAULT_MANIFEST.with_name("revision-a-ambient-correction-v1.json")
EXPECTED_CORRECTION_PROTOCOL = {
    "schema_version": 1,
    "protocol_id": "REVISION-A-AMBIENT-2025-02-12-v1",
    "protocol_version": 1,
    "scenario_design_id": "MAS-PAPER-REVISION-A-2026-10-19-v1",
    "scientific_content_sha256": "78b739f3e134af2fd50a7453b45312c5cd764bb487fa2987dbf0c572d8038284",
    "source_sha256": "9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048",
    "whitelist_reference": "ambient_correction.events in unchanged revision-a-v1.json",
    "ambient_fmu_variable": "T_ambient",
    "reference_absolute_tolerance_c": 1e-12,
    "reference_relative_tolerance": 0.0,
    "interpolation_anchors": "approved_interpolation_value_c; validate observed anchors independently",
    "method": "linear interpolation between fixed approved anchor values",
    "expected_changed_cells": 6,
}
ORIGINAL_DATA_HASHES = {
    "S1": "59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4",
    "S2": "a5d760929306acd923c164e214271c4b02a33810c97018d86cd6a9cfad32762d",
    "S3": "84bfc0fa50a0dc4ccd8c6e71e5ed74c4716f6e6f2e72c7fdcf836b9fe3c00538",
}
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
MINUTES_PER_DAY = 1440
SCENARIO_MINUTES = 10080
EPISODE_SECONDS = 604800
TRANSFORMATION = "Historical-day selection and time-axis concatenation only; all non-time CSV fields unchanged"
MAPPING_FIELDS = [
    "scenario_design_id",
    "scenario_id",
    "data_variant",
    "sample_index",
    "synthetic_time_s",
    "synthetic_timestamp_utc",
    "source_timestamp_utc",
    "source_date_europe_berlin",
    "source_local_timestamp_europe_berlin",
    "source_day_position",
    "is_evaluation",
]


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def scientific_digest(payload: dict[str, Any]) -> str:
    scientific = {key: value for key, value in payload.items() if key != "transfer_provenance"}
    encoded = json.dumps(scientific, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        _require(key not in result, f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _validate_manifest(payload: dict[str, Any]) -> None:
    _require(type(payload["schema_version"]) is int and payload["schema_version"] == 1, "Unsupported manifest schema")
    _require(bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", payload["scenario_design_id"])), "Invalid design identity")
    provenance = payload["transfer_provenance"]
    for key in ("original_file_sha256", "scientific_content_sha256"):
        _require(bool(re.fullmatch(r"[a-f0-9]{64}", provenance[key])), f"Invalid provenance {key}")
    _require(provenance["scientific_content_sha256"] == scientific_digest(payload), "Frozen scientific content changed")
    _require(
        payload["statuses"]["scientific_input_design"] == "ACCEPTED FOR IMPLEMENTATION", "Input design not accepted"
    )
    _require(
        payload["statuses"]["physical_simulation_validity"] == "NOT YET VERIFIED", "Not an FMU validation artifact"
    )
    source = payload["source"]
    _require(bool(re.fullmatch(r"[a-f0-9]{64}", source["sha256"])), "Invalid source SHA256")
    _require(bool(re.fullmatch(r"[a-f0-9]{40}", source["commit"])), "Invalid source reference commit")
    relative = Path(source["csv"])
    _require(not relative.is_absolute() and ".." not in relative.parts, "Source CSV must be repository-relative")
    _require(source["time_column"] == "Time (UTC)" and source["timezone"] == "UTC", "Unsupported source clock")
    _require(source["separator"] == ";" and source["decimal"] == ",", "Unsupported source CSV dialect")
    _require(
        source["cadence_s"] == 60 and source["copy_all_historical_columns"] is True, "Minute preservation required"
    )
    _require(
        source["original_file_mutable"] is False and source["rerun_preprocessing"] is False, "Immutable source required"
    )
    policies = payload["policies"]
    expected_policies = {
        "production_min_hours": 4,
        "nonproduction_hours": 0,
        "source_year": 2025,
        "unique_source_days": 21,
        "s1_envelope": "original V2 broad",
        "s2_envelope": "original V2 broad",
        "s3_injection_quantile": 0.15,
        "s3_injection_dominance_min": 0.75,
        "reselect_or_reorder_allowed": False,
        "load_scaling_or_smoothing_allowed": False,
        "preserve_historical_modes_and_routing": True,
    }
    _require(all(policies[key] == value for key, value in expected_policies.items()), "Unsupported scientific policy")
    scenarios = payload["scenarios"]
    _require(set(scenarios) == {"S1", "S2", "S3"}, "Manifest must declare S1, S2 and S3")
    days = []
    for scenario in ("S1", "S2", "S3"):
        selected = scenarios[scenario]["source_days_utc"]
        _require(isinstance(selected, list) and len(selected) == 7, "Each scenario needs ordered 5+2 days")
        for day in selected:
            parsed = date.fromisoformat(day)
            _require(parsed.isoformat() == day and parsed.year == 2025, "Source days must be canonical 2025 UTC dates")
        days.extend(selected)
    _require(len(set(days)) == 21, "The 21 source days must be unique")
    time = payload["time_contract"]
    expected_time = {
        "original_samples_per_day": MINUTES_PER_DAY,
        "evaluation_samples_per_scenario": SCENARIO_MINUTES,
        "evaluation_duration_s": EPISODE_SECONDS,
        "controller_sampling_time_s": 180,
        "resets_at_source_day_boundaries": False,
        "padding_counted_as_measurement": False,
    }
    _require(all(time[key] == value for key, value in expected_time.items()), "Unsupported time/count contract")
    _require(time["required_sidecar_fields"] == MAPPING_FIELDS, "Unsupported source-to-synthetic mapping schema")
    origin = datetime.fromisoformat(time["synthetic_origin_utc_proposal"])
    _require(
        origin.utcoffset() == timedelta(0) and origin.time().isoformat() == "00:00:00", "Origin must be UTC midnight"
    )
    _require(payload["data_variants"] == ["ORIGINAL", "CORRECTED_AMBIENT"], "Unsupported variant declaration")


def load_manifest(path: Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    """Validate the transferred frozen declaration; never execute correction/training sections."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
        _validate_manifest(payload)
    except (KeyError, TypeError, AttributeError, OverflowError) as error:
        raise ValueError(f"Malformed scenario manifest: {error}") from error
    return payload


def scenario_input_mapping() -> list[dict[str, str]]:
    """Read actual experiment mappings, including its existing electrical-column rename."""
    experiment = HEATING_NETWORKS_ROOT / "experiments" / "mbc"
    config = json.loads((experiment / "config.json").read_text(encoding="utf-8"))
    rename = config["settings"]["scenario_files"][0]["rename_cols"]
    original_names = {new: old for old, new in rename.items()}
    with (experiment / "state_variables.csv").open(encoding="utf-8-sig", newline="") as handle:
        return [
            {
                "state_name": row["name"],
                "source_column": original_names.get(row["scenario_id"], row["scenario_id"]),
                "scenario_id": row["scenario_id"],
                "fmu_variable": row["ext_id"] if row["is_ext_input"] == "True" else "",
                "scenario_scale_mult": row["scenario_scale_mult"],
                "ext_scale_mult": row["ext_scale_mult"],
            }
            for row in csv.DictReader(handle, delimiter=";")
            if row["from_scenario"] == "True"
        ]


def _numeric_row(header: list[str], row: list[str], timestamp: str) -> dict[str, float]:
    _require(len(row) == len(header), f"Malformed source row at {timestamp}")
    values = {}
    for name, token in zip(header, row, strict=True):
        if name == "Time (UTC)":
            continue
        value = float(token.replace(",", "."))
        _require(math.isfinite(value), f"Nonfinite source value: {name} at {timestamp}")
        if name.endswith("_on_off") or name in {
            "bproductionmodeactivated",
            "bheatingmodeactivated",
            "bsetstatusonalgorithm",
        }:
            _require(value in (0, 1), f"Invalid historical mode: {name} at {timestamp}")
        values[name] = value
    return values


def _read_days(source: Path, manifest: dict[str, Any]) -> tuple[list[str], dict[str, list[list[str]]]]:
    _require(sha256(source) == manifest["source"]["sha256"], "Original source SHA256 mismatch")
    days = {day: [] for scenario in manifest["scenarios"].values() for day in scenario["source_days_utc"]}
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=";")
        header = next(reader, None)
        _require(bool(header), "Empty source CSV")
        _require(len(set(header)) == len(header), "Duplicate source column")
        required = {row["source_column"] for row in scenario_input_mapping()} | {
            "Time (UTC)",
            "bproductionmodeactivated",
        }
        _require(required.issubset(header), f"Missing mapped source columns: {sorted(required - set(header))}")
        time_index = header.index("Time (UTC)")
        for row in reader:
            _require(len(row) == len(header), "Malformed historical source CSV row")
            timestamp = row[time_index]
            if timestamp[:10] in days:
                days[timestamp[:10]].append(row)
    production_hours = {}
    for day, rows in days.items():
        _require(len(rows) == MINUTES_PER_DAY, f"{day}: expected exactly 1440 minute samples, found {len(rows)}")
        start = datetime.fromisoformat(day).replace(tzinfo=UTC)
        production = 0.0
        for minute, row in enumerate(rows):
            expected = (start + timedelta(minutes=minute)).strftime(TIME_FORMAT)
            _require(row[time_index] == expected, f"{day}: irregular/duplicate/missing minute at {expected}")
            production += _numeric_row(header, row, expected)["bproductionmodeactivated"]
        production_hours[day] = production / 60
    for scenario in manifest["scenarios"].values():
        for position, day in enumerate(scenario["source_days_utc"]):
            valid = production_hours[day] >= 4 if position < 5 else production_hours[day] == 0
            _require(valid, f"{day}: operating mode violates 5+2 production classification")
    _require(sha256(source) == manifest["source"]["sha256"], "Original source changed while reading")
    return header, days


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _write_scenario(
    output: Path, scenario_id: str, manifest: dict[str, Any], header: list[str], days: dict[str, list[list[str]]]
) -> dict[str, Any]:
    origin = datetime.fromisoformat(manifest["time_contract"]["synthetic_origin_utc_proposal"])
    berlin = ZoneInfo("Europe/Berlin")
    time_index = header.index("Time (UTC)")
    payload, mapping = [], []
    mapping_header = manifest["time_contract"]["required_sidecar_fields"]
    for position, day in enumerate(manifest["scenarios"][scenario_id]["source_days_utc"], 1):
        for row in days[day]:
            index = len(payload)
            timestamp = origin + timedelta(minutes=index)
            original = datetime.strptime(row[time_index], TIME_FORMAT).replace(tzinfo=UTC)
            copied = row.copy()
            copied[time_index] = timestamp.strftime(TIME_FORMAT)
            payload.append(copied)
            mapping.append(
                [
                    manifest["scenario_design_id"],
                    scenario_id,
                    "ORIGINAL",
                    str(index),
                    str(index * 60),
                    timestamp.isoformat(),
                    original.isoformat(),
                    original.astimezone(berlin).date().isoformat(),
                    original.astimezone(berlin).isoformat(),
                    str(position),
                    "True",
                ]
            )
    _require(len(payload) == SCENARIO_MINUTES, "Scenario must contain exactly 10080 samples")
    data_file, mapping_file = output / f"{scenario_id}.csv", output / f"{scenario_id}_time_mapping.csv"
    _write_csv(data_file, header, payload)
    _write_csv(mapping_file, mapping_header, mapping)
    return {
        "scenario_id": scenario_id,
        "ordered_source_dates_utc": manifest["scenarios"][scenario_id]["source_days_utc"],
        "sample_count": len(payload),
        "first_synthetic_timestamp_utc": origin.isoformat(),
        "last_synthetic_timestamp_utc": (origin + timedelta(minutes=SCENARIO_MINUTES - 1)).isoformat(),
        "nominal_episode_end_exclusive_utc": (origin + timedelta(seconds=EPISODE_SECONDS)).isoformat(),
        "nominal_episode_duration_s": EPISODE_SECONDS,
        "terminal_observation_created": False,
        "data_file": data_file.name,
        "data_sha256": sha256(data_file),
        "time_mapping_file": mapping_file.name,
        "time_mapping_sha256": sha256(mapping_file),
    }


def _load_correction_protocol(manifest: dict[str, Any]) -> tuple[dict[str, Any], bytes]:
    encoded = CORRECTION_PROTOCOL_PATH.read_bytes()
    protocol = json.loads(encoded, object_pairs_hook=_unique_object)
    _require(protocol == EXPECTED_CORRECTION_PROTOCOL, "Unexpected correction protocol/version")
    _require(
        type(protocol["protocol_version"]) is int and type(protocol["schema_version"]) is int,
        "Unexpected correction protocol/version",
    )
    _require(
        manifest["schema_version"] == 1
        and manifest["scenario_design_id"] == protocol["scenario_design_id"]
        and scientific_digest(manifest) == protocol["scientific_content_sha256"]
        and manifest["source"]["sha256"] == protocol["source_sha256"],
        "Correction requires the exact approved Revision A scientific manifest",
    )
    return protocol, encoded


def _bundle_hashes(directory: Path) -> dict[str, str]:
    return {p.name: sha256(p) for p in sorted(directory.iterdir()) if p.is_file()}


def _verify_original_bundle(directory: Path, manifest: dict[str, Any]) -> dict[str, str]:
    _require(directory.is_dir(), "Existing ORIGINAL reference bundle is required; never regenerate it implicitly")
    metadata = json.loads((directory / "provenance.json").read_text(encoding="utf-8"))
    baseline_manifest = load_manifest(directory / "source_manifest.json")
    _require(
        scientific_digest(baseline_manifest) == scientific_digest(manifest), "ORIGINAL source-day mapping mismatch"
    )
    _require(
        metadata["data_variant"] == "ORIGINAL"
        and metadata["correction_status"] == "ORIGINAL_UNMODIFIED"
        and metadata["original_input_sha256"] == manifest["source"]["sha256"]
        and metadata["manifest_sha256"] == sha256(directory / "source_manifest.json"),
        "Invalid ORIGINAL reference provenance",
    )
    _require([row["scenario_id"] for row in metadata["scenarios"]] == ["S1", "S2", "S3"], "Invalid ORIGINAL scenarios")
    for record in metadata["scenarios"]:
        scenario = record["scenario_id"]
        _require(
            record["sample_count"] == SCENARIO_MINUTES
            and record["ordered_source_dates_utc"] == manifest["scenarios"][scenario]["source_days_utc"]
            and record["data_file"] == f"{scenario}.csv"
            and record["time_mapping_file"] == f"{scenario}_time_mapping.csv",
            "ORIGINAL source-day mapping/count mismatch",
        )
        _require(
            sha256(directory / record["data_file"]) == record["data_sha256"] == ORIGINAL_DATA_HASHES[scenario],
            f"Existing ORIGINAL {scenario} hash differs from Phase 2A; investigate without overwriting",
        )
        _require(
            sha256(directory / record["time_mapping_file"]) == record["time_mapping_sha256"],
            "ORIGINAL time mapping hash mismatch",
        )
    return _bundle_hashes(directory)


def _checked_temperature(rows: dict[str, list[str]], timestamp: str, column: int, expected: float) -> float:
    _require(timestamp in rows, f"Missing approved source timestamp/anchor: {timestamp}")
    actual = float(rows[timestamp][column].replace(",", "."))
    _require(
        math.isclose(actual, expected, rel_tol=0.0, abs_tol=1e-12),
        f"Unexpected original ambient value/anchor at {timestamp}: {actual!r}",
    )
    return actual


def _prepare_ambient_derivative(
    manifest: dict[str, Any], header: list[str], days: dict[str, list[list[str]]]
) -> tuple[dict[str, list[list[str]]], list[dict[str, Any]], bytes]:
    """Validate every target/anchor before changing an independent copy of the loaded rows."""
    protocol, protocol_bytes = _load_correction_protocol(manifest)
    channels = [row for row in scenario_input_mapping() if row["fmu_variable"] == protocol["ambient_fmu_variable"]]
    _require(len(channels) == 1, "Missing/ambiguous FMU ambient mapping")
    column = channels[0]["source_column"]
    _require(column == manifest["ambient_correction"]["field"], "Ambient source mapping mismatch")
    ambient_index, time_index = header.index(column), header.index("Time (UTC)")
    source_day = manifest["ambient_correction"]["original_source_date"]
    _require(source_day in days, "Missing approved correction source day")
    rows = {row[time_index]: row for row in days[source_day]}
    _require(len(rows) == len(days[source_day]), "Duplicate correction source timestamp")
    owners = [
        (scenario, selection["source_days_utc"].index(source_day))
        for scenario, selection in manifest["scenarios"].items()
        if source_day in selection["source_days_utc"]
    ]
    _require(owners == [("S2", 3)], "Unexpected correction source-day mapping")
    origin = datetime.fromisoformat(manifest["time_contract"]["synthetic_origin_utc_proposal"])
    audit = []
    for event in manifest["ambient_correction"]["events"]:
        anchors = event["anchors"]
        observed = [
            _checked_temperature(
                rows,
                datetime.fromisoformat(a["timestamp_utc"]).strftime(TIME_FORMAT),
                ambient_index,
                a["expected_observed_value_c"],
            )
            for a in anchors
        ]
        left, right = [datetime.fromisoformat(a["timestamp_utc"]) for a in anchors]
        for stamp, expected, approved in zip(
            event["original_timestamps_utc"],
            event["expected_original_values_c"],
            event["approved_derived_values_c"],
            strict=True,
        ):
            timestamp = datetime.fromisoformat(stamp)
            key = timestamp.strftime(TIME_FORMAT)
            before = _checked_temperature(rows, key, ambient_index, expected)
            fraction = (timestamp - left).total_seconds() / (right - left).total_seconds()
            _require(0 < fraction < 1, "Correction must be strictly inside its fixed anchors")
            low, high = [a["approved_interpolation_value_c"] for a in anchors]
            corrected = low + fraction * (high - low)
            _require(corrected == approved and corrected != before, "Unexpected interpolated correction value")
            minute = 3 * MINUTES_PER_DAY + timestamp.hour * 60 + timestamp.minute
            audit.append(
                {
                    "scenario_id": "S2",
                    "variant_id": "CORRECTED_AMBIENT",
                    "protocol_id": protocol["protocol_id"],
                    "protocol_version": protocol["protocol_version"],
                    "event_id": event["id"],
                    "source_timestamp_utc": stamp,
                    "synthetic_timestamp_utc": (origin + timedelta(minutes=minute)).isoformat(),
                    "synthetic_time_s": minute * 60,
                    "ambient_column": column,
                    "original_stored_token": rows[key][ambient_index],
                    "original_value_c": before,
                    "corrected_value_c": corrected,
                    "delta_c": corrected - before,
                    "anchor_timestamps_utc": [a["timestamp_utc"] for a in anchors],
                    "observed_anchor_values_c": observed,
                    "approved_interpolation_anchor_values_c": [low, high],
                    "method": protocol["method"],
                    "original_source_sha256": manifest["source"]["sha256"],
                }
            )
    _require(
        len(audit) == 6 and len({row["source_timestamp_utc"] for row in audit}) == 6, "Exactly six corrections required"
    )
    derived = {day: [row.copy() for row in values] for day, values in days.items()}
    replacements = {datetime.fromisoformat(row["source_timestamp_utc"]).strftime(TIME_FORMAT): row for row in audit}
    for row in derived[source_day]:
        if row[time_index] in replacements:
            row[ambient_index] = str(replacements[row[time_index]]["corrected_value_c"]).replace(".", ",")
    return derived, audit, protocol_bytes


def _read_csv_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter=";")
        return next(reader), list(reader)


def _verify_ambient_derivative(output: Path, original: Path, audit: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare every generated cell to ORIGINAL, not just the cells the transformer reports."""
    expected = {(row["scenario_id"], row["synthetic_time_s"] // 60, row["ambient_column"]) for row in audit}
    differences = set()
    for scenario in ("S1", "S2", "S3"):
        header, baseline = _read_csv_rows(original / f"{scenario}.csv")
        derived_header, derived = _read_csv_rows(output / f"{scenario}.csv")
        _require(
            header == derived_header and len(baseline) == len(derived) == SCENARIO_MINUTES,
            "Variant schema/count mismatch",
        )
        for index, (before, after) in enumerate(zip(baseline, derived, strict=True)):
            _require(len(before) == len(after) == len(header), "Malformed variant CSV row")
            differences.update(
                (scenario, index, name) for name, a, b in zip(header, before, after, strict=True) if a != b
            )
        _require(
            (original / f"{scenario}_time_mapping.csv").read_bytes()
            == (output / f"{scenario}_time_mapping.csv").read_bytes(),
            "Variant source-to-synthetic mapping changed",
        )
    _require(
        differences == expected and len(differences) == 6, "Non-whitelisted cell changed or approved correction missing"
    )
    _, corrected = _read_csv_rows(output / "S2.csv")
    column = header.index(audit[0]["ambient_column"])
    for record in audit:
        _require(
            float(corrected[record["synthetic_time_s"] // 60][column].replace(",", ".")) == record["corrected_value_c"],
            "Generated value differs from correction audit",
        )
        record["generated_output_sha256"] = sha256(output / "S2.csv")
    return {
        "changed_cells": 6,
        "no_non_whitelisted_cells_changed": True,
        "no_other_columns_changed": True,
        "source_timestamps_and_order_match": True,
        "time_mapping_reference_variant": "ORIGINAL",
    }


def build_scenarios(
    manifest_path: Path = DEFAULT_MANIFEST,
    *,
    source_path: Path | None = None,
    output_dir: Path | None = None,
    variant: str = "ORIGINAL",
    original_dir: Path | None = None,
) -> Path:
    """Create a new named bundle; corrected data require the unchanged Phase 2A reference."""
    _require(variant in ("ORIGINAL", "CORRECTED_AMBIENT"), "Unsupported data variant")
    _require(variant != "ORIGINAL" or original_dir is None, "ORIGINAL does not use a reference bundle")
    manifest_path = Path(manifest_path).resolve()
    manifest_bytes = manifest_path.read_bytes()
    manifest = load_manifest(manifest_path)
    source = Path(source_path or HEATING_NETWORKS_ROOT.parent.parent / manifest["source"]["csv"]).resolve()
    output = Path(
        output_dir or HEATING_NETWORKS_ROOT / "data/generated_scenarios" / manifest["scenario_design_id"] / variant
    ).resolve()
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing destination: {output}")
    header, days = _read_days(source, manifest)
    _require(manifest_path.read_bytes() == manifest_bytes, "Manifest changed while reading")
    input_mapping = scenario_input_mapping()
    if variant == "CORRECTED_AMBIENT":
        _load_correction_protocol(manifest)
        original = Path(original_dir or output.parent / "ORIGINAL").resolve()
        original_hashes = _verify_original_bundle(original, manifest)
        days, audit, protocol_bytes = _prepare_ambient_derivative(manifest, header, days)
    # Validate everything before creating output. The manifest is published last as the completion marker.
    output.mkdir(parents=True, exist_ok=False)
    with (output / "source_manifest.json").open("xb") as handle:
        handle.write(manifest_bytes)
    records = [_write_scenario(output, scenario, manifest, header, days) for scenario in ("S1", "S2", "S3")]
    provenance = {
        "builder_version": BUILDER_VERSION,
        "builder_source_sha256": sha256(Path(__file__)),
        "manifest_identity": manifest["scenario_design_id"],
        "manifest_schema_version": manifest["schema_version"],
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "scientific_policy_version": manifest["policies"]["version"],
        "transfer_provenance": manifest["transfer_provenance"],
        "source_csv": manifest["source"]["csv"],
        "original_input_sha256": manifest["source"]["sha256"],
        "original_column_schema": header,
        "value_preservation": (
            "Original CSV field tokens and column order preserved except Time (UTC); consumer infers dtypes"
        ),
        "scenario_input_mapping": input_mapping,
        "fmu_scenario_input_count": sum(bool(row["fmu_variable"]) for row in input_mapping),
        "transformation_summary": TRANSFORMATION,
        "data_variant": "ORIGINAL",
        "correction_status": "ORIGINAL_UNMODIFIED",
        "correction_applied": False,
        "synthetic_origin_status": "OFFLINE TECHNICAL ANCHOR ONLY - RUNTIME NOT VALIDATED",
        "physical_simulation_validity": "NOT YET VERIFIED",
        "forecast_runtime_causality": "CONTRACT TO BE VALIDATED",
        "resampling_performed": False,
        "simulation_executed": False,
        "scenarios": records,
    }
    if variant == "CORRECTED_AMBIENT":
        checks = _verify_ambient_derivative(output, original, audit)
        with (output / "correction_audit.json").open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(audit, indent=2, allow_nan=False) + "\n")
        with (output / "correction_protocol.json").open("xb") as handle:
            handle.write(protocol_bytes)
        _require(_bundle_hashes(original) == original_hashes, "ORIGINAL bundle changed during derivation")
        provenance.update(
            {
                "data_variant": variant,
                "correction_status": "APPROVED_SIX_SAMPLE_AMBIENT_DERIVATIVE",
                "correction_applied": True,
                "transformation_summary": TRANSFORMATION + "; exactly six approved ambient cells interpolated",
                "value_preservation": (
                    "All ORIGINAL fields unchanged except six approved t_amb cells; mapping files unchanged"
                ),
                "physical_simulation_validity": "NOT YET VALIDATED",
                "forecast_runtime_causality": "NOT YET VALIDATED",
                "correction_protocol": json.loads(protocol_bytes),
                "correction_audit_sha256": sha256(output / "correction_audit.json"),
                "correction_protocol_sha256": sha256(output / "correction_protocol.json"),
                "original_bundle_file_hashes": original_hashes,
                "per_scenario_original_sha256": ORIGINAL_DATA_HASHES,
                "derivative_checks": checks,
            }
        )
    _require(sha256(source) == manifest["source"]["sha256"], "Original source changed during generation")
    with (output / "provenance.json").open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(provenance, indent=2, allow_nan=False) + "\n")
    if variant == "CORRECTED_AMBIENT":
        # Detached receipt covers provenance too, without putting any hash inside its own input bytes.
        checksums = "".join(f"{digest}  {name}\n" for name, digest in _bundle_hashes(output).items())
        with (output / "SHA256SUMS").open("x", encoding="ascii", newline="\n") as handle:
            handle.write(checksums)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--source", type=Path, help="Existing historical CSV; its approved hash is mandatory")
    parser.add_argument("--output-dir", type=Path, help="New bundle directory, must not already exist")
    parser.add_argument("--variant", choices=("ORIGINAL", "CORRECTED_AMBIENT"), default="ORIGINAL")
    parser.add_argument("--original-dir", type=Path, help="Existing Phase 2A ORIGINAL reference for corrected variant")
    args = parser.parse_args()
    output = build_scenarios(
        args.manifest,
        source_path=args.source,
        output_dir=args.output_dir,
        variant=args.variant,
        original_dir=args.original_dir,
    )
    print(output)  # noqa: T201


if __name__ == "__main__":
    main()
