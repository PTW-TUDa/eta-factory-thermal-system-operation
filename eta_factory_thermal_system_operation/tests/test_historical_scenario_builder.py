"""Independent original-row comparisons; no FMU, MAS execution, preprocessing or fitting."""

from __future__ import annotations

import copy
import csv
import hashlib
import json
from datetime import UTC, datetime, timedelta
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.data.scenario_replay import (
    build_scenarios,
    load_manifest,
    scenario_input_mapping,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.mbc_interface import (
    SCENARIO_SIGNALS,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT

SOURCE_HASH = "9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048"
EXPECTED_DAYS = {
    "S1": ["2025-02-11", "2025-09-08", "2025-09-01", "2025-10-06", "2025-06-02", "2025-05-05", "2025-05-06"],
    "S2": ["2025-03-18", "2025-01-15", "2025-01-14", "2025-02-12", "2025-02-03", "2025-01-20", "2025-02-16"],
    "S3": ["2025-05-08", "2025-06-03", "2025-06-25", "2025-08-27", "2025-07-11", "2025-04-07", "2025-04-08"],
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter=";")
        return next(reader), list(reader)


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def write_manifest(path, payload):
    # Independent digest computation: test mutations are explicit fixture declarations, not approved paper data.
    scientific = {k: v for k, v in payload.items() if k != "transfer_provenance"}
    encoded = json.dumps(scientific, sort_keys=True, separators=(",", ":")).encode()
    payload["transfer_provenance"]["scientific_content_sha256"] = hashlib.sha256(encoded).hexdigest()
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def original():
    path = HEATING_NETWORKS_ROOT / "data/ETAFactory_HNHT_HNLT_ScenarioData.csv"
    if not path.is_file():
        pytest.skip("External historical CSV not installed; actual-source integration tests unavailable")
    assert digest(path) == SOURCE_HASH
    selected = {day for days in EXPECTED_DAYS.values() for day in days}
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter=";")
        header = next(reader)
        index = header.index("Time (UTC)")
        rows = [row for row in reader if row[index][:10] in selected]
    return path, header, rows


@pytest.fixture(scope="module")
def bundle(original, tmp_path_factory):
    before = digest(original[0])
    output = build_scenarios(output_dir=tmp_path_factory.mktemp("offline-replay") / "ORIGINAL")
    assert digest(original[0]) == before
    return output


def test_transferred_manifest_exact_frozen_identity_and_provenance():
    manifest = load_manifest()
    actual = {s: row["source_days_utc"] for s, row in manifest["scenarios"].items()}
    assert actual == EXPECTED_DAYS
    assert len({d for days in actual.values() for d in days}) == 21
    assert manifest["source"]["sha256"] == SOURCE_HASH
    assert manifest["transfer_provenance"]["original_file_sha256"] == (
        "66a2c0cda0e3ff7f1290b9a4508fcd5e65f758cb141c71dee517c85e1856318b"
    )
    assert manifest["transfer_provenance"]["scientific_content_sha256"] == (
        "78b739f3e134af2fd50a7453b45312c5cd764bb487fa2987dbf0c572d8038284"
    )
    assert manifest["training"]["cutoff_utc"] == "2025-01-14T00:00:00+00:00"


@pytest.mark.parametrize(
    "change", ["duplicate", "wrong-year", "six-days", "schema", "policy", "origin", "mapping", "missing"]
)
def test_malformed_manifest_rejected(tmp_path, change):
    manifest = load_manifest()
    if change == "duplicate":
        manifest["scenarios"]["S1"]["source_days_utc"][0] = EXPECTED_DAYS["S2"][0]
    elif change == "wrong-year":
        manifest["scenarios"]["S1"]["source_days_utc"][0] = "2024-02-11"
    elif change == "six-days":
        manifest["scenarios"]["S1"]["source_days_utc"].pop()
    elif change == "schema":
        manifest["schema_version"] = True
    elif change == "policy":
        manifest["policies"]["production_min_hours"] = 3
    elif change == "origin":
        manifest["time_contract"]["synthetic_origin_utc_proposal"] = "2025-01-14T00:00:00+01:00"
    elif change == "mapping":
        manifest["time_contract"]["required_sidecar_fields"].pop()
    else:
        del manifest["source"]
    path = write_manifest(tmp_path / "bad.json", manifest)
    with pytest.raises(ValueError, match=r"Unsupported|unique|2025|5\+2|UTC|Malformed"):
        load_manifest(path)


def test_unrecorded_changes_duplicate_json_keys_and_truncated_json_rejected(tmp_path):
    path = tmp_path / "bad.json"
    manifest = load_manifest()
    manifest["scenarios"]["S1"]["source_days_utc"].reverse()
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="Frozen scientific content"):
        load_manifest(path)
    for text in ('{"schema_version":1,"schema_version":1}', '{"source":'):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match=r"Duplicate JSON key|Expecting"):
            load_manifest(path)


@pytest.mark.parametrize("scenario_id", ["S1", "S2", "S3"])
def test_output_is_exact_original_values_and_continuous_minute_mapping(original, bundle, scenario_id):
    _, original_header, original_rows = original
    time_index = original_header.index("Time (UTC)")
    by_time = {row[time_index]: row for row in original_rows}
    header, rows = read_csv(bundle / f"{scenario_id}.csv")
    map_header, mapping = read_csv(bundle / f"{scenario_id}_time_mapping.csv")
    assert header == original_header
    assert len(header) == 38
    assert len(rows) == len(mapping) == 10080
    origin = datetime(2025, 1, 14, tzinfo=UTC)
    for minute, (row, raw_map) in enumerate(zip(rows, mapping, strict=True)):
        entry = dict(zip(map_header, raw_map, strict=True))
        source = datetime.fromisoformat(EXPECTED_DAYS[scenario_id][minute // 1440]).replace(tzinfo=UTC)
        source += timedelta(minutes=minute % 1440)
        original_row = by_time[source.strftime("%Y-%m-%d %H:%M:%S")]
        assert row[:time_index] + row[time_index + 1 :] == original_row[:time_index] + original_row[time_index + 1 :]
        assert row[time_index] == (origin + timedelta(minutes=minute)).strftime("%Y-%m-%d %H:%M:%S")
        assert entry["source_timestamp_utc"] == source.isoformat()
        assert entry["synthetic_timestamp_utc"] == (origin + timedelta(minutes=minute)).isoformat()
        assert int(entry["sample_index"]) == minute
        assert int(entry["synthetic_time_s"]) == minute * 60
        assert int(entry["source_day_position"]) == minute // 1440 + 1
        assert entry["source_local_timestamp_europe_berlin"] == source.astimezone(ZoneInfo("Europe/Berlin")).isoformat()
        assert entry["source_date_europe_berlin"] == source.astimezone(ZoneInfo("Europe/Berlin")).date().isoformat()
    modes = header.index("bproductionmodeactivated")
    for day in range(7):
        production_hours = sum(float(row[modes].replace(",", ".")) for row in rows[day * 1440 : (day + 1) * 1440]) / 60
        assert production_hours >= 4 if day < 5 else production_hours == 0


def test_all_23_fmu_mappings_and_six_thermal_contracts_preserved(original, bundle):
    mapping = scenario_input_mapping()
    fmu_inputs = [row for row in mapping if row["fmu_variable"]]
    assert len(fmu_inputs) == 23
    with ZipFile(HEATING_NETWORKS_ROOT / "environment/eta_heating_networks.fmu") as archive:
        xml = ET.fromstring(archive.read("modelDescription.xml"))
    names = {node.attrib["name"] for node in xml.find("ModelVariables")}
    assert {row["fmu_variable"] for row in fmu_inputs}.issubset(names)
    header, _ = read_csv(bundle / "S1.csv")
    assert {row["source_column"] for row in mapping}.issubset(header)
    assert {item.scenario_id for item in SCENARIO_SIGNALS.values()}.issubset(header)
    assert any(
        row["scenario_id"] == "eta_without_hnht_hnlt_electric_power"
        and row["source_column"] == "eta_without_hnht_electric_power"
        for row in mapping
    )
    # Original-row equality above protects signs (including negative zero) independently of the builder.
    _, _, rows = original
    for name in (
        "static_heating_thermal_load",
        "underfloor_heating_thermal_load",
        "inner_capillary_tube_mats_thermal_load",
    ):
        values = [float(row[header.index(name)].replace(",", ".")) for row in rows]
        assert min(values) < 0


def test_metadata_hashes_endpoint_and_no_ambient_correction(bundle):
    metadata = json.loads((bundle / "provenance.json").read_text())
    assert metadata["original_input_sha256"] == SOURCE_HASH
    assert metadata["manifest_sha256"] == digest(bundle / "source_manifest.json")
    assert metadata["data_variant"] == "ORIGINAL"
    assert metadata["correction_status"] == "ORIGINAL_UNMODIFIED"
    assert metadata["correction_applied"] is False
    assert metadata["resampling_performed"] is False
    assert metadata["simulation_executed"] is False
    assert metadata["physical_simulation_validity"] == "NOT YET VERIFIED"
    for scenario in metadata["scenarios"]:
        assert scenario["data_sha256"] == digest(bundle / scenario["data_file"])
        assert scenario["time_mapping_sha256"] == digest(bundle / scenario["time_mapping_file"])
        assert scenario["sample_count"] == 10080
        assert scenario["nominal_episode_duration_s"] == 168 * 3600
        assert scenario["terminal_observation_created"] is False
        assert datetime.fromisoformat(scenario["nominal_episode_end_exclusive_utc"]) - datetime.fromisoformat(
            scenario["last_synthetic_timestamp_utc"]
        ) == timedelta(minutes=1)
    header, rows = read_csv(bundle / "S2.csv")
    assert rows[3 * 1440 + 14 * 60 + 33][header.index("t_amb")] == "0,0"


def test_repeated_generation_is_byte_identical_and_existing_output_refused(original, bundle, tmp_path):
    repeated = build_scenarios(output_dir=tmp_path / "second")
    expected = {p.name: p.read_bytes() for p in bundle.iterdir()}
    assert expected == {p.name: p.read_bytes() for p in repeated.iterdir()}
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        build_scenarios(output_dir=bundle)
    assert expected == {p.name: p.read_bytes() for p in bundle.iterdir()}


def test_wrong_hash_fails_before_output_creation(tmp_path):
    source = tmp_path / "wrong.csv"
    source.write_text("not approved historical data", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA256 mismatch"):
        build_scenarios(source_path=source, output_dir=tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "defect",
    [
        "missing-minute",
        "extra-minute",
        "irregular",
        "missing-day",
        "production",
        "nonproduction",
        "invalid-mode",
        "nonfinite",
        "missing-column",
        "duplicate-column",
    ],
)
def test_invalid_days_and_schema_rejected_even_with_explicit_fixture_hash(original, tmp_path, defect):  # noqa: PLR0912
    _, header, rows = original
    header, rows = header.copy(), copy.deepcopy(rows)
    timestamp = header.index("Time (UTC)")
    production = header.index("bproductionmodeactivated")
    day = EXPECTED_DAYS["S1"][0]
    indices = [i for i, row in enumerate(rows) if row[timestamp].startswith(day)]
    if defect == "missing-minute":
        rows.pop(indices[10])
    elif defect == "extra-minute":
        rows.insert(indices[10], rows[indices[10]].copy())
    elif defect == "irregular":
        rows[indices[10]][timestamp] = f"{day} 00:10:08"
    elif defect == "missing-day":
        rows = [row for row in rows if not row[timestamp].startswith(day)]
    elif defect == "production":
        for i in indices:
            rows[i][production] = "0"
    elif defect == "nonproduction":
        for row in rows:
            if row[timestamp].startswith(EXPECTED_DAYS["S1"][-1]):
                row[production] = "1"
    elif defect == "invalid-mode":
        rows[indices[10]][production] = "2"
    elif defect == "nonfinite":
        rows[indices[10]][header.index("t_amb")] = "nan"
    elif defect == "missing-column":
        header[header.index("t_amb")] = "wrong_ambient"
    else:
        header[header.index("t_amb")] = "compressor_thermal_load"
    source = tmp_path / "fixture.csv"
    write_csv(source, header, rows)
    manifest = load_manifest()
    manifest["source"]["sha256"] = digest(source)
    manifest["scenario_design_id"] = "TEST-FIXTURE-NOT-PAPER-DATA"
    manifest_path = write_manifest(tmp_path / "fixture.json", manifest)
    before = source.read_bytes()
    with pytest.raises(ValueError, match=r"1440|irregular|production|historical mode|Nonfinite|Missing|Duplicate"):
        build_scenarios(manifest_path, source_path=source, output_dir=tmp_path / "out")
    assert not (tmp_path / "out").exists()
    assert source.read_bytes() == before
