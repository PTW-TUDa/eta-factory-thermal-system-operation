"""Offline derivative verification, including independent comparisons of every output cell."""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import shutil
from datetime import datetime, timedelta

import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.data import scenario_replay as replay
from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT

ORIGINAL_HASHES = {
    "S1": "59b20a657a5ac7e7d0d8d7e5a1c1f25bcb12353a3c5f28406398b3c208ad24a4",
    "S2": "a5d760929306acd923c164e214271c4b02a33810c97018d86cd6a9cfad32762d",
    "S3": "84bfc0fa50a0dc4ccd8c6e71e5ed74c4716f6e6f2e72c7fdcf836b9fe3c00538",
}
EXPECTED_CELLS = {
    "2025-02-12T14:09:00+00:00": (5.5194525718688965, 5.92, 310140),
    "2025-02-12T14:10:00+00:00": (2.4202051162719727, 5.92, 310200),
    "2025-02-12T14:32:00+00:00": (4.586900234222412, 6.0, 311520),
    "2025-02-12T14:33:00+00:00": (0.0, 6.0, 311580),
    "2025-02-12T14:34:00+00:00": (0.0, 6.0, 311640),
    "2025-02-12T14:35:00+00:00": (2.4446001052856445, 6.0, 311700),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(path):
    return {p.name: digest(p) for p in path.iterdir() if p.is_file()}


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter=";")
        return next(reader), list(reader)


def write_rows(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


@pytest.fixture(scope="module")
def source():
    path = HEATING_NETWORKS_ROOT / "data/ETAFactory_HNHT_HNLT_ScenarioData.csv"
    if not path.is_file():
        pytest.skip("External source CSV unavailable: real-data derivative tests cannot run")
    assert digest(path) == "9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048"
    return path


@pytest.fixture(scope="module")
def loaded(source):
    manifest = replay.load_manifest()
    header, days = replay._read_days(source, manifest)
    return manifest, header, days


@pytest.fixture(scope="module")
def original(source, tmp_path_factory):
    output = tmp_path_factory.mktemp("ambient-reference") / "ORIGINAL"
    replay.build_scenarios(output_dir=output)
    for scenario, expected in ORIGINAL_HASHES.items():
        assert digest(output / f"{scenario}.csv") == expected
    return output


@pytest.fixture(scope="module")
def corrected(original, source):
    before, source_hash = snapshot(original), digest(source)
    output = replay.build_scenarios(
        variant="CORRECTED_AMBIENT", original_dir=original, output_dir=original.parent / "CORRECTED_AMBIENT"
    )
    assert snapshot(original) == before
    assert digest(source) == source_hash
    return output


def test_default_original_backward_compatibility(original):
    assert {s: digest(original / f"{s}.csv") for s in ORIGINAL_HASHES} == ORIGINAL_HASHES
    assert not (original / "correction_audit.json").exists()
    meta = json.loads((original / "provenance.json").read_text())
    assert meta["data_variant"] == "ORIGINAL"
    assert meta["correction_applied"] is False


def test_all_output_cells_compared_independently_and_time_maps_byte_identical(original, corrected):
    differences = []
    for scenario in ("S1", "S2", "S3"):
        header, before = read_rows(original / f"{scenario}.csv")
        after_header, after = read_rows(corrected / f"{scenario}.csv")
        assert header == after_header
        assert len(header) == 38
        assert len(before) == len(after) == 10080
        _, mapping = read_rows(original / f"{scenario}_time_mapping.csv")
        with (original / f"{scenario}_time_mapping.csv").open(encoding="utf-8", newline="") as handle:
            metadata = list(csv.DictReader(handle, delimiter=";"))
        assert len(mapping) == 10080
        assert (original / f"{scenario}_time_mapping.csv").read_bytes() == (
            corrected / f"{scenario}_time_mapping.csv"
        ).read_bytes()
        for i, (a, b) in enumerate(zip(before, after, strict=True)):
            for name, av, bv in zip(header, a, b, strict=True):
                if av != bv:
                    differences.append(
                        (
                            scenario,
                            metadata[i]["source_timestamp_utc"],
                            name,
                            float(av.replace(",", ".")),
                            float(bv.replace(",", ".")),
                            int(metadata[i]["synthetic_time_s"]),
                        )
                    )
    expected = [
        ("S2", timestamp, "t_amb", before, after, offset)
        for timestamp, (before, after, offset) in EXPECTED_CELLS.items()
    ]
    assert differences == expected
    for scenario in ("S1", "S3"):
        assert digest(corrected / f"{scenario}.csv") == ORIGINAL_HASHES[scenario]


def test_exact_audit_six_rows_anchors_values_offsets_and_hashes(corrected):
    audit = json.loads((corrected / "correction_audit.json").read_text())
    assert len(audit) == 6
    assert [r["source_timestamp_utc"] for r in audit] == list(EXPECTED_CELLS)
    for i, row in enumerate(audit):
        before, after, offset = EXPECTED_CELLS[row["source_timestamp_utc"]]
        assert row["scenario_id"] == "S2"
        assert row["variant_id"] == "CORRECTED_AMBIENT"
        assert row["protocol_version"] == 1
        assert row["original_value_c"] == before
        assert float(row["original_stored_token"].replace(",", ".")) == before
        assert row["corrected_value_c"] == after
        assert row["delta_c"] == after - before
        assert row["synthetic_time_s"] == offset
        assert (
            row["synthetic_timestamp_utc"]
            == (datetime.fromisoformat("2025-01-14T00:00:00+00:00") + timedelta(seconds=offset)).isoformat()
        )
        assert row["observed_anchor_values_c"] == ([5.920000076293945] * 2 if i < 2 else [6.0] * 2)
        assert row["approved_interpolation_anchor_values_c"] == [after] * 2
        expected_anchors = ["14:08", "14:11"] if i < 2 else ["14:31", "14:36"]
        assert row["anchor_timestamps_utc"] == [f"2025-02-12T{clock}:00+00:00" for clock in expected_anchors]
        assert row["ambient_column"] == "t_amb"
        assert row["method"] == "linear interpolation between fixed approved anchor values"
        assert row["generated_output_sha256"] == digest(corrected / "S2.csv")
        assert row["original_source_sha256"] == "9db34d657daef9b8af24884282bed4a53ed27acd2624efb98c190c9d03b43048"


def test_provenance_integrity_and_no_circular_hash(original, corrected):
    metadata = json.loads((corrected / "provenance.json").read_text())
    assert metadata["data_variant"] == "CORRECTED_AMBIENT"
    assert metadata["physical_simulation_validity"] == "NOT YET VALIDATED"
    assert metadata["forecast_runtime_causality"] == "NOT YET VALIDATED"
    assert metadata["manifest_sha256"] == digest(corrected / "source_manifest.json")
    assert metadata["correction_audit_sha256"] == digest(corrected / "correction_audit.json")
    assert metadata["correction_protocol_sha256"] == digest(corrected / "correction_protocol.json")
    assert metadata["original_bundle_file_hashes"] == snapshot(original)
    assert metadata["per_scenario_original_sha256"] == ORIGINAL_HASHES
    assert metadata["derivative_checks"] == {
        "changed_cells": 6,
        "no_non_whitelisted_cells_changed": True,
        "no_other_columns_changed": True,
        "source_timestamps_and_order_match": True,
        "time_mapping_reference_variant": "ORIGINAL",
    }
    assert metadata["fmu_scenario_input_count"] == 23
    assert metadata["resampling_performed"] is False
    assert metadata["simulation_executed"] is False
    assert (original / "source_manifest.json").read_bytes() == (corrected / "source_manifest.json").read_bytes()
    for record in metadata["scenarios"]:
        assert record["sample_count"] == 10080
        assert record["data_sha256"] == digest(corrected / record["data_file"])
        assert record["time_mapping_sha256"] == digest(corrected / record["time_mapping_file"])
    assert "provenance_sha256" not in metadata
    receipt = dict(line.split("  ", 1)[::-1] for line in (corrected / "SHA256SUMS").read_text().splitlines())
    assert receipt == {p.name: digest(p) for p in corrected.iterdir() if p.is_file() and p.name != "SHA256SUMS"}


def test_deterministic_repetition_and_refusal_to_overwrite(original, corrected, tmp_path):
    before = snapshot(original)
    second = replay.build_scenarios(variant="CORRECTED_AMBIENT", original_dir=original, output_dir=tmp_path / "repeat")
    assert snapshot(second) == snapshot(corrected)
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        replay.build_scenarios(variant="CORRECTED_AMBIENT", original_dir=original, output_dir=corrected)
    assert snapshot(original) == before


def test_loaded_input_not_mutated(loaded):
    manifest, header, days = loaded
    before = copy.deepcopy(days)
    derived, audit, _ = replay._prepare_ambient_derivative(manifest, header, days)
    assert len(audit) == 6
    assert derived != days
    assert days == before


@pytest.mark.parametrize(
    "defect", ["target", "anchor", "rounded-anchor", "missing-target", "missing-anchor", "duplicate"]
)
def test_unexpected_values_anchors_or_timestamps_fail_closed(loaded, defect):
    manifest, header, source_days = loaded
    days = copy.deepcopy(source_days)
    time_col, ambient = header.index("Time (UTC)"), header.index("t_amb")
    target = next(row for row in days["2025-02-12"] if row[time_col].endswith("14:09:00"))
    anchor = next(row for row in days["2025-02-12"] if row[time_col].endswith("14:08:00"))
    if defect == "target":
        target[ambient] = "5,5"
    elif defect == "anchor":
        anchor[ambient] = "7,0"
    elif defect == "rounded-anchor":
        anchor[ambient] = "5,92"
    elif defect == "missing-target":
        days["2025-02-12"].remove(target)
    elif defect == "missing-anchor":
        days["2025-02-12"].remove(anchor)
    else:
        days["2025-02-12"].append(target.copy())
    before = copy.deepcopy(days)
    with pytest.raises(ValueError, match=r"Unexpected original|Missing approved|Duplicate"):
        replay._prepare_ambient_derivative(manifest, header, days)
    assert days == before


def test_tolerance_is_numerical_only_not_display_rounding(loaded):
    manifest, header, source_days = loaded
    days = copy.deepcopy(source_days)
    row = next(r for r in days["2025-02-12"] if r[header.index("Time (UTC)")].endswith("14:09:00"))
    row[header.index("t_amb")] = str(5.5194525718688965 + 5e-13).replace(".", ",")
    _, audit, _ = replay._prepare_ambient_derivative(manifest, header, days)
    assert audit[0]["corrected_value_c"] == 5.92
    row[header.index("t_amb")] = str(5.5194525718688965 + 5e-11).replace(".", ",")
    with pytest.raises(ValueError, match="Unexpected original"):
        replay._prepare_ambient_derivative(manifest, header, days)


@pytest.mark.parametrize(
    ("key", "value"), [("protocol_version", 2), ("schema_version", 2), ("reference_absolute_tolerance_c", 0.001)]
)
def test_unknown_protocol_version_or_relaxed_tolerance_rejected(loaded, monkeypatch, tmp_path, key, value):
    protocol = json.loads(replay.CORRECTION_PROTOCOL_PATH.read_text())
    protocol[key] = value
    path = tmp_path / "unapproved.json"
    path.write_text(json.dumps(protocol), encoding="utf-8")
    monkeypatch.setattr(replay, "CORRECTION_PROTOCOL_PATH", path)
    with pytest.raises(ValueError, match="Unexpected correction protocol/version"):
        replay._prepare_ambient_derivative(*loaded)


@pytest.mark.parametrize("defect", ["other-field", "timestamp", "mapping", "version"])
def test_re_fingerprinted_scientific_edits_do_not_expand_correction_capability(loaded, defect):
    manifest, header, days = copy.deepcopy(loaded)
    if defect == "other-field":
        manifest["ambient_correction"]["field"] = "gas_price_euro_per_kWh"
    elif defect == "timestamp":
        manifest["ambient_correction"]["events"][0]["original_timestamps_utc"][0] = "2025-02-12T14:12:00+00:00"
    elif defect == "mapping":
        manifest["scenarios"]["S2"]["source_days_utc"].reverse()
    else:
        manifest["schema_version"] = 2
    manifest["transfer_provenance"]["scientific_content_sha256"] = replay.scientific_digest(manifest)
    with pytest.raises(ValueError, match="exact approved Revision A"):
        replay._prepare_ambient_derivative(manifest, header, days)


@pytest.mark.parametrize(
    "defect", ["other-column", "other-ambient", "missing-correction", "wrong-corrected-value", "mapping", "row-count"]
)
def test_generated_full_cell_comparison_rejects_any_unauthorized_change(original, corrected, tmp_path, defect):
    output = tmp_path / "tampered"
    shutil.copytree(corrected, output)
    audit = json.loads((output / "correction_audit.json").read_text())
    path = output / "S2.csv"
    header, rows = read_rows(path)
    if defect == "other-column":
        rows[0][header.index("gas_price_euro_per_kWh")] = "999,0"
    elif defect == "other-ambient":
        rows[0][header.index("t_amb")] = "999,0"
    elif defect == "missing-correction":
        _, baseline = read_rows(original / "S2.csv")
        rows[5169][header.index("t_amb")] = baseline[5169][header.index("t_amb")]
    elif defect == "wrong-corrected-value":
        rows[5169][header.index("t_amb")] = "5,93"
    elif defect == "mapping":
        (output / "S2_time_mapping.csv").write_text("incorrect mapping", encoding="utf-8")
    else:
        rows.pop()
    write_rows(path, header, rows)
    with pytest.raises(ValueError, match=r"Non-whitelisted|differs from correction audit|mapping changed|schema/count"):
        replay._verify_ambient_derivative(output, original, audit)


def test_wrong_source_hash_fails_without_output_or_reference_changes(original, tmp_path):
    bad = tmp_path / "wrong.csv"
    bad.write_text("incorrect source", encoding="utf-8")
    before = snapshot(original)
    with pytest.raises(ValueError, match="SHA256 mismatch"):
        replay.build_scenarios(
            variant="CORRECTED_AMBIENT", source_path=bad, original_dir=original, output_dir=tmp_path / "out"
        )
    assert not (tmp_path / "out").exists()
    assert snapshot(original) == before


@pytest.mark.parametrize("file", ["S2.csv", "S2_time_mapping.csv"])
def test_altered_original_outputs_not_silently_rebuilt(original, tmp_path, file):
    reference = tmp_path / "reference"
    shutil.copytree(original, reference)
    with (reference / file).open("a", encoding="utf-8") as handle:
        handle.write("\n")
    before = snapshot(reference)
    with pytest.raises(ValueError, match=r"hash differs|mapping hash mismatch"):
        replay.build_scenarios(variant="CORRECTED_AMBIENT", original_dir=reference, output_dir=tmp_path / "out")
    assert snapshot(reference) == before
    assert not (tmp_path / "out").exists()


def test_unapproved_variant_rejected_before_output(tmp_path):
    with pytest.raises(ValueError, match="Unsupported data variant"):
        replay.build_scenarios(variant="CUSTOM_CORRECTION", output_dir=tmp_path / "out")
    assert not (tmp_path / "out").exists()
