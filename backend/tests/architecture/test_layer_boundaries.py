"""Architecture boundary check, run as a test.

This test executes ``backend/scripts/check_architecture.py`` and fails if any layer violation exists.
It is a real assertion: the checker parses every module under ``src/bitrex`` with ``ast`` and rejects
forbidden imports, so this test fails the moment someone imports across a boundary.

Why a subprocess instead of importing the checker: the checker lives in ``scripts/`` (not an installed
package), and running it exactly as a developer or CI would run it keeps the two paths identical.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
CHECKER = BACKEND_ROOT / "scripts" / "check_architecture.py"


def test_checker_script_exists() -> None:
    assert CHECKER.is_file(), f"architecture checker not found at {CHECKER}"


def test_no_layer_violations() -> None:
    result = subprocess.run(  # noqa: S603 - fixed arguments, no shell, no user input
        [sys.executable, str(CHECKER)],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        "architecture violations detected:\n"
        f"stdout:\n{result.stdout}\n"
        f"stderr:\n{result.stderr}"
    )


def test_checker_actually_scans_the_package() -> None:
    """Guard against a checker that 'passes' because it found no modules at all."""
    result = subprocess.run(  # noqa: S603 - fixed arguments, no shell, no user input
        [sys.executable, str(CHECKER)],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert "scanned" in result.stdout, f"unexpected checker output: {result.stdout!r}"
    assert "domain=" in result.stdout, "checker did not report per-layer module counts"
