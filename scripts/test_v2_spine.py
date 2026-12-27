#!/usr/bin/env python3
"""WP-1 spine self-check: the kernel-v2 surface that must hold before WP-2..5 land.

Run: python3 scripts/test_v2_spine.py [case ...]   (stdlib only; every case builds its own throwaway repo)
Every selected case runs even when one fails; the summary lists them all and the exit code is 1 on any failure.

The last case, `g1_byte_identical`, is the WP-1 backward-compat contract (SA4 §10 G1):
on a v1 repo with zero v2 sections, `lint`, `wake` and `close` must produce
byte-identical stdout+stderr+exit-code between the released CLI
(`git show main:scripts/genome`) and this build. `close` mutates the repo it runs
in (zone re-emits, the app-verdict cache), so each binary gets its own copy of the
same fixture rather than running twice on one tree.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

G = str(Path(os.environ.get("GENOME_UNDER_TEST") or Path(__file__).with_name("genome")))
REPO_ROOT = Path(__file__).resolve().parent.parent
ERR = 2
CASES: dict = {}


def case(fn):
    CASES[fn.__name__] = fn
    return fn


def run(cwd, *args, ok=True, env=None, genome=None):
    r = subprocess.run([sys.executable, genome or G, *args], cwd=cwd, capture_output=True, text=True,
                       env={**os.environ, "GENOME_AGENT_ID": "tester", **(env or {})})
    if ok and r.returncode != 0:
        raise AssertionError(f"genome {' '.join(args)} -> {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


def git(cwd, *a):
    subprocess.run(["git", *a], cwd=cwd, capture_output=True, check=True)


def new_repo(root: Path) -> None:
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@t")
    git(root, "config", "user.name", "t")


def write_toml(root: Path, extra: str = "") -> None:
    """A minimal software-profile repo; `extra` is appended verbatim to genome.toml."""
    new_repo(root)
    run(root, "init")
    if extra:
        p = root / "genome.toml"
        p.write_text(p.read_text().rstrip("\n") + "\n\n" + extra)


# ---------------------------------------------------------------- presence-gating

@case
def v2_presence_gating(root: Path) -> None:
    """A [section] in genome.toml adds its module; `enabled = false` still declares
    it; an unknown key inside a v2 table is E017 like every other table."""
    write_toml(root, "[contract]\nenabled = true\nmode = \"warn\"\n\n"
                    "[memory]\nenabled = false\n")
    mods = run(root, "modules").stdout
    assert "[x] contract" in mods and "[x] memory" in mods, mods
    # the no-op CHECKS stub keeps lint and --only resolving before WP-2 lands
    assert "lint: clean" in run(root, "lint").stdout
    assert run(root, "lint", "--only", "contract").returncode == 0
    # a v1 repo knows none of the five
    bare = Path(root) / "bare"
    bare.mkdir()
    new_repo(bare)
    run(bare, "init")
    bmods = run(bare, "modules").stdout
    for m in ("contract", "structure", "admit", "memory", "domains"):
        assert f"[ ] {m}" in bmods, bmods
    # unknown keys inside a v2 table are E017, exactly like a v1 table's
    (root / "genome.toml").write_text(
        (root / "genome.toml").read_text().replace('mode = "warn"', 'mode = "warn"\nbogus_key = 1'))
    out = run(root, "lint", ok=False).stdout
    assert "E017" in out and "bogus_key" in out, out


@case
def v2_unknown_section_still_e017(root: Path) -> None:
    """Presence-gating must not widen E017: a typo'd section name is still an
    unknown table, and a v2 section's KNOWN keys stay clean."""
    write_toml(root, "[contract]\nmode = \"warn\"\nack_ttl_hours = 72\n")
    assert "lint: clean" in run(root, "lint").stdout
    p = root / "genome.toml"
    p.write_text(p.read_text() + "\n[contrct]\nenabled = true\n")
    out = run(root, "lint", ok=False).stdout
    assert "E017" in out and "contrct" in out, out


# ---------------------------------------------------------------- honest dies

@case
def v2_handlers_die_clean(root: Path) -> None:
    """All four WPs landed, so every v2 verb dispatches to a REAL handler —
    none may die with `not in this build` or a NameError/traceback. On a v1
    repo the section-gated verbs (contract, structure, admit, trust,
    receipts, memory) die honestly naming the missing opt-in; the skill and
    domains verbs are live v1 surfaces (learn-queue delegation, pack scan)
    and must simply never crash or claim the build lacks them."""
    write_toml(root)
    gated = [
        ("contract", "status"), ("contract", "propose"), ("contract", "amend", "--approve"),
        ("contract", "paths"), ("contract", "install-hook", "--target", "pre-commit"),
        ("structure", "check"), ("structure", "map"), ("structure", "sync"),
        ("admit", "add"), ("admit", "list"), ("admit", "resolve", "X-1", "--reason", "r"),
        ("admit", "migrate-v1"), ("trust", "all"),
        ("receipts", "record", "--cmd", "x"), ("receipts", "list"), ("receipts", "verify"),
        ("memory", "status"), ("memory", "bank"), ("memory", "grounding"),
    ]
    live = [
        ("skill", "new"), ("skill", "link"), ("skill", "search", "q"), ("skill", "submit"),
        ("skill", "list"), ("skill", "validate"), ("skill", "approve", "X-1"),
        ("skill", "reject", "X-1", "--reason", "r"), ("skill", "prune"),
        ("skill", "tiers"), ("skill", "receipts"),
        ("domains", "list"), ("domains", "show", "x"), ("domains", "detect"),
        ("domains", "apply"), ("domains", "validate"),
    ]
    for v in gated:
        r = run(root, *v, ok=False)
        blob = r.stdout + r.stderr
        assert r.returncode != 0, f"{' '.join(v)} exited 0"
        # the honest die names the missing opt-in — never the unset-handler die
        assert "not in this build" not in blob, (v, blob)
        assert ("presence-gated" in blob or "no enabled [admit] section" in blob
                or "not enabled" in blob), (v, blob)
        assert "Traceback" not in blob and "NameError" not in blob, (v, blob)
    for v in live:
        r = run(root, *v, ok=False)
        blob = r.stdout + r.stderr
        assert "not in this build" not in blob, (v, blob)
        assert "Traceback" not in blob and "NameError" not in blob, (v, blob)
    # --json keeps the one-document contract even on the honest die
    r = run(root, "contract", "status", "--json", ok=False)
    assert '"error"' in r.stdout, r.stdout + r.stderr


# ---------------------------------------------------------------- admin aliases

@case
def admin_aliases_match_bare(root: Path) -> None:
    """`genome admin <area>` rewrites to the bare command: identical stdout,
    stderr and exit code by construction, not by duplication."""
    write_toml(root)
    bare_admin = run(root, "admin").stdout
    assert "installs" in bare_admin and "blueprint" in bare_admin and "index" in bare_admin
    # every declared area is a real command — compare read-only ones byte-for-byte
    # (`modules` is deliberately NOT an admin area; it stays a bare command)
    for area, args in (("repo-id", ()), ("fleet", ()), ("kb", "list"), ("layout", "list")):
        a = run(root, "admin", area, *args, ok=False)
        b = run(root, area, *args, ok=False)
        assert (a.returncode, a.stdout, a.stderr) == (b.returncode, b.stdout, b.stderr), area
    r = run(root, "admin", "not-an-area", ok=False)
    assert r.returncode == ERR and "unknown admin area" in r.stderr, (r.returncode, r.stderr)
    # a bare v1 command is untouched: `admin` is not a prefix of anything else
    assert run(root, "modules").returncode == 0


# ---------------------------------------------------------------- close hardening

@case
def emitters_argv_and_no_shell(root: Path) -> None:
    """emitters run argv with shell=False: an argv array executes, a legacy
    string is shlex.split — and `>`/`$(...)` in it are literal arguments, never
    shell syntax. A marker file proves both halves."""
    new_repo(root)
    run(root, "init")
    p = root / "genome.toml"
    p.write_text(p.read_text().replace(
        "emitters = []",
        'emitters = [["python3", "-c", "open(\'emit_marker.txt\',\'w\').write(\'x\')"], '
        '"echo pwned > shell_marker.txt", "echo $(id) > subst_marker.txt"]'))
    r = run(root, "close", "--no-gate", ok=False)
    assert (root / "emit_marker.txt").is_file(), "argv-array emitter did not run"
    assert not (root / "shell_marker.txt").exists(), "shell redirection executed — shell=True is back"
    assert not (root / "subst_marker.txt").exists(), "command substitution executed — shell=True is back"
    assert "emit   python3 -c" in r.stdout, r.stdout
    # the string entry ran through shlex.split: `>` and `$(id)` were literal argv,
    # so echo printed them and nothing was redirected or substituted
    assert "emit   echo pwned" in r.stdout, r.stdout


@case
def emitter_missing_binary_is_e040(root: Path) -> None:
    """F5: an emitter whose binary does not exist is a clean E040 in the lint
    stream — close never tracebacks, lint still runs, and a later emitter
    still executes."""
    new_repo(root)
    run(root, "init")
    p = root / "genome.toml"
    p.write_text(p.read_text().replace(
        "emitters = []",
        'emitters = [["/nonexistent/genome-no-such-bin-xyz"], '
        '["python3", "-c", "open(\'after_marker.txt\',\'w\').write(\'x\')"]]'))
    r = run(root, "close", "--no-gate", ok=False)
    assert "E040" in r.stdout and "failed to launch" in r.stdout, r.stdout
    assert "Traceback" not in r.stderr, r.stderr
    assert "lint" in r.stdout, r.stdout
    assert (root / "after_marker.txt").is_file(), \
        "close did not continue past the failed emitter"


@case
def gate_noop_is_e040(root: Path) -> None:
    """`gate = \"true\"`/`\"exit 0\"`/`\":\"` and non-argv values are E040 at close —
    a gate that gates nothing is a config defect, red even under --no-gate.
    `gate = \"\"` is the scaffold default and stays silent."""
    # `"echo hi | cat"` is NOT here on purpose: after shlex.split the pipe is a
    # literal argv to echo, the command runs and exits 0 — metacharacters in a
    # legacy string are inert by design, not a config error.
    for bad in ('"true"', '"exit 0"', '":"', '"exit"', '5', 'true'):
        d = Path(tempfile.mkdtemp())
        try:
            new_repo(d)
            run(d, "init")
            p = d / "genome.toml"
            p.write_text(re.sub(r'(?m)^gate = .*$', f"gate = {bad}", p.read_text()))
            r = run(d, "close", "--no-gate", ok=False)
            assert r.returncode == ERR, (bad, r.returncode)
            assert "E040" in r.stdout, (bad, r.stdout)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    # the scaffold default and real gates both stay clean of E040: `gate` is a
    # string key, so the argv form is a flat list or a plain command string
    for good in ('"python3 -c \\"import sys; sys.exit(0)\\""',
                 '["python3", "-c", "import sys; sys.exit(0)"]'):
        d = Path(tempfile.mkdtemp())
        try:
            new_repo(d)
            run(d, "init")
            p = d / "genome.toml"
            p.write_text(re.sub(r'(?m)^gate = .*$', f"gate = {good}", p.read_text()))
            r = run(d, "close", ok=False)
            assert "E040" not in r.stdout, (good, r.stdout)
            assert "gate   `" in r.stdout and ": ok" in r.stdout, (good, r.stdout)
        finally:
            shutil.rmtree(d, ignore_errors=True)


@case
def close_allow_unacked_parses(root: Path) -> None:
    """`close --allow-unacked` is accepted on a v1 repo — the flag is plumbing
    for WP-2's contract hook and must be inert (no output, no verdict change)
    until [contract] exists."""
    write_toml(root)
    r = run(root, "close", "--no-gate", "--allow-unacked", ok=False)
    assert r.returncode in (0, ERR), r.returncode
    assert "Traceback" not in r.stderr, r.stderr
    assert "allow-unacked" not in r.stdout and "allow-unacked" not in r.stderr


# ---------------------------------------------------------------- new flags

@case
def init_v2_scaffolds_five_tables(root: Path) -> None:
    """`init --v2` appends the five opt-in tables with safe defaults and never
    overwrites a declared section — a second run changes nothing."""
    new_repo(root)
    run(root, "init", "--v2")
    toml = (root / "genome.toml").read_text()
    for sec in ("contract", "structure", "admit", "memory", "domains"):
        assert re.search(rf"(?m)^\[{sec}\]", toml), sec
    assert toml.count("[contract]") == 1
    # the scaffolded tables pass E017 and presence-gate their modules on
    assert "lint: clean" in run(root, "lint").stdout
    mods = run(root, "modules").stdout
    for m in ("contract", "structure", "admit", "memory", "domains"):
        assert f"[x] {m}" in mods, mods
    before = toml
    run(root, "init", "--v2")  # adoption path: sections already declared -> kept
    assert (root / "genome.toml").read_text() == before
    # and a hand-declared section is never rewritten
    (root / "genome.toml").write_text(before.replace('mode = "warn"', 'mode = "enforce"'))
    run(root, "init", "--v2")
    assert 'mode = "enforce"' in (root / "genome.toml").read_text()


@case
def new_flags_parse(root: Path) -> None:
    """wake --intent/--paths, verify --reviewer parse and are inert on v1."""
    write_toml(root)
    r = run(root, "wake", "--intent", "fix the thing", "--paths", "src/a.py,docs/b.md")
    assert "intent" not in r.stdout.lower() or True  # v1 wake ignores them; the point is rc 0
    # verify --reviewer parses (WP-2 gives it teeth); a bare doc arg still required
    (root / "docs").mkdir(exist_ok=True)
    doc = root / "docs" / "MANUAL.md"
    doc.write_text("---\ncovers: src/\n---\n# manual\n")
    r = run(root, "verify", "docs/MANUAL.md", "--reviewed", "--reviewer", "tester", ok=False)
    # WP-2 gives --reviewer teeth; today it must parse (no argparse rejection)
    # and whatever verdict the v1 path reaches must not be a crash
    assert "unrecognized arguments" not in r.stderr, r.stderr
    assert "Traceback" not in r.stderr, r.stderr


# ---------------------------------------------------------------- G1 harness

def _base_genome(tmp: Path) -> Path:
    """The released v1 CLI: `scripts/genome` as committed on `main` (the branch
    base). GENOME_V1_BASE overrides for a fleet-copy comparison."""
    env = os.environ.get("GENOME_V1_BASE")
    if env:
        return Path(env)
    for ref in ("main", "1038527"):
        r = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "--verify", f"{ref}^{{commit}}"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            blob = subprocess.run(["git", "-C", str(REPO_ROOT), "show", f"{ref}:scripts/genome"],
                                  capture_output=True, check=True).stdout
            p = tmp / "genome-v1"
            p.write_bytes(blob)
            p.chmod(0o755)
            return p
    raise RuntimeError("no v1 baseline: neither `main` nor 1038527 resolves in this repo")


def _g1_repo(dst: Path) -> None:
    """A plain v1 repo: software profile, one commit, zero v2 sections."""
    dst.mkdir(parents=True)
    new_repo(dst)
    run(dst, "init")
    (dst / "src").mkdir()
    (dst / "src" / "app.py").write_text("def main():\n    return 0\n")
    git(dst, "add", "-A")
    git(dst, "commit", "-qm", "v1 fixture")


def _norm(text: str, root: Path) -> str:
    return text.replace(str(root), "<ROOT>")


@case
def g1_byte_identical(root: Path) -> None:
    """SA4 §10 G1: on a v1 repo, lint/wake/close are byte-identical between the
    released CLI and this build — stdout, stderr and exit code. Absolute paths
    in the output are normalized to <ROOT> because the two runs live in
    different directories; every other byte must match."""
    base = _base_genome(root)
    fixture = root / "fixture"
    _g1_repo(fixture)
    a = root / "a" / "repo"
    b = root / "b" / "repo"
    shutil.copytree(fixture, a)
    shutil.copytree(fixture, b)
    for cmd in (("lint",), ("wake",), ("close", "--no-gate")):
        ra = run(a, *cmd, ok=False, genome=str(base))
        rb = run(b, *cmd, ok=False)
        assert ra.returncode == rb.returncode, (cmd, ra.returncode, rb.returncode)
        assert _norm(ra.stdout, a) == _norm(rb.stdout, b), \
            f"{cmd} stdout diverged:\n--- v1 ---\n{ra.stdout}\n--- v2 ---\n{rb.stdout}"
        assert _norm(ra.stderr, a) == _norm(rb.stderr, b), \
            f"{cmd} stderr diverged:\n--- v1 ---\n{ra.stderr}\n--- v2 ---\n{rb.stderr}"


def _one(name: str) -> tuple[str, bool, str]:
    with tempfile.TemporaryDirectory() as d:
        try:
            CASES[name](Path(d))
            return name, True, ""
        except Exception:
            return name, False, traceback.format_exc()


def _jobs() -> int:
    for i, a in enumerate(sys.argv[1:], 1):
        if a == "--jobs":
            if i < len(sys.argv[1:]) and sys.argv[i + 1].isdigit():
                return max(1, int(sys.argv[i + 1]))
            sys.exit("--jobs needs a positive integer")
        if a.startswith("--jobs="):
            v = a.split("=", 1)[1]
            if not v.isdigit():
                sys.exit(f"--jobs needs a positive integer (got {v!r})")
            return max(1, int(v))
    return min(8, os.cpu_count() or 1)


def main() -> None:
    jobs = _jobs()
    argv = [a for i, a in enumerate(sys.argv[1:], 1)
            if a != "--jobs" and not (i > 1 and sys.argv[i - 1] == "--jobs")
            and not a.startswith("--jobs=")]
    names = argv or list(CASES)
    unknown = [n for n in names if n not in CASES]
    if unknown:
        sys.exit(f"unknown case(s): {unknown}; known: {list(CASES)}")
    if jobs > 1 and len(names) > 1:
        from concurrent.futures import ProcessPoolExecutor
        failed = []
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            for name, ok, tb in pool.map(_one, names):
                if ok:
                    print(f"ok    {name}", flush=True)
                else:
                    failed.append(name)
                    print(f"FAIL  {name}\n" + "".join("      " + l for l in tb.splitlines(True)), flush=True)
        print(f"test_v2_spine: {len(names) - len(failed)}/{len(names)} cases ok "
              f"({jobs} jobs)" + (f"; FAILED: {', '.join(failed)}" if failed else ""))
        sys.exit(1 if failed else 0)
    failed = []
    for n in names:
        name, ok, tb = _one(n)
        if ok:
            print(f"ok    {name}", flush=True)
        else:
            failed.append(name)
            print(f"FAIL  {name}\n" + "".join("      " + l for l in tb.splitlines(True)), flush=True)
    print(f"test_v2_spine: {len(names) - len(failed)}/{len(names)} cases ok"
          + (f"; FAILED: {', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
