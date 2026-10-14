"""Additive offline exports with provenance and no implicit overwrite."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import matplotlib
from matplotlib.backends.backend_agg import FigureCanvasAgg

from .style import publication_style


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data_hash(view) -> str:
    payload = view.frame.to_json(orient="split", double_precision=15) + json.dumps(
        {name: asdict(spec) for name, spec in sorted(view.specs.items())}, sort_keys=True
    )
    return hashlib.sha256(payload.encode()).hexdigest()


class ArtifactExporter:
    """Exclusive recipe directory. Sources are read, never renamed or rewritten."""

    def __init__(self, root: Path, *, metadata: dict, sources: tuple[Path, ...]) -> None:
        self.root = root.resolve()
        self.sources = tuple(sorted({path.resolve() for path in sources}))
        if any(self.root == p or self.root in p.parents for p in self.sources):
            raise ValueError("Output cannot contain a source artifact")
        self.hashes = {str(p): file_hash(p) for p in self.sources}
        self.root.mkdir(parents=True, exist_ok=False)
        self.manifest = dict(metadata) | {
            "schema_version": 1,
            "matplotlib_version": matplotlib.__version__,
            "font": "DejaVu Sans",
            "source_artifacts": self.hashes,
            "figures": [],
        }

    def export(self, figure, name: str, *, details: dict) -> None:
        stem = (self.root / name).resolve()
        if not stem.is_relative_to(self.root) or stem == self.root:
            raise ValueError("Figure path must remain inside recipe output")
        stem.parent.mkdir(parents=True, exist_ok=True)
        FigureCanvasAgg(figure)
        paths = []
        with publication_style():
            for suffix, metadata in (
                (".pdf", {"CreationDate": None, "ModDate": None}),
                (".svg", {"Date": None}),
                (".png", {}),
            ):
                path = stem.with_suffix(suffix)
                if path.exists():
                    raise FileExistsError(path)
                figure.savefig(path, dpi=300, metadata=metadata)
                paths.append(str(path.relative_to(self.root)))
        self.manifest["figures"].append({"name": name, "files": paths, "details": details})
        figure.clear()

    def finish(self, report: str) -> Path:
        changed = [str(p) for p in self.sources if file_hash(p) != self.hashes[str(p)]]
        if changed:
            raise RuntimeError(f"Source artifacts changed during plotting: {changed}")
        self.manifest["source_files_unchanged"] = True
        self.manifest["status"] = "complete"
        with (self.root / "plot_manifest.json").open("x", encoding="utf-8") as stream:
            json.dump(self.manifest, stream, indent=2, allow_nan=False, default=str)
        with (self.root / "report.md").open("x", encoding="utf-8") as stream:
            stream.write(report)
        return self.root / "plot_manifest.json"
