"""Wave-5 Contract F.1 — per-repo external Graphify state root.

Covers src/16i_graphify.py:

* state root moved to $XDG_STATE_HOME/genome/graphify/<repo-id>/ with a
  read-only legacy fallback at $XDG_CACHE_HOME/genome/graphs/<repo-id>/;
* post-run repo-pollution detection (graphify-out/ / .graphify* reported,
  NEVER deleted);
* .genome-graph-state.json last_good pointer — failure => status reports
  state="cache-only" without corrupting prior state;
* GRAPHIFY_NO_AUTO_REFRESH=1 on every graphify invocation;
* live two-repo isolation against the real graphify binary when present;
* the single-file build compiles to a temp output WITHOUT touching the
  tracked scripts/genome.

Every case runs a genome binary built into a temp dir from src/ (the same
concatenation scripts/build.py performs) so the tracked artifact stays
untouched; XDG_STATE_HOME/XDG_CACHE_HOME/HOME are all redirected into temp
dirs so nothing here can touch live machine state.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _build_genome(dest_dir: Path) -> Path:
    """Replicate scripts/build.py's concatenation into dest_dir/genome and
    prove the bytes compile — the tracked scripts/genome is never written."""
    parts = sorted((REPO / "src").glob("[0-9][0-9]*_*.py"))
    bps = sorted((REPO / "blueprints").glob("*.toml"))
    embedded = ("# ---------------------------------------------------------------- embedded blueprints\n\n"
                "BLUEPRINTS = {\n"
                + "".join(f"    {p.stem!r}: {p.read_text()!r},\n" for p in bps)
                + "}\n\n\n")
    built = "".join((embedded if p.name.startswith("19_") else "")
                    + p.read_text() for p in parts)
    compile(built, str(dest_dir / "genome"), "exec")  # raises on syntax error
    out = dest_dir / "genome"
    out.write_text(built)
    return out


STUB_GRAPHIFY = """#!/bin/sh
# test stub for the graphify binary — honours the wrapper contract:
# reads GRAPHIFY_OUT, writes a minimal graph.json there unless STUB_MODE says otherwise.
case "$STUB_MODE" in
  fail) echo "stub graphify failure" >&2; exit 3 ;;
  env)  printf 'GRAPHIFY_OUT=%s\\nGRAPHIFY_NO_AUTO_REFRESH=%s\\n' \\
          "$GRAPHIFY_OUT" "$GRAPHIFY_NO_AUTO_REFRESH"; exit 0 ;;
esac
mkdir -p "$GRAPHIFY_OUT"
printf '{"directed":true,"multigraph":false,"graph":{},"nodes":[{"id":"n1","label":"n1"}],"links":[]}\\n' \\
  > "$GRAPHIFY_OUT/graph.json"
printf 'stub-update %s\\n' "$*" >> "${STUB_LOG:-/dev/null}"
exit 0
"""


class GraphifyWrapper(unittest.TestCase):
    """Scratch repo + fully redirected XDG/HOME + temp-built genome."""

    @classmethod
    def setUpClass(cls):
        cls._build_tmp = tempfile.TemporaryDirectory(prefix="genome-e24-build-")
        cls.genome = _build_genome(Path(cls._build_tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls._build_tmp.cleanup()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="genome-e24-")
        self.base = Path(self._tmp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.state_home = self.base / "xdg-state"
        self.cache_home = self.base / "xdg-cache"
        self.home = self.base / "home"
        for d in (self.state_home, self.cache_home, self.home):
            d.mkdir(parents=True, exist_ok=True)
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.stub_log = self.base / "stub.log"
        self._write_stub("run")
        self.env = self._env()

    def tearDown(self):
        self._tmp.cleanup()

    def _write_stub(self, mode: str) -> None:
        stub = self.bin / "graphify"
        stub.write_text(STUB_GRAPHIFY)
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self._stub_mode = mode

    def _env(self, stub: bool = True) -> dict:
        e = dict(os.environ)
        e["XDG_STATE_HOME"] = str(self.state_home)
        e["XDG_CACHE_HOME"] = str(self.cache_home)
        e["HOME"] = str(self.home)
        e["STUB_MODE"] = self._stub_mode
        e["STUB_LOG"] = str(self.stub_log)
        path = str(self.bin) if stub else ""
        e["PATH"] = (path + os.pathsep + e["PATH"]) if path else e["PATH"]
        return e

    def _run(self, *argv: str, env: dict | None = None,
             timeout: int = 60) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(self.genome), *argv],
                              cwd=self.repo, env=env or self.env,
                              capture_output=True, text=True, timeout=timeout)

    def _json(self, r: subprocess.CompletedProcess) -> dict:
        self.assertEqual(r.returncode, 0, f"rc={r.returncode}: {r.stderr[-400:]}")
        return json.loads(r.stdout[r.stdout.index("{"):])

    def _config(self) -> None:
        (self.repo / "genome.toml").write_text(
            '[genome]\nschema_version = 2\nmodules = ["core"]\n')

    def _fixture(self) -> None:
        self._config()
        (self.repo / "main.py").write_text("def main():\n    pass\n")
        (self.repo / "README.md").write_text("# repo\n")

    def _state_dirs(self) -> list[Path]:
        root = self.state_home / "genome" / "graphify"
        return sorted(p for p in root.glob("*/graph.json")) if root.is_dir() else []

    def _legacy_dirs(self) -> list[Path]:
        root = self.cache_home / "genome" / "graphs"
        return sorted(p for p in root.glob("*/graph.json")) if root.is_dir() else []

    # ---------------------------------------------------------- build gate

    def test_temp_build_compiles_and_runs(self):
        """The concatenated src/ build compiles and the CLI answers."""
        self.assertTrue(self.genome.is_file())
        self._fixture()
        r = self._run("graph", "status", "--json")
        doc = self._json(r)
        self.assertIn("state", doc)
        self.assertTrue(doc["state_dir"].startswith(str(self.state_home)))

    # ------------------------------------------------------- state root

    def test_state_dir_resolution(self):
        """graph update writes state under XDG_STATE_HOME/genome/graphify,
        never under XDG_CACHE_HOME, and never into the repo."""
        self._fixture()
        before = {str(p.relative_to(self.repo))
                  for p in self.repo.rglob("*") if p.is_file()}
        r = self._run("graph", "update", "--json")
        doc = self._json(r)
        dirs = self._state_dirs()
        self.assertEqual(len(dirs), 1, f"expected 1 state graph, got {dirs}")
        self.assertEqual(self._legacy_dirs(), [])
        self.assertIn("genome/graphify", dirs[0].as_posix())
        self.assertTrue((dirs[0].parent / "graph-patch.json").is_file())
        st = json.loads((dirs[0].parent / ".genome-graph-state.json").read_text())
        self.assertEqual(st["graphify_rc"], 0)
        self.assertEqual(st["last_good"]["path"], str(dirs[0]))
        # repo untouched — no graphify-out, no .graphify*
        after = {str(p.relative_to(self.repo))
                 for p in self.repo.rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.assertFalse((self.repo / "graphify-out").exists())
        self.assertEqual(doc["repo_pollution"], [])

    def test_env_contract_on_every_invocation(self):
        """GRAPHIFY_OUT=<abs state dir> and GRAPHIFY_NO_AUTO_REFRESH=1 reach
        the graphify process."""
        self._fixture()
        self._write_stub("env")
        self.env = self._env()
        r = self._run("graph", "update", "--json")
        doc = self._json(r)
        out = doc["stdout"]
        self.assertIn("GRAPHIFY_NO_AUTO_REFRESH=1", out)
        m = [ln for ln in out.splitlines() if ln.startswith("GRAPHIFY_OUT=")]
        self.assertEqual(len(m), 1)
        expected = self.state_home / "genome" / "graphify"
        self.assertTrue(m[0].split("=", 1)[1].startswith(str(expected)), m[0])
        self.assertNotIn(str(self.cache_home), m[0])

    def test_default_state_home_from_home(self):
        """With XDG_STATE_HOME unset the root is $HOME/.local/state/genome/graphify."""
        self._fixture()
        e = self._env()
        del e["XDG_STATE_HOME"]
        r = self._run("graph", "status", "--json", env=e)
        doc = self._json(r)
        self.assertTrue(doc["state_dir"].startswith(
            str(self.home / ".local" / "state" / "genome" / "graphify")))

    # ------------------------------------------------- legacy fallback

    def _seed_legacy(self) -> Path:
        rid_dir = self.cache_home / "genome" / "graphs" / "kb-repo"
        rid_dir.mkdir(parents=True)
        gj = rid_dir / "graph.json"
        gj.write_text(json.dumps({
            "directed": True, "multigraph": False, "graph": {},
            "nodes": [{"id": "a"}, {"id": "b"}], "links": [{"source": "a", "target": "b"}]}))
        return gj

    def test_legacy_cache_read_fallback(self):
        """A pre-move graph under XDG_CACHE_HOME stays visible to status as
        cache-only, and status writes nothing back into the legacy dir."""
        self._fixture()
        gj = self._seed_legacy()
        legacy_tree = {str(p.relative_to(self.cache_home))
                       for p in self.cache_home.rglob("*") if p.is_file()}
        r = self._run("graph", "status", "--json")
        doc = self._json(r)
        self.assertEqual(doc["source"], "legacy")
        self.assertEqual(doc["state"], "cache-only")
        self.assertEqual(doc["graph"]["path"], str(gj))
        self.assertEqual(doc["graph"]["nodes"], 2)
        self.assertIsNotNone(doc["last_good"])
        after = {str(p.relative_to(self.cache_home))
                 for p in self.cache_home.rglob("*") if p.is_file()}
        self.assertEqual(legacy_tree, after, "status wrote into legacy cache")
        # and update still lands in the STATE dir, never the legacy one
        r = self._run("graph", "update", "--json")
        self._json(r)
        self.assertEqual(len(self._state_dirs()), 1)
        self.assertTrue(gj.is_file(), "legacy graph must not be deleted")

    # ------------------------------------------------------ pollution

    def test_pollution_detected_never_deleted(self):
        """graphify-out/ + .graphify* in the repo are reported by update and
        status, and left exactly where they were."""
        self._fixture()
        (self.repo / "graphify-out").mkdir()
        (self.repo / "graphify-out" / "stray.json").write_text("{}")
        (self.repo / ".graphify_root").write_text("/somewhere\n")
        r = self._run("graph", "update", "--json")
        doc = self._json(r)
        self.assertTrue(doc["repo_pollution"])
        self.assertIn("graphify-out", doc["repo_pollution"])
        self.assertIn(".graphify_root", doc["repo_pollution"])
        # status surfaces the same finding
        r = self._run("graph", "status", "--json")
        doc = self._json(r)
        self.assertIn("graphify-out", doc["repo_pollution"])
        # and nothing was deleted
        self.assertTrue((self.repo / "graphify-out" / "stray.json").is_file())
        self.assertTrue((self.repo / ".graphify_root").is_file())

    def test_pollution_ignores_tracked_entries(self):
        """A git-tracked graphify-out is E035's problem, not pollution."""
        self._fixture()
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True)
        (self.repo / "graphify-out").mkdir()
        (self.repo / "graphify-out" / "graph.json").write_text("{}")
        subprocess.run(["git", "add", "-A"], cwd=self.repo, check=True)
        r = self._run("graph", "status", "--json")
        doc = self._json(r)
        self.assertNotIn("graphify-out", doc["repo_pollution"])
        # untracked sibling still flagged
        (self.repo / ".graphify_bait").write_text("x")
        r = self._run("graph", "status", "--json")
        doc = self._json(r)
        self.assertIn(".graphify_bait", doc["repo_pollution"])

    # ------------------------------------------------ last_good / failure

    def test_failure_preserves_last_good_cache_only(self):
        """Successful update sets last_good; a failing update keeps it and
        status downgrades to cache-only without losing the graph."""
        self._fixture()
        r = self._run("graph", "update", "--json")
        doc = self._json(r)
        good = doc["last_good"]["path"]
        self.assertTrue(Path(good).is_file())
        state_file = Path(good).parent / ".genome-graph-state.json"
        before = json.loads(state_file.read_text())
        # now make graphify fail
        self._write_stub("fail")
        self.env = self._env()
        r = self._run("graph", "update", "--json")
        self.assertNotEqual(r.returncode, 0)
        after = json.loads(state_file.read_text())
        self.assertEqual(after["graphify_rc"], 3)
        self.assertEqual(after["last_good"], before["last_good"],
                         "failed update must not move last_good")
        self.assertIsNotNone(after["last_error"])
        # status: cache-only, last-good path still surfaced, graph intact
        r = self._run("graph", "status", "--json")
        doc = self._json(r)
        self.assertEqual(doc["state"], "cache-only")
        self.assertEqual(doc["last_good"]["path"], good)
        self.assertTrue(doc["graph"]["nodes"] >= 1)

    def test_two_stubbed_repos_isolated(self):
        """Two repos sharing one XDG_STATE_HOME get distinct per-repo dirs."""
        repo_b = self.base / "repo-b"
        repo_b.mkdir()
        for repo, name in ((self.repo, "alpha"), (repo_b, "beta")):
            (repo / "genome.toml").write_text(
                '[genome]\nschema_version = 2\nmodules = ["core"]\n')
            (repo / "main.py").write_text(f"def {name}():\n    pass\n")
        self._config_written = True
        for repo in (self.repo, repo_b):
            r = subprocess.run([sys.executable, str(self.genome),
                                "graph", "update", "--json"],
                               cwd=repo, env=self.env,
                               capture_output=True, text=True, timeout=60)
            self._json(r)
        dirs = self._state_dirs()
        self.assertEqual(len(dirs), 2, f"expected 2 isolated graphs: {dirs}")
        self.assertNotEqual(dirs[0].parent.name, dirs[1].parent.name)
        for repo in (self.repo, repo_b):
            self.assertFalse((repo / "graphify-out").exists())
            self.assertFalse((repo / ".graphify_root").exists())
        log = self.stub_log.read_text()
        self.assertEqual(len(log.strip().splitlines()), 2)

    # ------------------------------------------------------ live graphify

    @unittest.skipUnless(shutil.which("graphify"), "graphify binary not on PATH")
    def test_live_graphify_two_repo_isolation(self):
        """Live 0.9.132: two scratch repos, absolute GRAPHIFY_OUT per repo —
        each graph.json lands in its own state dir, zero repo pollution."""
        repo_b = self.base / "repo-live-b"
        repo_b.mkdir()
        repos = []
        for repo, marker in ((self.repo, "aaa"), (repo_b, "bbb")):
            (repo / "genome.toml").write_text(
                '[genome]\nschema_version = 2\nmodules = ["core"]\n')
            (repo / "main.py").write_text(
                f"def {marker}():\n    return '{marker}'\n")
            (repo / "README.md").write_text(f"# {marker}\n")
            repos.append(repo)
        # real graphify, not the stub
        env = dict(self.env)
        env["PATH"] = os.pathsep.join(
            p for p in env["PATH"].split(os.pathsep) if p != str(self.bin))
        env.pop("STUB_MODE", None)
        env.pop("STUB_LOG", None)
        for repo in repos:
            r = subprocess.run([sys.executable, str(self.genome),
                                "graph", "update", "--json"],
                               cwd=repo, env=env,
                               capture_output=True, text=True, timeout=600)
            self.assertEqual(r.returncode, 0,
                             f"{repo.name}: rc={r.returncode} {r.stderr[-400:]}")
            doc = json.loads(r.stdout[r.stdout.index("{"):])
            self.assertEqual(doc["repo_pollution"], [])
        dirs = self._state_dirs()
        self.assertEqual(len(dirs), 2, f"live isolation failed: {dirs}")
        for repo in repos:
            self.assertFalse((repo / "graphify-out").exists(),
                             f"{repo.name} polluted")
            self.assertFalse((repo / ".graphify_root").exists())
            others = [p for p in repo.rglob(".graphify*")]
            self.assertEqual(others, [])
        # status on each repo sees its own graph as ok
        for repo in repos:
            r = subprocess.run([sys.executable, str(self.genome),
                                "graph", "status", "--json"],
                               cwd=repo, env=env,
                               capture_output=True, text=True, timeout=60)
            doc = json.loads(r.stdout[r.stdout.index("{"):])
            self.assertEqual(doc["state"], "ok", doc)
            self.assertEqual(doc["source"], "state")


if __name__ == "__main__":
    unittest.main()
