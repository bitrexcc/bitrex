#!/usr/bin/env python3
"""Check documentation consistency for the Bitrex repository.

This is a real check, not a placeholder. It catches the failure modes that actually happen when two
agents maintain a contract in prose:

1. **Broken relative links** between Markdown files.
2. **Broken anchors** (e.g. ``DECISIONS.md#adr-014`` when ADR-014 does not exist).
3. **Undocumented endpoints** — any ``/api/...`` path mentioned in ``docs/ADMIN.md`` must be documented
   in ``docs/API.md``. This is the rule that stops an admin screen from inventing an endpoint.
4. **Unknown ADR references** — every ``ADR-NNN`` mentioned anywhere must be defined in
   ``docs/DECISIONS.md``.
5. **Duplicate error codes** in the ``docs/API.md`` error registry.
6. **Missing required structure** (files and directories the repository is supposed to have).
7. **Secret hygiene** — ``.env.example`` must exist, must not be ignored, and must not contain a value
   that looks like a real credential.

Usage
-----
    python scripts/check_docs.py            # from the repository root
    python scripts/check_docs.py --verbose

Exit codes: 0 = all checks passed, 1 = problems found, 2 = could not run.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = [
    "AGENTS.md",
    "README.md",
    ".gitignore",
    ".editorconfig",
    ".gitattributes",
    "docs/API.md",
    "docs/ADMIN.md",
    "docs/ARCHITECTURE.md",
    "docs/DATABASE.md",
    "docs/DEVELOPMENT.md",
    "docs/SECURITY.md",
    "docs/DECISIONS.md",
    "backend/README.md",
    "backend/AGENTS.md",
    "backend/pyproject.toml",
    "backend/.env.example",
    "frontend/README.md",
    "frontend/AGENTS.md",
    "frontend/package.json",
    "frontend/.env.example",
]

REQUIRED_DIRS = [
    "docs",
    "backend/src/bitrex/domain",
    "backend/src/bitrex/application",
    "backend/src/bitrex/infrastructure",
    "backend/src/bitrex/presentation",
    "backend/migrations",
    "backend/tests",
    "frontend/app/admin",
    "frontend/public",
    "frontend/tests",
]

#: Documentation files scanned for links and cross-references.
DOC_GLOBS = ["*.md", "docs/*.md", "backend/*.md", "backend/*/README.md", "frontend/*.md", "scripts/*.md"]

LINK_RE = re.compile(r"\[(?P<text>[^\]]*)\]\((?P<target>[^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING_RE = re.compile(r"^(?P<hashes>#{1,6})\s+(?P<text>.+?)\s*$", re.MULTILINE)
API_PATH_RE = re.compile(r"/api/[A-Za-z0-9_\-{}/]*[A-Za-z0-9_\-}]")
ADR_REF_RE = re.compile(r"ADR-(\d{3})")
ADR_DEF_RE = re.compile(r"^##\s+ADR-(\d{3})\s*$", re.MULTILINE)
ERROR_CODE_ROW_RE = re.compile(r"^\|\s*`(?P<code>[A-Z][A-Z0-9_]+)`\s*\|", re.MULTILINE)

#: Values that look like a real credential rather than a placeholder.
SUSPICIOUS_VALUE_RE = re.compile(
    r"(?i)(sk_live_|sk_test_|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|postgres(?:ql)?://[^:\s]+:(?!CHANGE_ME)[^@\s]{8,}@)"
)

problems: list[str] = []
notes: list[str] = []


def fail(message: str) -> None:
    problems.append(message)


def note(message: str) -> None:
    notes.append(message)


def slugify(text: str) -> str:
    """Approximate GitHub's heading anchor slug."""
    text = text.strip().lower()
    text = text.replace("`", "").replace("*", "").replace("_", "_")
    kept = [ch for ch in text if ch.isalnum() or ch in " -_"]
    slug = "".join(kept).strip().replace(" ", "-")
    return re.sub(r"-{2,}", "-", slug)


def md_files() -> list[Path]:
    seen: dict[Path, None] = {}
    for pattern in DOC_GLOBS:
        for path in ROOT.glob(pattern):
            if path.is_file() and "node_modules" not in path.parts:
                seen[path] = None
    return sorted(seen)


def anchors_of(path: Path) -> set[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return set()
    return {slugify(m.group("text")) for m in HEADING_RE.finditer(text)}


def check_structure() -> None:
    for rel in REQUIRED_FILES:
        if not (ROOT / rel).is_file():
            fail(f"missing required file: {rel}")
    for rel in REQUIRED_DIRS:
        if not (ROOT / rel).is_dir():
            fail(f"missing required directory: {rel}")


def check_links(files: list[Path], verbose: bool) -> None:
    anchor_cache: dict[Path, set[str]] = {}
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            fail(f"{path.relative_to(ROOT)}: cannot read ({exc})")
            continue

        for match in LINK_RE.finditer(text):
            target = match.group("target").strip()
            if target.startswith(("http://", "https://", "mailto:", "tel:")):
                continue
            if target.startswith("#"):
                anchor = target[1:]
                slugs = anchor_cache.setdefault(path, anchors_of(path))
                if anchor and anchor not in slugs:
                    line = text[: match.start()].count("\n") + 1
                    fail(f"{path.relative_to(ROOT)}:{line}: broken anchor '{target}'")
                continue

            file_part, _, anchor = target.partition("#")
            if not file_part:
                continue
            resolved = (path.parent / file_part).resolve()
            if not resolved.exists():
                line = text[: match.start()].count("\n") + 1
                fail(f"{path.relative_to(ROOT)}:{line}: broken link '{target}'")
                continue
            if anchor and resolved.suffix == ".md":
                slugs = anchor_cache.setdefault(resolved, anchors_of(resolved))
                if anchor not in slugs:
                    line = text[: match.start()].count("\n") + 1
                    fail(
                        f"{path.relative_to(ROOT)}:{line}: broken anchor '{target}' "
                        f"(no heading slug '{anchor}' in {resolved.relative_to(ROOT)})"
                    )
        if verbose:
            note(f"scanned links in {path.relative_to(ROOT)}")


def check_endpoints() -> None:
    """Every /api path mentioned in ADMIN.md must appear in API.md."""
    api_doc = ROOT / "docs" / "API.md"
    admin_doc = ROOT / "docs" / "ADMIN.md"
    if not api_doc.is_file() or not admin_doc.is_file():
        return

    api_text = api_doc.read_text(encoding="utf-8")
    admin_text = admin_doc.read_text(encoding="utf-8")

    documented = {m.group(0).rstrip("/") for m in API_PATH_RE.finditer(api_text)}
    # Normalize path templates: /api/orders/{orderId} -> /api/orders/{} for comparison
    documented_norm = {re.sub(r"\{[^}]+\}", "{}", p) for p in documented}

    missing: dict[str, int] = {}
    for match in API_PATH_RE.finditer(admin_text):
        path = match.group(0).rstrip("/")
        norm = re.sub(r"\{[^}]+\}", "{}", path)
        if norm not in documented_norm:
            line = admin_text[: match.start()].count("\n") + 1
            missing.setdefault(f"  docs/ADMIN.md:{line}: '{path}' is not documented in docs/API.md", 0)

    for message in missing:
        fail(message)


def check_adr_references(files: list[Path]) -> None:
    decisions = ROOT / "docs" / "DECISIONS.md"
    if not decisions.is_file():
        return
    defined = {f"ADR-{m.group(1)}" for m in ADR_DEF_RE.finditer(decisions.read_text(encoding="utf-8"))}
    if not defined:
        fail("docs/DECISIONS.md defines no ADR headings")

    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for match in ADR_REF_RE.finditer(text):
            ref = f"ADR-{match.group(1)}"
            if ref not in defined:
                line = text[: match.start()].count("\n") + 1
                fail(f"{path.relative_to(ROOT)}:{line}: {ref} is referenced but not defined in docs/DECISIONS.md")


def check_error_codes() -> None:
    api_doc = ROOT / "docs" / "API.md"
    if not api_doc.is_file():
        return
    text = api_doc.read_text(encoding="utf-8")
    section = text.partition("### 3.2 Error code registry")[2].partition("### 3.3")[0]
    if not section:
        fail("docs/API.md: error code registry section (3.2) not found")
        return

    seen: dict[str, int] = {}
    for match in ERROR_CODE_ROW_RE.finditer(section):
        code = match.group("code")
        seen[code] = seen.get(code, 0) + 1
    duplicates = [code for code, count in seen.items() if count > 1]
    for code in duplicates:
        fail(f"docs/API.md: duplicate error code '{code}' in the registry")
    if not seen:
        fail("docs/API.md: error code registry contains no rows")


def check_secret_hygiene() -> None:
    gitignore = ROOT / ".gitignore"
    if gitignore.is_file():
        text = gitignore.read_text(encoding="utf-8")
        if "!.env.example" not in text:
            fail(".gitignore: must explicitly un-ignore .env.example ('!.env.example')")

    for rel in ("backend/.env.example", "frontend/.env.example"):
        path = ROOT / rel
        if not path.is_file():
            continue
        content = path.read_text(encoding="utf-8")
        for line in content.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, _, value = stripped.partition("=")
            if SUSPICIOUS_VALUE_RE.search(value):
                fail(f"{rel}: value of '{key.strip()}' looks like a real credential, not a placeholder")


def check_no_committed_env() -> None:
    for rel in ("backend/.env", "frontend/.env", "frontend/.env.local", ".env"):
        if (ROOT / rel).exists():
            note(f"{rel} exists locally (expected) — confirm it is not committed")


def main() -> int:
    verbose = "--verbose" in sys.argv or "-v" in sys.argv

    files = md_files()
    if not files:
        print("check_docs: no Markdown files found — wrong working directory?", file=sys.stderr)
        return 2

    check_structure()
    check_links(files, verbose)
    check_endpoints()
    check_adr_references(files)
    check_error_codes()
    check_secret_hygiene()
    check_no_committed_env()

    print(f"check_docs: scanned {len(files)} Markdown file(s)")
    for message in notes:
        print(f"  note: {message}")

    if problems:
        print(f"\nFAILED: {len(problems)} documentation problem(s)\n", file=sys.stderr)
        for message in problems:
            print(message, file=sys.stderr)
        return 1

    print("OK: links, anchors, endpoints, ADR references, and secret hygiene are consistent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
