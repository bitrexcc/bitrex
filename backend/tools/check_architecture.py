"""Enforce the documented backend layer boundaries.

This is the executable form of the dependency matrix in ``docs/ARCHITECTURE.md`` §2 and
``backend/AGENTS.md`` §1. It is dependency-free (standard library only) so it can run before the
project environment is installed.

Checks performed on every module under the package root:

1. ``LAYER_VIOLATION`` — an import edge the matrix forbids.
2. ``COMPOSITION_ROOT_ONLY`` — ``presentation`` importing ``infrastructure`` outside
   ``bitrex.presentation.composition``.
3. ``FORBIDDEN_IMPORT`` — a third-party dependency that layer must not use (e.g. FastAPI in domain).
4. ``DYNAMIC_IMPORT`` — ``importlib.import_module``/``__import__`` calls, which cannot be checked
   statically. Reported as warnings for manual review.

Usage::

    python -m tools.check_architecture              # checks src/bitrex
    python -m tools.check_architecture --warn-only  # never exit non-zero

Exit code: 0 when there are no errors, 1 otherwise. Warnings do not fail the build by default.
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path

PACKAGE = "bitrex"
LAYERS: tuple[str, ...] = ("domain", "application", "infrastructure", "presentation")

#: Which layers each layer may import. Everything else is a violation.
ALLOWED_DEPENDENCIES: dict[str, frozenset[str]] = {
    "domain": frozenset({"domain"}),
    "application": frozenset({"domain", "application"}),
    "infrastructure": frozenset({"domain", "application", "infrastructure"}),
    "presentation": frozenset({"domain", "application", "infrastructure", "presentation"}),
}

#: The only presentation modules allowed to import infrastructure (constructing adapters).
COMPOSITION_ROOT = "bitrex.presentation.composition"

#: Third-party modules each layer must not import, regardless of direction.
FORBIDDEN_MODULES: dict[str, frozenset[str]] = {
    "domain": frozenset(
        {
            "alembic",
            "asyncpg",
            "fastapi",
            "httpx",
            "pydantic",
            "psycopg",
            "psycopg2",
            "redis",
            "requests",
            "sqlalchemy",
            "starlette",
            "uvicorn",
        }
    ),
    "application": frozenset(
        {
            "aiohttp",
            "alembic",
            "asyncpg",
            "celery",
            "fastapi",
            "httpx",
            "psycopg",
            "psycopg2",
            "redis",
            "requests",
            "sqlalchemy",
            "starlette",
            "uvicorn",
        }
    ),
    "infrastructure": frozenset({"fastapi", "starlette", "uvicorn"}),
    "presentation": frozenset({"alembic", "asyncpg", "psycopg", "psycopg2", "sqlalchemy"}),
}

#: Third-party modules explicitly allowed in domain besides the standard library.
DOMAIN_EXTRA_ALLOWED: frozenset[str] = frozenset({"typing_extensions"})

DYNAMIC_IMPORT_CALLS = frozenset({"import_module", "__import__"})


@dataclass(frozen=True, slots=True)
class Violation:
    """A single boundary violation (or review warning)."""

    path: str
    line: int
    code: str
    message: str
    severity: str = "error"

    def format(self) -> str:
        return f"{self.path}:{self.line}: {self.severity} {self.code}: {self.message}"


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Outcome of checking a package tree."""

    modules_checked: int
    violations: tuple[Violation, ...]

    @property
    def errors(self) -> tuple[Violation, ...]:
        return tuple(v for v in self.violations if v.severity == "error")

    @property
    def warnings(self) -> tuple[Violation, ...]:
        return tuple(v for v in self.violations if v.severity != "error")

    @property
    def ok(self) -> bool:
        return not self.errors


def _module_name(package_root: Path, file_path: Path) -> str:
    """Return the dotted module name for a file inside ``package_root``."""
    relative = file_path.relative_to(package_root.parent).with_suffix("")
    parts = list(relative.parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _is_package_file(file_path: Path) -> bool:
    return file_path.name == "__init__.py"


def _layer_of(module: str) -> str | None:
    parts = module.split(".")
    if len(parts) >= 2 and parts[0] == PACKAGE and parts[1] in LAYERS:
        return parts[1]
    return None


def _resolve_relative(module: str | None, level: int, current_module: str, is_package: bool) -> str:
    """Resolve a relative import to an absolute dotted module path."""
    package_parts = current_module.split(".") if is_package else current_module.split(".")[:-1]
    if level > 1:
        package_parts = package_parts[: len(package_parts) - (level - 1)]
    base = ".".join(part for part in package_parts if part)
    if module:
        return f"{base}.{module}" if base else module
    return base


def _candidate_targets(base_module: str, names: tuple[str, ...]) -> list[str]:
    """Expand an import into candidate absolute module paths worth checking."""
    candidates: list[str] = []
    if _layer_of(base_module) is not None:
        candidates.append(base_module)
    parts = base_module.split(".")
    if parts[:1] == [PACKAGE] and len(parts) == 1:
        candidates.extend(f"{PACKAGE}.{name}" for name in names if name in LAYERS)
    return candidates


def _check_import(
    *,
    source_layer: str,
    source_module: str,
    target: str,
    path: str,
    line: int,
) -> Violation | None:
    target_layer = _layer_of(target)
    if target_layer is None:
        return None
    if target_layer not in ALLOWED_DEPENDENCIES[source_layer]:
        return Violation(
            path=path,
            line=line,
            code="LAYER_VIOLATION",
            message=(
                f"{source_layer} must not import {target_layer} "
                f"({source_module} -> {target}); see docs/ARCHITECTURE.md §2"
            ),
        )
    if (
        target_layer == "infrastructure"
        and source_layer == "presentation"
        and not source_module.startswith(COMPOSITION_ROOT)
    ):
        return Violation(
            path=path,
            line=line,
            code="COMPOSITION_ROOT_ONLY",
            message=(
                f"{source_module} imports {target}; only modules under "
                f"{COMPOSITION_ROOT} may import infrastructure"
            ),
        )
    return None


def _check_third_party(
    *,
    source_layer: str,
    top_level: str,
    path: str,
    line: int,
) -> Violation | None:
    if source_layer == "domain":
        if top_level in DOMAIN_EXTRA_ALLOWED or top_level in sys.stdlib_module_names:
            return None
        return Violation(
            path=path,
            line=line,
            code="FORBIDDEN_IMPORT",
            message=(
                f"domain must not import third-party module '{top_level}'; "
                "domain may use the standard library only"
            ),
        )
    if top_level in FORBIDDEN_MODULES[source_layer]:
        return Violation(
            path=path,
            line=line,
            code="FORBIDDEN_IMPORT",
            message=f"{source_layer} must not import '{top_level}'",
        )
    return None


def _check_file(package_root: Path, file_path: Path) -> list[Violation]:
    module = _module_name(package_root, file_path)
    source_layer = _layer_of(module)
    if source_layer is None:
        return []

    relative_path = str(file_path.relative_to(package_root.parent.parent))
    source = file_path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=relative_path)
    except SyntaxError as exc:  # pragma: no cover - a syntax error fails other checks first
        return [
            Violation(
                path=relative_path,
                line=exc.lineno or 0,
                code="SYNTAX_ERROR",
                message=exc.msg,
            )
        ]

    violations: list[Violation] = []
    is_package = _is_package_file(file_path)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top_level = alias.name.split(".")[0]
                if top_level == PACKAGE:
                    violation = _check_import(
                        source_layer=source_layer,
                        source_module=module,
                        target=alias.name,
                        path=relative_path,
                        line=node.lineno,
                    )
                    if violation:
                        violations.append(violation)
                elif top_level != "__future__":
                    third_party = _check_third_party(
                        source_layer=source_layer,
                        top_level=top_level,
                        path=relative_path,
                        line=node.lineno,
                    )
                    if third_party:
                        violations.append(third_party)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_module = _resolve_relative(
                    node.module,
                    node.level,
                    current_module=module,
                    is_package=is_package,
                )
            else:
                base_module = node.module or ""

            if base_module.split(".")[0] == PACKAGE:
                names = tuple(alias.name for alias in node.names)
                for target in _candidate_targets(base_module, names):
                    violation = _check_import(
                        source_layer=source_layer,
                        source_module=module,
                        target=target,
                        path=relative_path,
                        line=node.lineno,
                    )
                    if violation:
                        violations.append(violation)
            else:
                top_level = base_module.split(".")[0]
                if top_level and top_level != "__future__":
                    third_party = _check_third_party(
                        source_layer=source_layer,
                        top_level=top_level,
                        path=relative_path,
                        line=node.lineno,
                    )
                    if third_party:
                        violations.append(third_party)
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if name in DYNAMIC_IMPORT_CALLS:
                violations.append(
                    Violation(
                        path=relative_path,
                        line=node.lineno,
                        code="DYNAMIC_IMPORT",
                        message=(
                            "dynamic import cannot be verified statically; "
                            "use a static import or annotate why it is required"
                        ),
                        severity="warning",
                    )
                )

    return violations


def check_package(package_root: Path) -> CheckResult:
    """Check every module under ``package_root`` (the ``bitrex`` package directory)."""
    if not package_root.is_dir():
        raise FileNotFoundError(f"package root not found: {package_root}")

    files = sorted(path for path in package_root.rglob("*.py") if path.is_file())
    violations: list[Violation] = []
    for file_path in files:
        violations.extend(_check_file(package_root, file_path))

    violations.sort(key=lambda violation: (violation.path, violation.line, violation.code))
    return CheckResult(modules_checked=len(files), violations=tuple(violations))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check Bitrex backend layer boundaries.")
    parser.add_argument(
        "package_root",
        nargs="?",
        default=None,
        help="path to the bitrex package directory (default: src/bitrex relative to backend/)",
    )
    parser.add_argument(
        "--warn-only",
        action="store_true",
        help="report violations but exit 0 (useful during a migration)",
    )
    args = parser.parse_args(argv)

    package_root = Path(args.package_root) if args.package_root else Path("src") / PACKAGE
    result = check_package(package_root)

    for warning in result.warnings:
        print(warning.format())
    for error in result.errors:
        print(error.format())

    if result.ok:
        print(f"architecture OK: {result.modules_checked} modules checked, 0 violations")
        return 0

    print(
        f"architecture FAILED: {len(result.errors)} violation(s) across "
        f"{result.modules_checked} modules checked"
    )
    return 0 if args.warn_only else 1


if __name__ == "__main__":
    raise SystemExit(main())
