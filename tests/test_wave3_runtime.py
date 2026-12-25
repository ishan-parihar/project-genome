"""Wave-3 runtime surfaces: `genome guard`, `genome mcp`, `genome serve`,
`genome hooks install`, `genome graph` (Graphify wrapper + gap-fill).

Every case runs the built CLI against a scratch repo with XDG_CACHE_HOME and
XDG_STATE_HOME redirected into the temp dir, so the guard queue and the graph
state can never touch the live machine. Graphify-dependent cases skip cleanly when the
`graphify` binary is absent.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from tests._harness import GENOME, ScratchRepo


def _env(tmp: Path) -> dict:
    e = dict(os.environ)
    e["XDG_CACHE_HOME"] = str(tmp / "xdg-cache")
    e["XDG_STATE_HOME"] = str(tmp / "xdg-state")
    return e


class IsolatedCache(ScratchRepo):
    """ScratchRepo plus an XDG_CACHE_HOME in a SEPARATE temp dir, so cache
    writes (guard queue, graphify graphs) can never be mistaken for repo
    writes — and 'zero writes into the repo' stays a real assertion."""

    def setUp(self):
        super().setUp()
        self._ctmp = tempfile.TemporaryDirectory(prefix="genome-xdg-")
        self.cache_root = Path(self._ctmp.name)
        self.xdg_cache = self.cache_root / "xdg-cache"
        self.xdg_state = self.cache_root / "xdg-state"
        self.env = _env(self.cache_root)

    def tearDown(self):
        self._ctmp.cleanup()
        super().tearDown()


def _run(repo: Path, *argv: str, stdin: str | None = None,
         env: dict | None = None, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(GENOME), *argv], cwd=repo,
                          input=stdin, capture_output=True, text=True,
                          timeout=timeout, env=env)


def _guard(repo: Path, payload: dict, env: dict | None = None) -> dict:
    r = _run(repo, "guard", "--json", stdin=json.dumps(payload), env=env)
    assert r.returncode == 0, f"guard rc={r.returncode}: {r.stderr[-300:]}"
    lines = [ln for ln in r.stdout.splitlines() if ln.strip().startswith("{")]
    assert len(lines) == 1, f"guard must emit exactly one document, got {r.stdout!r}"
    return json.loads(lines[0])


def _payload(path: str, content: str = "x", tool: str = "Write",
             cwd: str | None = None) -> dict:
    return {"tool_name": tool,
            "tool_input": {"file_path": path, "content": content},
            "cwd": cwd}


class GuardWave3(IsolatedCache):
    def setUp(self):
        super().setUp()
        self.config(modules=("core", "guard"),
                    extra='[guard]\nmode = "warn"\nresidue_dir = ".scratch"\n')
        self.write("README.md", "# repo\n")

    def test_seal_env(self):
        d = _guard(self.repo, _payload(str(self.repo / ".env"), "K=1"), self.env)
        self.assertEqual(d["decision"], "SEAL")
        self.assertEqual(d["code"], "E310")
        self.assertIn("vault", d["redirect_to"])

    def test_deny_runtime_state(self):
        d = _guard(self.repo, _payload(str(self.repo / ".genome" / "index.db")), self.env)
        self.assertEqual(d["decision"], "DENY")
        self.assertEqual(d["code"], "E318")

    def test_redirect_agent_residue(self):
        d = _guard(self.repo, _payload(str(self.repo / ".claude" / "settings.json")),
                   self.env)
        self.assertEqual(d["decision"], "REDIRECT")
        self.assertEqual(d["code"], "E316")
        self.assertTrue(d["redirect_to"].startswith(".scratch/"))

    def test_warn_code_budget(self):
        self.config(modules=("core", "guard"),
                    extra='[guard]\nmode = "warn"\n'
                          '[code_budgets]\nenabled = true\nmax_lines = 10\n')
        big = "x = 1\n" * 50
        d = _guard(self.repo, _payload(str(self.repo / "src" / "big.py"), big),
                   self.env)
        self.assertEqual(d["decision"], "WARN")
        self.assertEqual(d["code"], "W030")

    def test_allow_ordinary_write(self):
        d = _guard(self.repo, _payload(str(self.repo / "docs" / "notes" / "a.md"),
                                       "# hi"), self.env)
        self.assertEqual(d["decision"], "ALLOW")

    def test_never_fails_on_garbage(self):
        for stdin in ("not json", "", "[]", '{"unrelated": true}'):
            r = _run(self.repo, "guard", "--json", stdin=stdin, env=self.env)
            self.assertEqual(r.returncode, 0, stdin)
            self.assertTrue(r.stdout.strip().startswith("{"), r.stdout)

    def test_non_genome_repo_allows(self):
        with tempfile.TemporaryDirectory() as td:
            plain = Path(td)
            d = _guard(plain, _payload(str(plain / "x.md"), "x"), self.env)
            self.assertEqual(d["decision"], "ALLOW")
            self.assertIn("not a genome repo", d["reason"])

    def test_enforce_mode_denies_zone_violation(self):
        self.config(modules=("core", "guard"),
                    extra='[guard]\nmode = "enforce"\n'
                          '[typology]\nenabled = true\nprofile = "minimal"\n')
        doc = "---\ndoc_class: record\n---\n# r\n"
        target = self.repo / "docs" / "random" / "x.md"
        d = _guard(self.repo, _payload(str(target), doc), self.env)
        self.assertIn(d["decision"], ("DENY", "REDIRECT"), d)

    def test_warn_mode_zone_violation(self):
        self.config(modules=("core", "guard"),
                    extra='[guard]\nmode = "warn"\n'
                          '[typology]\nenabled = true\nprofile = "minimal"\n')
        doc = "---\ndoc_class: record\n---\n# r\n"
        target = self.repo / "docs" / "random" / "x.md"
        d = _guard(self.repo, _payload(str(target), doc), self.env)
        self.assertIn(d["decision"], ("WARN", "REDIRECT"), d)
        self.assertNotEqual(d["decision"], "DENY")

    def test_queue_jsonl_written(self):
        _guard(self.repo, _payload(str(self.repo / ".env"), "K=1"), self.env)
        qdir = self.xdg_cache / "genome" / "guard-queue"
        files = list(qdir.rglob("decisions.jsonl")) if qdir.is_dir() else []
        self.assertTrue(files, "guard queue JSONL missing under XDG_CACHE_HOME")
        rows = [json.loads(ln) for ln in files[0].read_text().splitlines() if ln.strip()]
        self.assertTrue(any(r.get("code") == "E310" for r in rows), rows)

    def test_guard_module_off_allows(self):
        self.config(modules=("core",))
        d = _guard(self.repo, _payload(str(self.repo / ".env"), "K=1"), self.env)
        self.assertEqual(d["decision"], "ALLOW")
        self.assertIn("not enabled", d["reason"])

    def test_install_dry_run_writes_nothing(self):
        before = set(self.repo.rglob("*"))
        r = _run(self.repo, "guard", "install", "--host", "claude-code", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("dry-run", r.stdout)
        self.assertIn("genome-hook", r.stdout)
        self.assertNotIn("genome guard --json", r.stdout)
        self.assertEqual(set(self.repo.rglob("*")), before)


class McpWave3(IsolatedCache):
    def setUp(self):
        super().setUp()
        self.config(modules=("core", "guard", "daemon"))
        self.write("README.md", "# repo\n")

    def _rpc(self, *msgs: dict, timeout: float = 30.0) -> list[dict]:
        body = "".join(json.dumps(m) + "\n" for m in msgs)
        r = subprocess.run([sys.executable, str(GENOME), "mcp"], cwd=self.repo,
                           input=body, capture_output=True, text=True,
                           timeout=timeout, env=self.env)
        assert r.returncode == 0, f"mcp rc={r.returncode}: {r.stderr[-300:]}"
        return [json.loads(ln) for ln in r.stdout.splitlines() if ln.strip()]

    def test_initialize_and_tools_list(self):
        out = self._rpc(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                        "clientInfo": {"name": "t", "version": "0"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual(out[0]["result"]["serverInfo"]["name"], "genome-mcp")
        names = {t["name"] for t in out[1]["result"]["tools"]}
        self.assertEqual(names, {
            "genome_status", "genome_lint", "genome_typology_check",
            "genome_remediate_plan", "genome_card", "genome_index_status",
            "genome_guard_decide", "genome_wake", "genome_ask",
            "genome_context", "genome_place"})

    def test_status_and_guard_decide(self):
        out = self._rpc(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "genome_status", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "genome_guard_decide", "arguments": {
                 "tool_name": "Write",
                 "tool_input": {"file_path": str(self.repo / ".env"),
                                "content": "K=1"}}}})
        status = json.loads(out[0]["result"]["content"][0]["text"])
        self.assertIn("modules", status)
        verdict = json.loads(out[1]["result"]["content"][0]["text"])
        self.assertEqual(verdict["decision"], "SEAL")

    def test_unknown_tool_is_error_data_not_traceback(self):
        out = self._rpc(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "genome_nope", "arguments": {}}})
        self.assertTrue(out[0]["result"]["isError"])
        payload = json.loads(out[0]["result"]["content"][0]["text"])
        self.assertIn("error", payload)

    def test_bad_json_rpc_error(self):
        out = self._rpc({"jsonrpc": "2.0", "id": 9, "method": "bogus/method"})
        self.assertIn("error", out[0])
        self.assertEqual(out[0]["error"]["code"], -32601)


class ServeWave3(IsolatedCache):
    def setUp(self):
        super().setUp()
        # grab a free port, then release it for the daemon to bind
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        self.config(modules=("core", "daemon"),
                    extra=f'[daemon]\nport = {self.port}\nwatch_interval = 1\n')
        self.write("README.md", "# repo\n")

    def tearDown(self):
        if getattr(self, "proc", None) and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        super().tearDown()

    def _start(self):
        self.proc = subprocess.Popen(
            [sys.executable, str(GENOME), "serve"], cwd=self.repo,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env)
        base = f"http://127.0.0.1:{self.port}"
        for _ in range(100):
            try:
                with urllib.request.urlopen(base + "/health", timeout=1) as r:
                    if r.status == 200:
                        return base
            except Exception:
                time.sleep(0.1)
        self.fail("genome serve did not come up on /health")

    def test_health_mcp_events_404(self):
        base = self._start()
        with urllib.request.urlopen(base + "/health", timeout=5) as r:
            health = json.loads(r.read())
        self.assertTrue(health["ok"])
        self.assertEqual(health["service"], "genome-serve")

        req = urllib.request.Request(
            base + "/mcp", method="POST",
            data=json.dumps({"jsonrpc": "2.0", "id": 1,
                             "method": "tools/call",
                             "params": {"name": "genome_status",
                                        "arguments": {}}}).encode(),
            headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            doc = json.loads(r.read())
        self.assertEqual(doc["id"], 1)
        self.assertFalse(doc["result"]["isError"])

        with urllib.request.urlopen(base + "/events", timeout=5) as r:
            ev = json.loads(r.read())
        self.assertIn("events", ev)

        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(base + "/nope", timeout=5)
        self.assertEqual(cm.exception.code, 404)

    def test_hooks_install_dry_run_and_apply(self):
        _git(self.repo, "init", "-q")
        _git(self.repo, "config", "user.email", "t@e.com")
        _git(self.repo, "config", "user.name", "t")

        r = _run(self.repo, "hooks", "install", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("dry-run", r.stdout)
        self.assertFalse((self.repo / ".git" / "hooks" / "post-commit").exists())

        r = _run(self.repo, "hooks", "install", "--apply", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        for name in ("post-commit", "post-checkout"):
            hook = self.repo / ".git" / "hooks" / name
            self.assertTrue(hook.is_file(), name)
            body = hook.read_text()
            self.assertIn("genome index --incremental", body)
            self.assertTrue(os.access(hook, os.X_OK))


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True,
                   capture_output=True, text=True)


@unittest.skipUnless(shutil.which("graphify"), "graphify binary not on PATH")
class GraphifyWave3(IsolatedCache):
    def setUp(self):
        super().setUp()
        self.config(modules=("core",))
        self.graph_cache = self.xdg_state / "genome" / "graphify"

    def _fixture(self):
        self.write("README.md", "# repo\n")
        self.write("src/main.py", "import os\n\ndef main():\n    pass\n")
        self.write("src/indicators.mq5",
                   "#property strict\ninput int Magic = 1;\n"
                   "int OnInit() { return 0; }\nvoid OnTick() {}\n")
        self.write("notes/nb.ipynb",
                   '{"cells":[{"cell_type":"code","source":'
                   '["import json\\n","def f():\\n    pass\\n"]}],'
                   '"metadata":{},"nbformat":4,"nbformat_minor":5}')
        self.write("docs/paper.tex",
                   "\\section{Intro}\\label{sec:intro}\n"
                   "See \\ref{sec:intro} and \\cite{doe2020}.\n")
        self.write("Dockerfile",
                   "FROM python:3.11-slim\nCOPY . /app\nEXPOSE 8080\n")
        self.write("data/t.csv", "id,val\n1,2\n")
        self.write("docs/guide.md",
                   "---\ncites: [other]\n---\n# G\nSee [[other-page]].\n")

    def _files(self) -> set[str]:
        return {str(p.relative_to(self.repo))
                for p in self.repo.rglob("*") if p.is_file()}

    def test_update_writes_only_to_cache(self):
        self._fixture()
        before = self._files()
        r = _run(self.repo, "graph", "update", env=self.env, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        # ZERO writes into the repo
        self.assertEqual(self._files(), before)
        candidates = list(self.graph_cache.glob("*/graph.json"))
        self.assertTrue(candidates, "graph.json missing under XDG cache")
        patch = candidates[0].parent / "graph-patch.json"
        self.assertTrue(patch.is_file(), "graph-patch.json missing")
        doc = json.loads(patch.read_text())
        for key in ("directed", "multigraph", "graph", "nodes", "links",
                    "hyperedges"):
            self.assertIn(key, doc)
        self.assertGreater(len(doc["nodes"]), 0)
        rels = {l["relation"] for l in doc["links"]}
        self.assertTrue({"includes", "defines", "has_schema", "links",
                         "from", "exposes"} & rels, rels)
        # state file also lands in cache, never the repo
        self.assertTrue((candidates[0].parent / ".genome-graph-state.json").is_file())

    def test_status_and_rollup(self):
        self._fixture()
        r = _run(self.repo, "graph", "update", env=self.env, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        r = _run(self.repo, "graph", "status", "--json", env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])
        doc = json.loads(r.stdout[r.stdout.index("{"):])
        self.assertTrue(doc["graph"]["nodes"] > 0)
        self.assertTrue(doc["patch"]["nodes"] > 0)
        r = _run(self.repo, "graph", "rollup", env=self.env, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-300:])
        self.assertTrue((self.graph_cache / "global-graph.json").is_file())


if __name__ == "__main__":
    unittest.main()
