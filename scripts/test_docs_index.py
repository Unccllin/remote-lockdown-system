"""The documentation index must list every document (F-16).

`docs/README.md` opens with "Every document is listed below with a one-line description and a
relative link." Measured 2026-12-03: five were not — ADMIN-APP-BRIEF, COMPANY-SETUP-COST,
EMAIL-TO-MANAGER-SETUP-COST, SECURE-BOOT-PROVISIONING, WINDOWS-DEPLOYMENT — and nothing noticed,
because a claim in prose has no teeth. This suite is the teeth: add a document without indexing it
and the build says so, naming the file.

It also checks the index's links resolve, so a renamed document cannot leave a dead entry behind.
"""

from __future__ import annotations

import importlib
import pathlib
import re
from typing import Any

pytest: Any = importlib.import_module("pytest")

REPO = pathlib.Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
INDEX = DOCS / "README.md"

# The index deliberately links some paths outside docs/ (wayfinder/, handover-registry.json), and
# those are not "documents" for this check. Every top-level docs/*.md must appear, though.
LINK = re.compile(r"\]\(([^)#]+?\.md)(?:#[^)]*)?\)")


def _indexed_paths() -> set[pathlib.Path]:
    text = INDEX.read_text(encoding="utf-8")
    return {(DOCS / href).resolve() for href in LINK.findall(text)}


def test_every_document_is_indexed() -> None:
    documents = {p.resolve() for p in DOCS.glob("*.md") if p.name != INDEX.name}
    missing = sorted(p.name for p in documents - _indexed_paths())
    assert missing == [], (
        "docs/README.md says every document is listed; these are not:\n  "
        + "\n  ".join(missing)
    )


def test_every_indexed_document_exists() -> None:
    dead = sorted(str(p.relative_to(REPO)) for p in _indexed_paths() if not p.exists())
    assert dead == [], (
        "docs/README.md links documents that do not exist:\n  " + "\n  ".join(dead)
    )


def test_the_index_does_not_link_out_of_the_docs_tree_silently() -> None:
    """A link outside docs/ is fine, but it must exist — a moved file must not look indexed."""
    text = INDEX.read_text(encoding="utf-8")
    outside = [
        href for href in LINK.findall(text) if not href.startswith(("http", "#"))
    ]
    missing = [
        href
        for href in outside
        if not (DOCS / href).exists() and not (DOCS / href).resolve().exists()
    ]
    assert missing == [], "links resolve to nothing:\n  " + "\n  ".join(sorted(missing))


if __name__ == "__main__":
    from script_test_runner import run

    raise SystemExit(run(__file__))
