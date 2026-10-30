"""Tests that prove the architecture checker catches real boundary violations.

The scaffold itself has no product code, so the only meaningful backend test today is that the
enforcement tool works. Each test builds a temporary package tree, writes invalid imports, and
asserts the checker reports the documented violation code.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from tools.check_architecture import CheckResult, check_package


def _write_package(root: Path, files: dict[str, str]) -> Path:
    package_root = root / "src" / "bitrex"
    for relative_path, content in files.items():
        target = package_root / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return package_root


def _codes(result: CheckResult) -> set[str]:
    return {violation.code for violation in result.errors}


def test_repository_scaffold_respects_boundaries() -> None:
    package_root = Path(__file__).resolve().parents[1] / "src" / "bitrex"
    result = check_package(package_root)

    assert result.ok, "\n".join(error.format() for error in result.errors)
    assert result.modules_checked > 0


def test_domain_importing_another_layer_is_rejected(tmp_path: Path) -> None:
    package_root = _write_package(
        tmp_path,
        {
            "__init__.py": "",
            "domain/__init__.py": "",
            "domain/money.py": "from bitrex.application import use_cases\n",
            "application/__init__.py": "",
        },
    )

    result = check_package(package_root)

    assert "LAYER_VIOLATION" in _codes(result)


def test_application_importing_infrastructure_is_rejected(tmp_path: Path) -> None:
    package_root = _write_package(
        tmp_path,
        {
            "__init__.py": "",
            "application/__init__.py": "",
            "application/use_cases/place_order.py": (
                "from bitrex.infrastructure.db import repositories\n"
            ),
            "infrastructure/__init__.py": "",
            "infrastructure/db/__init__.py": "",
        },
    )

    result = check_package(package_root)

    assert "LAYER_VIOLATION" in _codes(result)


def test_presentation_importing_infrastructure_outside_composition_is_rejected(
    tmp_path: Path,
) -> None:
    package_root = _write_package(
        tmp_path,
        {
            "__init__.py": "",
            "presentation/__init__.py": "",
            "presentation/api/routes.py": "from bitrex.infrastructure.db import session\n",
            "infrastructure/__init__.py": "",
            "infrastructure/db/__init__.py": "",
        },
    )

    result = check_package(package_root)

    assert "COMPOSITION_ROOT_ONLY" in _codes(result)


def test_presentation_composition_root_may_import_infrastructure(tmp_path: Path) -> None:
    package_root = _write_package(
        tmp_path,
        {
            "__init__.py": "",
            "presentation/__init__.py": "",
            "presentation/composition/__init__.py": "from bitrex.infrastructure.db import session\n",
            "infrastructure/__init__.py": "",
            "infrastructure/db/__init__.py": "",
        },
    )

    result = check_package(package_root)

    assert result.ok, "\n".join(error.format() for error in result.errors)


def test_domain_third_party_import_is_rejected(tmp_path: Path) -> None:
    package_root = _write_package(
        tmp_path,
        {
            "__init__.py": "",
            "domain/__init__.py": "",
            "domain/order.py": "import pydantic\n",
        },
    )

    result = check_package(package_root)

    assert "FORBIDDEN_IMPORT" in _codes(result)


def test_application_web_framework_import_is_rejected(tmp_path: Path) -> None:
    package_root = _write_package(
        tmp_path,
        {
            "__init__.py": "",
            "application/__init__.py": "",
            "application/use_cases/close_position.py": "from fastapi import HTTPException\n",
        },
    )

    result = check_package(package_root)

    assert "FORBIDDEN_IMPORT" in _codes(result)


def test_relative_import_violation_is_rejected(tmp_path: Path) -> None:
    package_root = _write_package(
        tmp_path,
        {
            "__init__.py": "",
            "application/__init__.py": "",
            "application/use_cases/__init__.py": "",
            "application/use_cases/open_position.py": ("from ...infrastructure.db import models\n"),
            "infrastructure/__init__.py": "",
            "infrastructure/db/__init__.py": "",
        },
    )

    result = check_package(package_root)

    assert "LAYER_VIOLATION" in _codes(result)


def test_domain_standard_library_import_is_allowed(tmp_path: Path) -> None:
    package_root = _write_package(
        tmp_path,
        {
            "__init__.py": "",
            "domain/__init__.py": "",
            "domain/money.py": "from decimal import Decimal\nfrom datetime import datetime\n",
        },
    )

    result = check_package(package_root)

    assert result.ok


def test_dynamic_import_is_reported_as_warning_only(tmp_path: Path) -> None:
    package_root = _write_package(
        tmp_path,
        {
            "__init__.py": "",
            "application/__init__.py": "",
            "application/loader.py": (
                "import importlib\n\n\n"
                "def load(name: str) -> object:\n"
                "    return importlib.import_module(name)\n"
            ),
        },
    )

    result = check_package(package_root)

    assert result.ok
    assert [warning.code for warning in result.warnings] == ["DYNAMIC_IMPORT"]


def test_missing_package_root_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        check_package(tmp_path / "does-not-exist")
