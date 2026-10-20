"""Offline ORIGINAL historical-day builder. No ETA-Ctrl, controller or FMU execution."""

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

BUILDER_VERSION = "1.0.0"
DEFAULT_MANIFEST = Path(__file__).parent / "scenario_manifests" / "revision-a-v1.json"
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


def build_scenarios(
    manifest_path: Path = DEFAULT_MANIFEST, *, source_path: Path | None = None, output_dir: Path | None = None
) -> Path:
    """Create a new ORIGINAL bundle; refuse existing destinations and never modify the source."""
    manifest_path = Path(manifest_path).resolve()
    manifest_bytes = manifest_path.read_bytes()
    manifest = load_manifest(manifest_path)
    source = Path(source_path or HEATING_NETWORKS_ROOT.parent.parent / manifest["source"]["csv"]).resolve()
    output = Path(
        output_dir or HEATING_NETWORKS_ROOT / "data/generated_scenarios" / manifest["scenario_design_id"] / "ORIGINAL"
    ).resolve()
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing destination: {output}")
    header, days = _read_days(source, manifest)
    _require(manifest_path.read_bytes() == manifest_bytes, "Manifest changed while reading")
    input_mapping = scenario_input_mapping()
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
    _require(sha256(source) == manifest["source"]["sha256"], "Original source changed during generation")
    with (output / "provenance.json").open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(provenance, indent=2, allow_nan=False) + "\n")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--source", type=Path, help="Existing historical CSV; its approved hash is mandatory")
    parser.add_argument("--output-dir", type=Path, help="New bundle directory, must not already exist")
    args = parser.parse_args()
    output = build_scenarios(args.manifest, source_path=args.source, output_dir=args.output_dir)
    print(output)  # noqa: T201


if __name__ == "__main__":
    main()
