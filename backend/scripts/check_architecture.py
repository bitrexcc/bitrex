#!/usr/bin/env python3
"""Enforce the Bitrex backend layering rules.

This is a real check, not a placeholder. It parses every module under ``src/bitrex`` with ``ast``,
derives the layer from the file path, and validates each import against the dependency matrix in
``docs/ARCHITECTURE.md`` section 3.2 and ``backend/AGENTS.md`` section 4.

Rules enforced
--------------
1. ``domain`` imports only ``bitrex.domain.*`` and the standard library.
   It may not import ``application``, ``infrastructure``, ``presentation``, or any third-party
   package.
2. ``application`` imports only ``bitrex.domain.*``, ``bitrex.application.*``, and the standard
   library.
3. ``infrastructure`` may import ``domain``, ``application``, ``infrastructure``, stdlib,
   third-party. It may not import ``presentation``.
4. ``presentation`` may import ``domain``, ``application``, ``presentation``, stdlib, third-party.
   It may import ``infrastructure`` ONLY from modules inside ``presentation/wiring/``
   (composition root).
5. Framework packages are forbidden inside ``domain`` and ``application`` even if they are not
   ``bitrex`` packages (defence in depth; covered by rule 1/2 but reported with a clearer message).

Usage
-----
    python backend/scripts/check_architecture.py            # from the repository root
    python scripts/check_architecture.py                    # from backend/

Exit codes: 0 = no violations, 1 = violations found, 2 = could not run (bad layout).
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from pathlib import Path

LAYERS = ("domain", "application", "infrastructure", "presentation")

#: Which internal layers each layer may import. ``None`` means "handled specially".
ALLOWED_INTERNAL: dict[str, frozenset[str]] = {
    "domain": frozenset({"domain"}),
    "application": frozenset({"domain", "application"}),
    "infrastructure": frozenset({"domain", "application", "infrastructure"}),
    "presentation": frozenset({"domain", "application", "presentation", "infrastructure"}),
}

#: Layers that may not import third-party packages at all.
NO_THIRD_PARTY = frozenset({"domain", "application", "root"})

#: Third-party packages permitted in ``application`` (pure typing helpers, no I/O, no framework).
APPLICATION_THIRD_PARTY_ALLOWLIST = frozenset({"typing_extensions"})

#: Packages that must never appear in ``domain`` or ``application``.
FORBIDDEN_FRAMEWORKS = frozenset(
    {
        "fastapi",
        "starlette",
        "sqlalchemy",
        "alembic",
        "pydantic",
        "pydantic_settings",
        "asyncpg",
        "psycopg",
        "psycopg2",
        "httpx",
        "requests",
        "uvicorn",
    }
)

#: Only modules inside this presentation subpackage may import infrastructure.
WIRING_PACKAGE = "wiring"


@dataclass(frozen=True)
class Violation:
    path: Path
    line: int
    layer: str
    imported: str
    reason: str

    def render(self, root: Path) -> str:
        try:
            shown = self.path.relative_to(root)
        except ValueError:
            shown = self.path
        return f"  {shown}:{self.line}: [{self.layer}] imports '{self.imported}' -> {self.reason}"


def find_source_root() -> Path:
    """Locate ``src/bitrex`` relative to this script, independent of the working directory."""
    script = Path(__file__).resolve()
    # <repo>/backend/scripts/check_architecture.py -> <repo>/backend
    backend = script.parent.parent
    candidate = backend / "src" / "bitrex"
    if candidate.is_dir():
        return candidate
    # Fall back: maybe we were copied elsewhere; look upward for src/bitrex.
    for parent in script.parents:
        probe = parent / "src" / "bitrex"
        if probe.is_dir():
            return probe
    raise SystemExit(
        "check_architecture: could not locate src/bitrex. "
        f"Expected it next to this script's backend directory (looked in {backend})."
    )


def layer_of(module: tuple[str, ...]) -> str:
    """Return the layer for a module's dotted parts.

    For example, ``('bitrex', 'domain', 'orders')`` maps to ``'domain'``.
    """
    if len(module) >= 2 and module[1] in LAYERS:
        return module[1]
    return "root"


def module_parts(path: Path, source_root: Path) -> tuple[str, ...]:
    """Dotted parts of the module itself, e.g. ('bitrex', 'presentation', 'routers', 'orders')."""
    rel = path.relative_to(source_root.parent).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return tuple(parts)


def resolve_relative(
    module: tuple[str, ...], is_package: bool, level: int, target: str | None
) -> str | None:
    """Resolve a relative import to an absolute dotted module name.

    ``module`` is the importing module's own dotted parts, ``is_package`` is True for
    ``__init__.py``.
    ``level`` is the number of leading dots. Returns ``None`` if the import escapes the package.
    """
    if level <= 0:
        return target
    # The current package is the module itself for __init__.py, otherwise the module's parent.
    package = module if is_package else module[:-1]
    # One dot means "this package"; each extra dot goes up one more level.
    up = level - 1
    if up >= len(package):
        return None
    base = list(package[: len(package) - up])
    if target:
        base.extend(target.split("."))
    return ".".join(base)


def is_stdlib(name: str) -> bool:
    top = name.split(".", 1)[0]
    return top in sys.stdlib_module_names or top == "__future__"


def classify(name: str) -> tuple[str, str | None]:
    """Return ('internal'|'stdlib'|'thirdparty', layer_or_None) for an absolute module name."""
    top = name.split(".", 1)[0]
    if top == "bitrex":
        parts = name.split(".")
        inner = parts[1] if len(parts) > 1 else ""
        return "internal", (inner if inner in LAYERS else "root")
    if is_stdlib(name):
        return "stdlib", None
    return "thirdparty", None


def collect_imports(
    tree: ast.AST, module: tuple[str, ...], is_package: bool
) -> list[tuple[int, str, str]]:
    """Yield (line, kind, resolved_name) for every import in the module."""
    found: list[tuple[int, str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((node.lineno, "absolute", alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                resolved = resolve_relative(module, is_package, node.level, node.module)
                if resolved is None:
                    found.append((node.lineno, "escape", "." * node.level + (node.module or "")))
                else:
                    found.append((node.lineno, "absolute", resolved))
            elif node.module:
                found.append((node.lineno, "absolute", node.module))
    return found


def in_wiring(path: Path, source_root: Path) -> bool:
    try:
        rel = path.relative_to(source_root)
    except ValueError:
        return False
    return WIRING_PACKAGE in rel.parts


def check_module(path: Path, source_root: Path) -> list[Violation]:
    module = module_parts(path, source_root)
    layer = layer_of(module)

    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, SyntaxError) as exc:
        return [Violation(path, 0, layer, "<parse>", f"could not parse: {exc}")]

    violations: list[Violation] = []
    for line, kind, name in collect_imports(tree, module, path.name == "__init__.py"):
        if kind == "escape":
            violations.append(
                Violation(path, line, layer, name, "relative import escapes the 'bitrex' package")
            )
            continue

        origin, target_layer = classify(name)
        top = name.split(".", 1)[0]

        # Rule 5: framework packages must not appear in domain/application.
        if layer in {"domain", "application"} and top in FORBIDDEN_FRAMEWORKS:
            violations.append(
                Violation(
                    path,
                    line,
                    layer,
                    name,
                    f"framework package '{top}' is forbidden in the {layer} layer",
                )
            )
            continue

        if origin == "stdlib":
            continue

        if origin == "thirdparty":
            if layer in NO_THIRD_PARTY and top not in APPLICATION_THIRD_PARTY_ALLOWLIST:
                violations.append(
                    Violation(
                        path,
                        line,
                        layer,
                        name,
                        f"third-party import is not allowed in the {layer} layer",
                    )
                )
            continue

        # origin == "internal"
        assert target_layer is not None
        allowed = ALLOWED_INTERNAL[layer]

        if layer == "root":
            if target_layer != "root":
                violations.append(
                    Violation(
                        path,
                        line,
                        layer,
                        name,
                        "the package root may not import a layer",
                    )
                )
            continue

        if target_layer == "root":
            continue  # importing bitrex/__init__ (version metadata) is harmless

        if target_layer not in allowed:
            violations.append(
                Violation(
                    path,
                    line,
                    layer,
                    name,
                    f"{layer} may not import {target_layer} "
                    f"(allowed: {', '.join(sorted(allowed))})",
                )
            )
            continue

        # Rule 4: presentation -> infrastructure only from the composition root.
        if (
            layer == "presentation"
            and target_layer == "infrastructure"
            and not in_wiring(path, source_root)
        ):
            violations.append(
                Violation(
                    path,
                    line,
                    layer,
                    name,
                    "presentation may import infrastructure only from presentation/wiring/ "
                    "(the composition root)",
                )
            )

    return violations


def main() -> int:
    source_root = find_source_root()
    package_root = source_root.parent
    modules = sorted(p for p in source_root.rglob("*.py") if "__pycache__" not in p.parts)

    if not modules:
        print(f"check_architecture: no modules found under {source_root}", file=sys.stderr)
        return 2

    violations: list[Violation] = []
    for path in modules:
        violations.extend(check_module(path, source_root))

    counts: dict[str, int] = {}
    for path in modules:
        layer = layer_of(module_parts(path, source_root))
        counts[layer] = counts.get(layer, 0) + 1

    scanned = ", ".join(f"{layer}={counts.get(layer, 0)}" for layer in (*LAYERS, "root"))
    print(
        f"check_architecture: scanned {len(modules)} module(s) "
        f"under {source_root.name}/ ({scanned})"
    )

    if violations:
        print(f"\nFAILED: {len(violations)} layer violation(s)\n", file=sys.stderr)
        for violation in violations:
            print(violation.render(package_root), file=sys.stderr)
        print(
            "\nFix the code, not the checker. If a rule is genuinely wrong, propose a change to "
            "docs/ARCHITECTURE.md section 3.2.",
            file=sys.stderr,
        )
        return 1

    print("OK: no layer violations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
