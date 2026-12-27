#!/usr/bin/env python3
"""WP-5 self-check: domains/*.toml packs, the DOMAINS embed, the apply merge,
the doctor uv-shim fix, and the plugin de-bloat.

Run: python3 scripts/test_v2_domains_debloat.py [case ...]   (stdlib only;
every case builds its own throwaway repo — the live tree is never touched)

Coverage map to the WP-5 acceptance criteria:
  packs_load_both_sources      all six packs validate from embedded DOMAINS
                               AND from domains/ dirs (repo + env override)
  detect_identifies_fixtures   synthetic rust/python/ts-web/lean/empirical/
                               corpus repos each rank their own pack first,
                               and package.json alone does NOT match ts-web
  apply_dry_run_and_write      dry-run writes nothing; --write merges
                               [domains]/[structure]/[layout] without ever
                               destroying a key the repo already declared
  lint_domains_e336            unknown pack names and broken pack files are
                               E336 findings, not crashes
  vendored_copy_carries_packs  a bare scripts/genome copy with no domains/
                               dir beside it still lists + detects (D1)
  doctor_ignores_uv_shim       the guard-hook audit resolves a uv entry-point
                               shim to site-packages project_genome/_genome.py
  adapter_fails_open           the slimmed guard-adapter.sh exits 0 with a
                               skew breadcrumb when no genome-hook exists
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

G = str(Path(os.environ.get("GENOME_UNDER_TEST") or Path(__file__).with_name("genome")))
REPO_ROOT = Path(__file__).resolve().parent.parent
ADAPTER = REPO_ROOT / "plugins" / "claude-code" / "scripts" / "guard-adapter.sh"
ERR = 2
CASES: dict = {}
SIX = {"rust", "python", "ts-web", "lean", "empirical", "corpus"}


def case(fn):
    CASES[fn.__name__] = fn
    return fn


def run(cwd, *args, ok=True, env=None, genome=None):
    r = subprocess.run([sys.executable, genome or G, *args], cwd=cwd,
                       capture_output=True, text=True,
                       env={**os.environ, "GENOME_AGENT_ID": "tester", **(env or {})})
    if ok and r.returncode != 0:
        raise AssertionError(f"genome {' '.join(args)} -> {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


def fixture(root: Path, name: str, files=()) -> Path:
    """A minimal genome repo: empty-ish genome.toml plus the given paths."""
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "genome.toml").write_text("# fixture\n")
    for f in files:
        p = d / f
        if f.endswith("/"):
            p.mkdir(parents=True, exist_ok=True)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("fixture\n")
    return d


def pack_toml(name: str, detect: str = "custom-marker.txt") -> str:
    return (f'schema = 1\nname = "{name}"\nversion = 1\n'
            f'description = "test pack {name}"\ndetect = ["{detect}"]\n')


# ---------------------------------------------------------------- pack sources

@case
def packs_load_both_sources(root: Path) -> None:
    """All six embedded packs validate; repo-local domains/ and
    GENOME_DOMAINS_DIR packs load alongside them; a same-named dir pack
    overrides the embedded one (precedence: embedded < dirs < env < cwd)."""
    repo = fixture(root, "repo")
    # embedded: `domains validate` with no dir checks embedded + discovered
    r = run(repo, "domains", "validate")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "clean" in r.stdout
    # list: exactly the six embedded packs, all valid
    r = run(repo, "domains", "list", "--json")
    packs = {p["name"]: p for p in json.loads(r.stdout)["packs"]}
    assert SIX <= set(packs), sorted(packs)
    assert all(packs[n]["valid"] for n in SIX), packs
    # show returns the pack TOML itself
    r = run(repo, "domains", "show", "rust")
    assert 'name = "rust"' in r.stdout and "cargo test --locked" in r.stdout
    # repo-local domains/ dir adds a pack the embed does not carry
    dd = repo / "domains"
    dd.mkdir()
    (dd / "custom.toml").write_text(pack_toml("custom"))
    r = run(repo, "domains", "list", "--json")
    names = {p["name"] for p in json.loads(r.stdout)["packs"]}
    assert "custom" in names and SIX <= names
    # GENOME_DOMAINS_DIR adds another, and overrides a same-named embedded pack
    envd = root / "envdom"
    envd.mkdir()
    (envd / "envpack.toml").write_text(pack_toml("envpack"))
    (envd / "rust.toml").write_text(
        'schema = 1\nname = "rust"\nversion = 99\ndescription = "override"\n'
        'detect = ["Cargo.toml"]\n')
    r = run(repo, "domains", "list", "--json", env={"GENOME_DOMAINS_DIR": str(envd)})
    packs = {p["name"]: p for p in json.loads(r.stdout)["packs"]}
    assert packs["envpack"]["valid"] and packs["rust"]["version"] == 99, packs
    # [domains] extra_dirs is the third source
    repo2 = fixture(root, "repo2")
    (repo2 / "genome.toml").write_text(
        '[domains]\nextra_dirs = ["genome/domains"]\n')
    ed = repo2 / "genome" / "domains"
    ed.mkdir(parents=True)
    (ed / "extrapack.toml").write_text(pack_toml("extrapack"))
    r = run(repo2, "domains", "list", "--json")
    names = {p["name"] for p in json.loads(r.stdout)["packs"]}
    assert "extrapack" in names, names
    # an unknown name dies honestly, not with a traceback
    r = run(repo, "domains", "show", "nosuchpack", ok=False)
    assert r.returncode != 0 and "unknown domain pack" in (r.stdout + r.stderr)
    assert "Traceback" not in r.stderr


@case
def detect_identifies_fixtures(root: Path) -> None:
    """Each synthetic repo ranks its own pack first; the ts-web conjunction
    means package.json alone does NOT match."""
    fixtures = {
        "rust": ["Cargo.toml"],
        "python": ["pyproject.toml"],
        "ts-web": ["package.json", "tsconfig.json"],
        "lean": ["lakefile.toml"],
        "empirical": ["experiments/"],
        "corpus": ["corpus.toml"],
    }
    for dom, files in fixtures.items():
        d = fixture(root, dom, files)
        r = run(d, "domains", "detect", "--json")
        matches = json.loads(r.stdout)["matches"]
        assert matches and matches[0]["name"] == dom, (dom, matches)
    # JS-only: package.json without tsconfig must not match ts-web
    d = fixture(root, "jsonly", ["package.json"])
    r = run(d, "domains", "detect", "--json")
    names = {m["name"] for m in json.loads(r.stdout)["matches"]}
    assert "ts-web" not in names, names
    # and the plain-text form names the winner too
    r = run(d, "domains", "detect")
    assert "ts-web" not in r.stdout


# ---------------------------------------------------------------- apply merge

@case
def apply_dry_run_and_write(root: Path) -> None:
    """Dry-run prints the fragment and writes nothing; --write merges
    [domains] packs + suggested [structure]/[layout] keys while every key the
    repo already declared stays byte-identical in value."""
    repo = fixture(root, "repo", ["Cargo.toml"])
    (repo / "genome.toml").write_text(
        '# fixture\n\n[layout]\nkind = "mixed"\n'
        'allowed_top_dirs = ["custom-dir"]\n\n'
        '[structure]\nkind = "kb"\n')
    before = (repo / "genome.toml").read_text()
    # dry-run: fragment shown, file untouched
    r = run(repo, "domains", "apply", "rust")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "dry-run" in r.stdout and "packs" in r.stdout
    assert (repo / "genome.toml").read_text() == before
    # --write: merges
    r = run(repo, "domains", "apply", "rust", "--write")
    assert r.returncode == 0, r.stdout + r.stderr
    import tomllib
    doc = tomllib.loads((repo / "genome.toml").read_text())
    assert doc["domains"]["packs"] == ["rust"]
    # repo-declared keys win: kind stays "mixed"/"kb", allowed_top_dirs intact
    assert doc["layout"]["kind"] == "mixed"
    assert doc["layout"]["allowed_top_dirs"] == ["custom-dir"]
    # absent keys get the pack's suggestion
    assert doc["layout"]["allowed_top_files"] == [
        "Cargo.toml", "Cargo.lock", "rust-toolchain", "rust-toolchain.toml",
        "rustfmt.toml", "clippy.toml"]
    assert doc["layout"]["allowed_nested_globs"] == ["crates/*"]
    assert doc["structure"]["kind"] == "kb"          # declared — untouched
    assert doc["structure"]["manifest"] == "Cargo.toml"  # absent — suggested
    # the merged repo now lints clean under --only domains and the module is on
    r = run(repo, "lint", "--only", "domains")
    assert r.returncode == 0, r.stdout + r.stderr
    mods = run(repo, "modules").stdout
    assert "[x] domains" in mods
    # idempotent: a second --write does not duplicate the pack or the keys
    r = run(repo, "domains", "apply", "rust", "--write")
    doc2 = tomllib.loads((repo / "genome.toml").read_text())
    assert doc2["domains"]["packs"] == ["rust"]
    # auto-detect apply: no name -> the only matching pack is picked
    repo2 = fixture(root, "auto", ["lakefile.toml"])
    r = run(repo2, "domains", "apply")
    assert "lean" in r.stdout and "dry-run" in r.stdout
    assert "packs" in r.stdout and "[domains]" in r.stdout
    # ambiguous detection dies honestly instead of guessing
    repo3 = fixture(root, "amb", ["corpus.toml", "experiments/"])
    r = run(repo3, "domains", "apply", ok=False)
    assert r.returncode != 0 and "ambiguous" in (r.stdout + r.stderr)


# ---------------------------------------------------------------- lint E336

@case
def lint_domains_e336(root: Path) -> None:
    """Unknown pack names, unparsable pack files and malformed extra_dirs are
    E336 findings — never tracebacks."""
    repo = fixture(root, "repo")
    (repo / "genome.toml").write_text(
        '[domains]\npacks = ["nosuchpack"]\nextra_dirs = ["missing-dir"]\n')
    r = run(repo, "lint", "--only", "domains", ok=False)
    out = r.stdout + r.stderr
    assert "E336" in out and "nosuchpack" in out and "missing-dir" in out, out
    assert "Traceback" not in r.stderr
    # a broken pack file in a discovered dir is E336 too
    (repo / "domains").mkdir()
    (repo / "domains" / "bad.toml").write_text("this is = = not toml [")
    r = run(repo, "lint", "--only", "domains", ok=False)
    assert "E336" in r.stdout, r.stdout
    # `domains validate <dir>` reports the same findings with exit 1
    r = run(repo, "domains", "validate", str(repo / "domains"), ok=False)
    assert r.returncode == 1 and "E336" in r.stdout
    # schema violations: unknown key, bad name, wrong types
    bad = repo / "badpacks"
    bad.mkdir()
    (bad / "okname.toml").write_text(
        'schema = 1\nname = "other"\nversion = 1\n'
        'detect = ["x.txt"]\nbogus_key = 1\n')
    r = run(repo, "domains", "validate", str(bad), ok=False)
    assert r.returncode == 1
    assert "does not match its file" in r.stdout and "bogus_key" in r.stdout, r.stdout


# ---------------------------------------------------------------- packaging

@case
def vendored_copy_carries_packs(root: Path) -> None:
    """D1: a bare copy of scripts/genome with NO domains/ dir beside it still
    lists and detects the six embedded packs — the exact failure mode the
    BLUEPRINTS embed already solved."""
    vd = root / "vendored"
    vd.mkdir()
    vendored = vd / "genome"
    shutil.copy(G, vendored)
    vendored.chmod(0o755)
    repo = fixture(root, "repo", ["Cargo.toml"])
    r = run(repo, "domains", "list", "--json", genome=str(vendored))
    names = {p["name"] for p in json.loads(r.stdout)["packs"]}
    assert SIX <= names, names
    r = run(repo, "domains", "detect", "--json", genome=str(vendored))
    top = json.loads(r.stdout)["matches"][0]["name"]
    assert top == "rust", top
    # the built artifact really does carry the DOMAINS table
    assert "DOMAINS = {" in Path(G).read_text()


@case
def doctor_ignores_uv_shim(root: Path) -> None:
    """The guard-hook audit resolves a uv entry-point shim (no VERSION, bytes
    that match no release) through to site-packages project_genome/_genome.py
    and reports THAT — never the shim."""
    home = root / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [
        {"hooks": [{"type": "command",
                    "command": "env GENOME_GUARD_ENFORCE=1 /x/genome-hook guard"}]}]}}))
    uv = root / "uvtools"
    (uv / "bin").mkdir(parents=True)
    shim = uv / "bin" / "genome"
    # deliberately no 'VERSION' token anywhere in the first bytes — that is
    # exactly what makes _package_cli treat it as an entry-point shim
    shim.write_text("#!/bin/sh\n# uv tool console script\nexit 0\n")
    shim.chmod(0o755)
    sp = uv / "lib" / "python3.13" / "site-packages" / "project_genome"
    sp.mkdir(parents=True)
    shutil.copy(G, sp / "_genome.py")
    repo = fixture(root, "repo")
    env = {"HOME": str(home), "GENOME_HOOK_BIN": str(shim),
           "XDG_STATE_HOME": str(root / "state"),
           "XDG_CONFIG_HOME": str(root / "config"),
           "PATH": os.environ.get("PATH", "")}
    r = run(repo, "doctor", env=env)
    out = r.stdout + r.stderr
    assert "_genome.py" in out, out
    assert "via shim" in out, out
    assert "does not answer `guard --json`" not in out, out


@case
def adapter_fails_open_cleanly(root: Path) -> None:
    """WP-5 de-bloat: guard-adapter.sh is a thin genome-hook delegation. With
    no wrapper resolvable it exits 0 (D22) and leaves one skew breadcrumb —
    and the script still parses under sh -n."""
    home = root / "home"
    home.mkdir()
    state = root / "state"
    env = dict(os.environ)
    env.update({"HOME": str(home), "XDG_STATE_HOME": str(state),
                "PATH": "/usr/bin:/bin"})
    env.pop("GENOME_HOOK", None)
    env.pop("GENOME_HOOK_BIN", None)
    chk = subprocess.run(["sh", "-n", str(ADAPTER)], capture_output=True, text=True)
    assert chk.returncode == 0, chk.stderr
    r = subprocess.run(["sh", str(ADAPTER)],
                       input='{"tool_name":"Write","tool_input":{}}',
                       capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    assert "permissionDecision" not in r.stdout
    log = state / "genome" / "hook.log"
    assert log.is_file() and "skew:" in log.read_text(), "no skew breadcrumb"
    # delegation still works when the wrapper IS resolvable
    hook = REPO_ROOT / "scripts" / "genome-hook"
    env2 = dict(env)
    env2["GENOME_HOOK"] = str(hook)
    env2["GENOME_HOOK_BIN"] = G
    r2 = subprocess.run(["sh", str(ADAPTER)], input='{"tool_name":"Read"}',
                        capture_output=True, text=True, env=env2, timeout=30)
    # whatever the verdict, the wrapper owns it — the adapter just execs through
    assert r2.returncode in (0, 2), (r2.returncode, r2.stderr)


def _one(name: str) -> tuple[str, bool, str]:
    with tempfile.TemporaryDirectory() as d:
        try:
            CASES[name](Path(d))
            return name, True, ""
        except Exception:
            return name, False, traceback.format_exc()


def main() -> None:
    names = sys.argv[1:] or list(CASES)
    unknown = [n for n in names if n not in CASES]
    if unknown:
        sys.exit(f"unknown case(s): {unknown}; known: {list(CASES)}")
    failed = []
    for n in names:
        name, ok, tb = _one(n)
        if ok:
            print(f"ok    {name}", flush=True)
        else:
            failed.append(name)
            print(f"FAIL  {name}\n" + "".join("      " + l for l in tb.splitlines(True)), flush=True)
    print(f"test_v2_domains_debloat: {len(names) - len(failed)}/{len(names)} cases ok"
          + (f"; FAILED: {', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
