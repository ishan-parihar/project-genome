"""Shared harness: run the built genome CLI against a scratch repo."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GENOME = REPO / "scripts" / "genome"


def run_genome(repo: Path, *argv: str, timeout: int = 180) -> tuple[int, dict | None, str]:
    r = subprocess.run([sys.executable, str(GENOME), *argv],
                       cwd=repo, capture_output=True, text=True, timeout=timeout)
    doc = None
    out = r.stdout
    if "{" in out:
        try:
            doc = json.loads(out[out.index("{"):])
        except Exception:
            doc = None
    return r.returncode, doc, r.stderr


def lint_json(repo: Path, *extra: str) -> dict:
    rc, doc, err = run_genome(repo, "lint", "--fast", "--json", *extra)
    assert doc is not None, f"no JSON document (rc={rc}): {err[-400:]}"
    return doc


def codes(doc: dict) -> set[str]:
    return {f["code"] for f in doc.get("findings", [])}


def structured(doc: dict) -> list[dict]:
    return doc.get("structured") or []


class ScratchRepo(unittest.TestCase):
    """A minimal genome-enabled repo in a temp dir."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="genome-v3-")
        self.repo = Path(self._tmp.name)
        (self.repo / "docs" / "plans").mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, rel: str, text: str) -> Path:
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def config(self, *, schema: int = 3, modules=("core", "objective", "dept"),
               extra: str = "") -> None:
        mods = ", ".join(f'"{m}"' for m in modules)
        self.write("genome.toml",
                   f'[genome]\nschema_version = {schema}\nmodules = [{mods}]\n{extra}')

    def record(self, rel: str, rid: str, fields: dict[str, str],
               kind: str = "", body: str = "body") -> Path:
        lines = ["---", f"id: {rid}"]
        if kind:
            lines.append(f"kind: {kind}")
        for k, v in fields.items():
            lines.append(f"{k}: {v}")
        lines += ["---", "", f"# {rid}", "", body]
        return self.write(rel, "\n".join(lines) + "\n")
