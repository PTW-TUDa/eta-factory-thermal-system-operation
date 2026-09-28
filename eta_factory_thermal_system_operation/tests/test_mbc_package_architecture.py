from __future__ import annotations

import ast
from pathlib import Path

PACKAGE_ROOT = Path(__file__).parents[1]
SHARED_MBC_ROOT = PACKAGE_ROOT / "utils" / "mbc_utils"
LEGACY_MBC_ROOT = PACKAGE_ROOT / "eta_hnht_only" / "market_based_system"
FORBIDDEN_IMPORT_PREFIXES = (
    "eta_factory_thermal_system_operation.eta_hnht_only",
    "eta_factory_thermal_system_operation.eta_heating_networks",
)
FORBIDDEN_USE_CASE_STRINGS = (
    "HNHT_",
    "HNLT_",
    "eta_without_hnht",
    "WMZ",
    "CHP1System",
    "CHP2System",
    "StaticHeatingSystem",
    "CentralMachineHeatingSystem",
    "VSIStorageSystem",
)


def _python_sources() -> list[Path]:
    return sorted(SHARED_MBC_ROOT.rglob("*.py"))


def test_shared_mbc_is_the_only_implementation_location():
    assert SHARED_MBC_ROOT.is_dir()
    assert not LEGACY_MBC_ROOT.exists()
    assert _python_sources()


def test_shared_mbc_imports_no_use_case_package():
    violations: list[str] = []
    for path in _python_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                imports = [node.module]
            else:
                continue
            for imported in imports:
                if imported.startswith(FORBIDDEN_IMPORT_PREFIXES):
                    violations.append(f"{path.relative_to(PACKAGE_ROOT)} imports {imported}")

    assert not violations, "\n".join(violations)


def test_shared_mbc_contains_no_concrete_use_case_signal_or_agent_names():
    violations: list[str] = []
    for path in _python_sources():
        source = path.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_USE_CASE_STRINGS:
            if forbidden in source:
                violations.append(f"{path.relative_to(PACKAGE_ROOT)} contains {forbidden!r}")

    assert not violations, "\n".join(violations)
