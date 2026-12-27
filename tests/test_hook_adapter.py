"""Hook-adapter regression suite — the 2026-12-25 CLI-skew outage.

`scripts/genome-hook` and `plugins/claude-code/scripts/guard-adapter.sh` must
fail OPEN on every skew shape (a CLI that predates `guard`, argparse exit 2,
crash, malformed JSON) and block ONLY on a parsed DENY/SEAL decision carrying
a code while GENOME_GUARD_ENFORCE=1. Every case runs against fake `genome`
binaries in a temp dir — the live ~/.local/bin and ~/.claude are never read
or written (HOME and XDG_* are redirected).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GENOME = REPO / "scripts" / "genome"
HOOK = REPO / "scripts" / "genome-hook"
ADAPTER = REPO / "plugins" / "claude-code" / "scripts" / "guard-adapter.sh"
INSTALL_SH = REPO / "install.sh"

PAYLOAD = '{"tool_name":"Write","tool_input":{"file_path":"/tmp/x","content":"k=1"}}'

OLD_CLI = """#!/bin/sh
# A genome that predates `guard`: --version answers, everything else is
# argparse's exit 2 with NO decision document on stdout.
if [ "$1" = "--version" ]; then echo "genome 2026.12.20-6"; exit 0; fi
echo "genome: error: argument 1: invalid choice: 'guard' (choose from ...)" >&2
exit 2
"""

GUARD_CLI = """#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
if args == ["--version"]:
    print("genome 2026.12.25-4"); sys.exit(0)
if args[:1] == ["guard"]:
    print(json.dumps({"decision": "DENY", "code": "E034",
                      "reason": "locked skill tier", "path": "/tmp/x"}))
    sys.exit(2 if "--enforce" in args else 0)
sys.exit(2)
"""


def _fake_bin(directory: Path, name: str, script: str) -> Path:
    p = directory / name
    p.write_text(script)
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return p


class HookCase(unittest.TestCase):
    """Temp HOME + XDG so hook.log, ~/.local/bin and ~/.claude are isolated."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="genome-hook-")
        self.root = Path(self._tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.state = self.root / "state"
        self.env = dict(os.environ)
        self.env.update({
            "HOME": str(self.home),
            "XDG_STATE_HOME": str(self.state),
            "XDG_CACHE_HOME": str(self.root / "cache"),
            "XDG_DATA_HOME": str(self.root / "data"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
        })
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def hook_log(self) -> Path:
        return self.state / "genome" / "hook.log"

    def run_hook(self, *argv: str, env: dict | None = None,
                 stdin: str = PAYLOAD, timeout: int = 30) -> subprocess.CompletedProcess:
        e = dict(self.env)
        e.update(env or {})
        return subprocess.run(["bash", str(HOOK), *argv], input=stdin,
                              capture_output=True, text=True, timeout=timeout, env=e)

    def run_adapter(self, env: dict | None = None, stdin: str = PAYLOAD,
                    timeout: int = 30) -> subprocess.CompletedProcess:
        e = dict(self.env)
        # Minimal PATH for the standalone path: /usr/bin:/bin has python3,
        # mktemp, timeout etc. but NOT the live ~/.local/bin/genome-hook, so
        # `command -v genome-hook` cannot delegate by accident.
        e["PATH"] = "/usr/bin:/bin"
        e.pop("GENOME_HOOK", None)
        e.update(env or {})
        return subprocess.run(["sh", str(ADAPTER)], input=stdin,
                              capture_output=True, text=True, timeout=timeout, env=e)


class GenomeHookGuard(HookCase):
    """Cases 1-4, 6: the canonical wrapper's fail-open contract."""

    def test_old_cli_argparse_exit2_fails_open(self):
        """Case 1: fake 2026.12.20-6 CLI (no `guard`) exits 2 with usage on
        stderr and empty stdout -> genome-hook exits 0, emits NO deny, and
        writes ONE deduplicated skew breadcrumb."""
        old = _fake_bin(self.bin_dir, "genome", OLD_CLI)
        env = {"GENOME_HOOK_BIN": str(old), "GENOME_GUARD_ENFORCE": "1"}
        for _ in range(2):  # second run proves dedup
            r = self.run_hook("guard", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("permissionDecision", r.stdout)
            self.assertNotIn("deny", r.stdout.lower())
        log = self.hook_log()
        self.assertTrue(log.is_file(), "skew breadcrumb missing from hook.log")
        lines = [ln for ln in log.read_text().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, f"dedup failed: {lines}")
        self.assertIn("skew:", lines[0])
        self.assertIn("rc=2", lines[0])
        self.assertIn("2026.12.20-6", lines[0])

    def test_real_deny_blocks_enforce_exit0_and_exit2(self):
        """Case 2: a real DENY E034 document with exit 2 under enforce ->
        harness-native permissionDecision JSON exit 0; GENOME_HOOK_EXIT2=1
        -> exit 2 with the reason on stderr."""
        good = _fake_bin(self.bin_dir, "genome", GUARD_CLI)
        env = {"GENOME_HOOK_BIN": str(good), "GENOME_GUARD_ENFORCE": "1"}
        r = self.run_hook("guard", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        doc = json.loads(r.stdout)
        out = doc["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("E034", out["permissionDecisionReason"])
        env2 = dict(env, GENOME_HOOK_EXIT2="1")
        r2 = self.run_hook("guard", env=env2)
        self.assertEqual(r2.returncode, 2)
        self.assertIn("E034", r2.stderr)

    def test_malformed_and_nonjson_fail_open(self):
        """Case 3: empty, truncated, non-JSON, decision-less and wrong-enum
        stdout — all with exit 2 — fail open with zero deny output."""
        variants = {
            "empty": 'printf ""\nexit 2\n',
            "nonjson": 'echo "not json at all"\nexit 2\n',
            "truncated": 'echo \'{"decision":"DENY","code":"E034"\'\nexit 2\n',
            "nodecision": 'echo \'{"foo": 1}\'\nexit 2\n',
            "badenum": 'echo \'{"decision":"MAYBE","code":"E034"}\'\nexit 2\n',
            "nocode": 'echo \'{"decision":"DENY","reason":"x"}\'\nexit 2\n',
            "rc1_valid": 'echo \'{"decision":"ALLOW","reason":"ok"}\'\nexit 1\n',
        }
        for name, body in variants.items():
            with self.subTest(variant=name):
                script = ("#!/bin/sh\n"
                          "if [ \"$1\" = \"--version\" ]; then echo \"genome 2026.12.25-4\"; exit 0; fi\n"
                          + body)
                fake = _fake_bin(self.bin_dir, f"genome-{name}", script)
                r = self.run_hook("guard", env={
                    "GENOME_HOOK_BIN": str(fake), "GENOME_GUARD_ENFORCE": "1"})
                self.assertEqual(r.returncode, 0, f"{name}: {r.stderr}")
                self.assertNotIn('"deny"', r.stdout)
                self.assertNotIn("permissionDecision\": \"deny", r.stdout)

    def test_advisory_mode_never_blocks(self):
        """Case 4: DENY document but GENOME_GUARD_ENFORCE unset -> exit 0,
        and the emitted document (if any) is NOT a deny."""
        good = _fake_bin(self.bin_dir, "genome", GUARD_CLI)
        for enforce in ({}, {"GENOME_GUARD_ENFORCE": "0"}):
            env = {"GENOME_HOOK_BIN": str(good)}
            env.update(enforce)
            r = self.run_hook("guard", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn('"permissionDecision": "deny"', r.stdout)
            self.assertNotIn('"permissionDecision":"deny"', r.stdout)

    def test_hook_log_size_cap(self):
        """Case 6: a hook.log already past 512 KiB is truncated to its last
        200 lines on the next breadcrumb — no unbounded growth."""
        log_dir = self.state / "genome"
        log_dir.mkdir(parents=True)
        log = self.hook_log()
        filler = "".join(f"old-line-{i:05d} " + "x" * 80 + "\n" for i in range(9000))
        log.write_text(filler)  # ~800 KiB
        self.assertGreater(log.stat().st_size, 524288)
        old = _fake_bin(self.bin_dir, "genome", OLD_CLI)
        r = self.run_hook("guard", env={
            "GENOME_HOOK_BIN": str(old), "GENOME_GUARD_ENFORCE": "1"})
        self.assertEqual(r.returncode, 0)
        size = log.stat().st_size
        self.assertLess(size, 524288 + 4096,
                        f"hook.log still {size} bytes after cap")
        lines = log.read_text().splitlines()
        self.assertLessEqual(len(lines), 201)
        self.assertTrue(lines[-1].startswith("20") or "skew:" in lines[-1])

    def test_hanging_binary_fails_open_within_bound(self):
        """P2-1: a wedged genome (`sleep 30`, ignores every arg) fails open —
        exit 0, no deny — in bounded time: guard probe capped at 10s plus the
        bounded --version probe at 5s, well under 18s total."""
        import time
        wedged = _fake_bin(self.bin_dir, "genome", "#!/bin/sh\nsleep 30\n")
        start = time.monotonic()
        r = self.run_hook("guard", env={
            "GENOME_HOOK_BIN": str(wedged), "GENOME_GUARD_ENFORCE": "1"},
            timeout=25)
        elapsed = time.monotonic() - start
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("permissionDecision", r.stdout)
        self.assertNotIn("deny", r.stdout.lower())
        self.assertLess(elapsed, 18.0, f"wedged binary took {elapsed:.1f}s")
        log = self.hook_log()
        self.assertTrue(log.is_file())
        self.assertIn("skew:", log.read_text())

    def test_hook_log_symlink_never_written(self):
        """P3-1: a symlink at hook.log must not be followed — the append is
        skipped entirely and the link target stays byte-identical."""
        target = self.root / "victim.txt"
        target.write_text("do not touch\n")
        log_dir = self.state / "genome"
        log_dir.mkdir(parents=True)
        os.symlink(str(target), str(self.hook_log()))
        old = _fake_bin(self.bin_dir, "genome", OLD_CLI)
        r = self.run_hook("guard", env={
            "GENOME_HOOK_BIN": str(old), "GENOME_GUARD_ENFORCE": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(target.read_text(), "do not touch\n")
        # The adapter's standalone _log path applies the same guard.
        target.write_text("still pristine\n")
        r2 = self.run_adapter(env={"GENOME_HOOK_BIN": str(old)})
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(target.read_text(), "still pristine\n")

    def test_doctor_reports_resolution(self):
        good = _fake_bin(self.bin_dir, "genome", GUARD_CLI)
        r = self.run_hook("doctor", env={"GENOME_HOOK_BIN": str(good)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("binary", r.stdout)
        self.assertIn("guard=", r.stdout)
        self.assertIn("yes", r.stdout)


class GuardAdapter(HookCase):
    """Case 5: the Claude Code plugin adapter. WP-5 slimmed it to a thin
    delegation onto the canonical `genome-hook` wrapper — the parsed-JSON
    contract lives in exactly one place now. With no wrapper resolvable the
    adapter fails OPEN (D22) and leaves a skew breadcrumb; it no longer
    re-implements the decision parse inline."""

    def test_adapter_delegates_to_genome_hook(self):
        """GENOME_HOOK set -> adapter execs the wrapper with enforce+exit2;
        an old CLI still fails open through the whole chain."""
        old = _fake_bin(self.bin_dir, "genome", OLD_CLI)
        r = self.run_adapter(env={
            "GENOME_HOOK": str(HOOK),
            "GENOME_HOOK_BIN": str(old),
        })
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("permissionDecision", r.stdout)

    def test_adapter_delegated_real_deny_exits_2(self):
        good = _fake_bin(self.bin_dir, "genome", GUARD_CLI)
        r = self.run_adapter(env={
            "GENOME_HOOK": str(HOOK),
            "GENOME_HOOK_BIN": str(good),
        })
        self.assertEqual(r.returncode, 2)
        self.assertIn("E034", r.stderr)

    def test_adapter_standalone_old_cli_fails_open(self):
        """No genome-hook resolvable (empty temp HOME, PATH without it) ->
        D22 fail-open: exit 0, no deny output, one skew breadcrumb."""
        old = _fake_bin(self.bin_dir, "genome", OLD_CLI)
        r = self.run_adapter(env={"GENOME_HOOK_BIN": str(old)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("permissionDecision", r.stdout)
        self.assertTrue(self.hook_log().is_file())
        self.assertIn("skew:", self.hook_log().read_text())

    def test_adapter_standalone_never_blocks_without_wrapper(self):
        """WP-5 contract change: with no genome-hook on the host the adapter
        does NOT fall back to a raw `genome guard` call — even a guard-capable
        binary cannot produce a block. Fail-open is the whole contract; the
        remediation is `genome guard install --apply`, which doctor's audit
        already names."""
        good = _fake_bin(self.bin_dir, "genome", GUARD_CLI)
        r = self.run_adapter(env={"GENOME_HOOK_BIN": str(good)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("permissionDecision", r.stdout)
        self.assertIn("skew:", self.hook_log().read_text())


class GuardInstallMerge(HookCase):
    """Case 8: `guard install --apply` writes the canonical wrapper, never a
    raw `genome guard --json`, and repairs a legacy raw entry idempotently."""

    def _install(self, *extra: str) -> subprocess.CompletedProcess:
        e = dict(self.env)
        e["PYTHONPATH"] = str(REPO)
        return subprocess.run(
            [sys.executable, str(GENOME), "guard", "install",
             "--host", "claude-code", "--apply", *extra],
            cwd=self.root, capture_output=True, text=True, timeout=60, env=e)

    def _settings(self) -> dict:
        return json.loads((self.home / ".claude" / "settings.json").read_text())

    def _genome_cmds(self) -> list[str]:
        cmds = []
        for group in self._settings().get("hooks", {}).get("PreToolUse", []):
            for h in group.get("hooks", []):
                if h.get("type") == "command":
                    cmds.append(h["command"])
        return cmds

    def test_apply_writes_canonical_wrapper(self):
        r = self._install()
        self.assertEqual(r.returncode, 0, r.stderr)
        cmds = self._genome_cmds()
        self.assertEqual(len(cmds), 1)
        self.assertIn("genome-hook", cmds[0])
        self.assertIn(" guard", cmds[0])
        self.assertNotIn("genome guard --json", cmds[0])
        self.assertNotIn("genome guard --enforce", cmds[0])
        # The wrapper itself was installed — ~/.local/bin when it exists,
        # ~/.config/genome/ otherwise (a fresh temp HOME has no .local/bin).
        wrapper = Path(cmds[0].replace("env GENOME_GUARD_ENFORCE=1 ", "")
                       .rsplit(" guard", 1)[0])
        self.assertTrue(wrapper.is_file(), f"wrapper missing: {wrapper}")
        self.assertTrue(os.access(wrapper, os.X_OK))
        self.assertIn("fail-open", wrapper.read_text()[:600].lower()
                      .replace("fail open", "fail-open"))

    def test_apply_emits_tight_matcher(self):
        # 2026-12-26-2: an empty matcher ran the whole guard pipeline on every
        # Read/Grep/Glob. The merged entry must name only the tools guard can
        # deny — parity with plugins/claude-code/hooks/hooks.json.
        r = self._install()
        self.assertEqual(r.returncode, 0, r.stderr)
        groups = self._settings().get("hooks", {}).get("PreToolUse", [])
        genome_groups = [g for g in groups
                         if any("genome-hook" in str(h.get("command") or "")
                                for h in g.get("hooks", []) if isinstance(h, dict))]
        self.assertEqual(len(genome_groups), 1)
        self.assertEqual(genome_groups[0].get("matcher"),
                         "Write|Edit|MultiEdit|NotebookEdit|Bash")

    def test_apply_repairs_legacy_raw_entry(self):
        claude = self.home / ".claude"
        claude.mkdir(parents=True)
        legacy = {"hooks": {"PreToolUse": [
            {"matcher": "", "hooks": [
                {"type": "command",
                 "command": "env GENOME_GUARD_ENFORCE=1 /old/path/genome guard --enforce --json"}]},
            {"matcher": "Bash", "hooks": [
                {"type": "command", "command": "echo hi"}]}]}}
        (claude / "settings.json").write_text(json.dumps(legacy))
        r = self._install()
        self.assertEqual(r.returncode, 0, r.stderr)
        cmds = self._genome_cmds()
        genome_cmds = [c for c in cmds if "genome" in c]
        self.assertEqual(len(genome_cmds), 1, cmds)
        self.assertIn("genome-hook", genome_cmds[0])
        # The legacy entry carried enforce -> it is preserved.
        self.assertIn("GENOME_GUARD_ENFORCE=1", genome_cmds[0])
        # Unrelated hooks survive untouched.
        self.assertIn("echo hi", cmds)
        # Idempotent: a second run converges to the same single entry.
        r2 = self._install()
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(len([c for c in self._genome_cmds() if "genome" in c]), 1)


class InstallShDowngrade(unittest.TestCase):
    """Case 9: install.sh refuses a silent downgrade and honors
    --force-downgrade. Only the version gate is asserted for the force path —
    what happens after the gate is the ordinary install chain."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="genome-install-")
        self.root = Path(self._tmp.name)
        self.home = self.root / "home"
        (self.home / ".local" / "bin").mkdir(parents=True)
        self.env = dict(os.environ)
        self.env.update({
            "HOME": str(self.home),
            "XDG_STATE_HOME": str(self.root / "state"),
            "XDG_CACHE_HOME": str(self.root / "cache"),
            "XDG_DATA_HOME": str(self.root / "data"),
            "XDG_CONFIG_HOME": str(self.root / "config"),
            # The --force-downgrade path runs install.sh -> build.py; keep it
            # from writing a transient row to scripts/releases.txt.
            "GENOME_NO_LEDGER": "1",
        })
        # A "newer" installed genome the version gate must refuse to downgrade.
        fake = self.home / ".local" / "bin" / "genome"
        fake.write_text('#!/bin/sh\n[ "$1" = "--version" ] && { echo "genome 2026.12.99-9"; exit 0; }\n'
                        'echo "fake"; exit 0\n')
        fake.chmod(0o755)
        self.fake = fake

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, *args: str, timeout: int = 300) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(INSTALL_SH), "--from-local", str(REPO), *args],
                              capture_output=True, text=True, timeout=timeout, env=self.env)

    def test_downgrade_refused_without_flag(self):
        before = hashlib.sha256(self.fake.read_bytes()).hexdigest()
        r = self._run()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refusing to downgrade", r.stderr + r.stdout)
        self.assertIn("2026.12.99-9", r.stderr + r.stdout)
        # Zero modification: the installed binary is byte-identical.
        self.assertEqual(hashlib.sha256(self.fake.read_bytes()).hexdigest(), before)
        self.assertFalse((self.home / ".local" / "bin" / "genome-hook").exists())

    def test_force_downgrade_passes_the_gate(self):
        r = self._run("--force-downgrade", timeout=600)
        out = r.stdout + r.stderr
        self.assertIn("downgrading genome 2026.12.99-9", out)
        self.assertNotIn("refusing to downgrade", out)
        # If the install chain completed, the wrapper landed beside the
        # installed genome wherever the install rung put it.
        if r.returncode == 0:
            # The install rung may land outside $HOME (uv tool dir honours
            # XDG_DATA_HOME), so search the whole isolated root.
            self.assertTrue(list(self.root.rglob("genome-hook")),
                            "genome-hook missing after successful install")


class ReleaseGateSubcommands(unittest.TestCase):
    """Case 10: every genome subcommand the hook surface can invoke must exist
    in `genome --help` — the skew class this whole change exists to kill."""

    HOOK_FILES = [HOOK, ADAPTER]
    KNOWN_SUBS = {
        "ask", "close", "init", "lint", "doctor", "guard", "install",
        "learn-queue", "layout", "skill-link", "mcp", "serve", "hooks",
        "graph", "verify", "upgrade", "wake", "kb", "index", "atlas",
        "place", "rec", "archive", "q", "outline", "build", "check",
    }

    def _hook_subcommands(self) -> set[str]:
        subs = set()
        for f in self.HOOK_FILES:
            text = f.read_text()
            # `<bin-var> <sub> ...` and literal `genome <sub>` invocations.
            for m in re.finditer(
                    r'(?:\$\{?(?:BIN|bin|GENOME|genome)\}?|genome)\s+'
                    r'([a-z][a-z-]*)(?=[\s"\'|;&)\]}]|$)', text):
                tok = m.group(1)
                if tok in self.KNOWN_SUBS:
                    subs.add(tok)
        return subs

    def test_help_covers_hook_subcommands(self):
        r = subprocess.run([sys.executable, str(GENOME), "--help"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        help_text = r.stdout
        # --help lists subcommands as `  {a,b,c}` groups or `  name` rows.
        invoked = self._hook_subcommands()
        self.assertIn("guard", invoked, "sanity: hooks must invoke `guard`")
        missing = {s for s in invoked
                   if not re.search(rf'(?<![\w-]){re.escape(s)}(?![\w-])', help_text)}
        self.assertEqual(missing, set(),
                         f"hook-referenced subcommands absent from `genome --help`: {missing}")

    def test_hook_scripts_are_executable_and_present(self):
        for f in self.HOOK_FILES:
            self.assertTrue(f.is_file(), f"{f} missing")
        self.assertTrue(os.access(HOOK, os.X_OK), "scripts/genome-hook not executable")


if __name__ == "__main__":
    unittest.main()
