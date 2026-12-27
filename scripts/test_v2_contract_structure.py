#!/usr/bin/env python3
"""WP-2 self-check: [contract] + [structure] + guard step 8 + verify --reviewer.

Run: python3 scripts/test_v2_contract_structure.py [case ...]
(stdlib only; every case builds its own throwaway repo)

Covers the WP-2 acceptance surface: the contract state machine and its
TTY/token amend gate, E038 close findings, guard step 8 ordering (E034 still
first), verify --reviewer hardening (E405/self-attestation/E044), the
bidirectional manifest<->tree drift checks per kind, the ephemeral denylist,
the shipped pre-commit hook in a scratch repo, and zero noise on a v1 repo.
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
ERR = 2
CASES: dict = {}


def case(fn):
    CASES[fn.__name__] = fn
    return fn


def run(cwd, *args, ok=True, env=None, genome=None, stdin=None):
    r = subprocess.run([sys.executable, genome or G, *args], cwd=cwd,
                       capture_output=True, text=True, input=stdin,
                       env={**os.environ, "GENOME_AGENT_ID": "tester",
                            **(env or {})})
    if ok and r.returncode != 0:
        raise AssertionError(f"genome {' '.join(args)} -> {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


def git(cwd, *a):
    subprocess.run(["git", *a], cwd=cwd, capture_output=True, check=True)


def new_repo(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@t")
    git(root, "config", "user.name", "t")


def commit_all(root: Path, msg: str = "c") -> None:
    git(root, "add", "-A")
    git(root, "commit", "-qm", msg)


def init_repo(root: Path, extra: str = "") -> None:
    """`genome init` software-profile repo + one commit; `extra` appended to genome.toml."""
    new_repo(root)
    run(root, "init")
    if extra:
        p = root / "genome.toml"
        p.write_text(p.read_text().rstrip("\n") + "\n\n" + extra)
    commit_all(root, "init")


CONTRACT = '[contract]\nmode = "warn"\n'


def contract_env(tmp: Path) -> dict:
    """Isolate the XDG pending-proposal store per case."""
    return {"GENOME_CONTRACT_DIR": str(tmp / "contract-state")}


def guard(root: Path, payload: dict, env=None) -> dict:
    r = run(root, "guard", ok=False, env=env, stdin=json.dumps(payload))
    return json.loads(r.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------- [contract] state machine

@case
def contract_status_propose_amend(root: Path) -> None:
    """status -> propose -> amend --approve: non-TTY without a token is refused
    (E045), GENOME_CONTRACT_APPROVE=1 is NOT a bypass, a propose-minted token
    approves, the trailer prints last, and the ADMITTED ledger gains a
    contract-approval row."""
    repo = root / "repo"
    init_repo(repo, CONTRACT)
    env = contract_env(root)

    st = run(repo, "contract", "status", "--json", env=env)
    doc = json.loads(st.stdout)
    assert doc["hash"] and doc["mode"] == "warn", doc
    paths = {p["path"] for p in doc["protected"]}
    assert "genome.toml" in paths and "docs/kb/ADMITTED.jsonl" in paths, paths

    prop = run(repo, "contract", "propose", "--json", env=env)
    pdoc = json.loads(prop.stdout)
    assert pdoc["pending_hash"] == doc["hash"] and pdoc["approve_token"], pdoc

    # non-TTY, no token -> refused even with the spoof env var set
    r = run(repo, "contract", "amend", "--approve",
            "--reviewer", "human", "--reason", "policy change",
            env={**env, "GENOME_CONTRACT_APPROVE": "1"}, ok=False)
    assert r.returncode == ERR and "E045" in (r.stdout + r.stderr), r.stdout + r.stderr

    # wrong token -> refused
    r = run(repo, "contract", "amend", "--approve",
            "--reviewer", "human", "--reason", "policy change",
            "--token", "deadbeef", env=env, ok=False)
    assert r.returncode == ERR and "E045" in (r.stdout + r.stderr), r.stdout + r.stderr

    # the propose-minted token approves; trailer is the LAST line
    r = run(repo, "contract", "amend", "--approve",
            "--reviewer", "human", "--reason", "policy change",
            "--token", pdoc["approve_token"], env=env)
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    assert lines[-1] == f"Contract-Ack: {doc['hash']}", r.stdout
    ledger = repo / "docs" / "kb" / "ADMITTED.jsonl"
    assert ledger.is_file()
    rows = [json.loads(l) for l in ledger.read_text().splitlines() if l.strip()]
    appr = [x for x in rows if x.get("kind") == "contract-approval"]
    assert appr and appr[0]["path_or_claim"] == f"contract:{doc['hash']}", rows
    assert appr[0]["owner"] == "human" and appr[0]["reason"] == "policy change"

    # after approval the same hash reads dirty-acked evidence in status
    st2 = json.loads(run(repo, "contract", "status", "--json", env=env).stdout)
    assert st2["hash"] == doc["hash"]


@case
def contract_paths_and_proposals(root: Path) -> None:
    """`contract paths` resolves entries to concrete paths; a glob entry that
    matches nothing contributes no row; proposals count rides status."""
    repo = root / "repo"
    init_repo(repo, CONTRACT + 'protected = ["genome.toml", "glob:docs/manuals/*.md", "role:agents"]\n')
    (repo / "docs" / "manuals").mkdir(parents=True)
    (repo / "docs" / "manuals" / "A.md").write_text("# a\n")
    commit_all(repo)
    env = contract_env(root)
    doc = json.loads(run(repo, "contract", "paths", "--json", env=env).stdout)
    paths = {r["path"] for r in doc["protected"]}
    assert "genome.toml" in paths and "docs/manuals/A.md" in paths \
        and "AGENTS.md" in paths, doc
    assert doc["count"] == len(paths) and doc["max"] == 15
    st = json.loads(run(repo, "contract", "status", "--json", env=env).stdout)
    assert st["proposals"] == 0


@case
def contract_e038_and_states(root: Path) -> None:
    """A dirty protected path reads dirty-unacked in status and surfaces as
    E038 through close's contract channel; after amend --approve it reads
    dirty-acked."""
    repo = root / "repo"
    init_repo(repo, CONTRACT)
    (repo / "docs" / "INTENT.md").write_text("# intent\n")
    commit_all(repo, "intent")
    env = contract_env(root)

    (repo / "docs" / "INTENT.md").write_text("# intent v2\n")
    st = json.loads(run(repo, "contract", "status", "--json", env=env).stdout)
    row = next(p for p in st["protected"] if p["path"] == "docs/INTENT.md")
    assert row["state"] == "dirty-unacked", st

    out = run(repo, "close", "--no-gate", ok=False, env=env).stdout
    assert "E038" in out and "docs/INTENT.md" in out, out

    # approve -> the same dirty path is now acked (approval row is the evidence)
    prop = json.loads(run(repo, "contract", "propose", "--json", env=env).stdout)
    run(repo, "contract", "amend", "--approve", "--reviewer", "human",
        "--reason", "intent update", "--token", prop["approve_token"], env=env)
    st = json.loads(run(repo, "contract", "status", "--json", env=env).stdout)
    row = next(p for p in st["protected"] if p["path"] == "docs/INTENT.md")
    assert row["state"] == "dirty-acked", st


@case
def contract_e044_reviewers_allowlist(root: Path) -> None:
    """[contract] reviewers non-empty -> amend --approve by a non-member dies E044."""
    repo = root / "repo"
    init_repo(repo, CONTRACT + 'reviewers = ["alice"]\n')
    env = contract_env(root)
    prop = json.loads(run(repo, "contract", "propose", "--json", env=env).stdout)
    r = run(repo, "contract", "amend", "--approve", "--reviewer", "mallory",
            "--reason", "x", "--token", prop["approve_token"], env=env, ok=False)
    assert r.returncode == ERR and "E044" in (r.stdout + r.stderr), r.stdout + r.stderr
    r = run(repo, "contract", "amend", "--approve", "--reviewer", "alice",
            "--reason", "x", "--token", prop["approve_token"], env=env)
    assert "Contract-Ack:" in r.stdout


# ---------------------------------------------------------------- guard step 8

@case
def guard_step8_contract(root: Path) -> None:
    """mode=enforce -> DENY E037 on a protected path, ALLOW elsewhere;
    mode=warn -> WARN; E034 (locked managed skill) still fires FIRST when a
    path is both protected and locked."""
    repo = root / "repo"
    init_repo(repo, '[contract]\nmode = "enforce"\n')
    # the guard pipeline is a module opt-in — enable it for this repo
    p = repo / "genome.toml"
    p.write_text(p.read_text().replace('modules = ["core"]',
                                       'modules = ["core", "guard"]'))
    write = {"tool_name": "Write",
             "tool_input": {"file_path": "genome.toml", "content": "x"}}
    d = guard(repo, write)
    assert d["decision"] == "DENY" and d["code"] == "E037", d
    ok = {"tool_name": "Write",
          "tool_input": {"file_path": "src/new.py", "content": "x"}}
    d = guard(repo, ok)
    assert d["decision"] == "ALLOW", d

    # warn mode -> WARN not DENY
    p = repo / "genome.toml"
    p.write_text(p.read_text().replace('mode = "enforce"', 'mode = "warn"'))
    d = guard(repo, write)
    assert d["decision"] == "WARN" and d["code"] == "E037", d

    # ci mode -> silent
    p.write_text(p.read_text().replace('mode = "warn"', 'mode = "ci"'))
    d = guard(repo, write)
    assert d["code"] != "E037", d

    # E034 first: a covers-manual inside a locked skill dir denies E034, not E037
    vault = repo / "vault"
    vault.mkdir()
    (vault / "NOTE.md").write_text("---\ncovers: src/\n---\n# note\n")
    tiers = root / "tiers.toml"
    tiers.write_text(f'[skills."vaultskill"]\ntier = "locked"\nroot = "{vault}"\n')
    tenv = {"GENOME_TIERS_PATH": str(tiers)}
    d = guard(repo, {"tool_name": "Write",
                     "tool_input": {"file_path": str(vault / "NOTE.md"),
                                    "content": "x"}}, env=tenv)
    assert d["code"] == "E034", d


# ---------------------------------------------------------------- verify --reviewer

@case
def verify_reviewer_hardening(root: Path) -> None:
    """On a [contract] repo: --reviewed without --reviewer dies E405; the
    current agent identity is refused as self-attestation; a covers_sha256 +
    verified_by receipt lands; drift then fires E406."""
    repo = root / "repo"
    init_repo(repo, CONTRACT)
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "app.py").write_text("x = 1\n")
    doc = repo / "docs" / "MANUAL.md"
    doc.parent.mkdir(exist_ok=True)
    doc.write_text("---\ncovers: src/app.py\n---\n# manual\n")
    commit_all(repo, "manual")

    r = run(repo, "verify", "docs/MANUAL.md", "--reviewed", ok=False)
    assert r.returncode == ERR and "E405" in (r.stdout + r.stderr), r.stdout + r.stderr

    # self-attestation: GENOME_AGENT_ID=tester is the current identity
    r = run(repo, "verify", "docs/MANUAL.md", "--reviewed",
            "--reviewer", "tester", ok=False)
    assert r.returncode != 0 and "self-attestation" in (r.stdout + r.stderr).lower(), \
        r.stdout + r.stderr

    r = run(repo, "verify", "docs/MANUAL.md", "--reviewed",
            "--reviewer", "alice")
    fm = doc.read_text()
    assert "verified_by" in fm and "alice" in fm and "covers_sha256" in fm, fm

    # drift the covered file -> E406 in lint
    (repo / "src" / "app.py").write_text("x = 2\n")
    out = run(repo, "lint", ok=False).stdout
    assert "E406" in out and "docs/MANUAL.md" in out, out


@case
def verify_reviewer_v1_inert(root: Path) -> None:
    """A v1 repo (no [contract]) keeps the old verify contract: --reviewer is
    optional and accepted, no E405."""
    repo = root / "repo"
    init_repo(repo)
    doc = repo / "docs" / "MANUAL.md"
    doc.parent.mkdir(exist_ok=True)
    doc.write_text("---\ncovers: src/\n---\n# manual\n")
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "a.py").write_text("x=1\n")
    commit_all(repo)
    r = run(repo, "verify", "docs/MANUAL.md", "--reviewed")
    assert "verified" in r.stdout
    assert "covers_sha256" not in doc.read_text()  # v1 receipts unchanged


# ---------------------------------------------------------------- [structure]

def _write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


@case
def structure_rust_bidirectional(root: Path) -> None:
    """Cargo workspace members <-> crates/*: a member with no dir is E320, a
    crate dir no member declares is E321, sync --apply allow-lists it."""
    repo = root / "repo"
    init_repo(repo, '[structure]\nkind = "rust"\n')
    _write(repo, "Cargo.toml",
           '[workspace]\nmembers = ["crates/foo", "crates/ghost"]\n')
    _write(repo, "crates/foo/Cargo.toml", '[package]\nname = "foo"\n')
    _write(repo, "crates/foo/src/lib.rs", "")
    commit_all(repo)

    out = run(repo, "structure", "check", ok=False).stdout
    assert "E320" in out and "crates/ghost" in out, out

    # undeclared crate dir -> E321
    _write(repo, "crates/sneaky/Cargo.toml", '[package]\nname = "sneaky"\n')
    out = run(repo, "structure", "check", ok=False).stdout
    assert "E321" in out and "crates/sneaky" in out, out

    # sync report proposes, --apply writes [structure] allow only
    r = run(repo, "structure", "sync", "--json")
    doc = json.loads(r.stdout)
    assert doc["undeclared"] == ["crates/sneaky"], doc
    r = run(repo, "structure", "sync", "--apply")
    assert "crates/sneaky" in (repo / "genome.toml").read_text()
    # foreign manifests are never written: Cargo.toml untouched
    assert '[package]\nname = "sneaky"' in (repo / "crates/sneaky/Cargo.toml").read_text()
    out = run(repo, "structure", "check", ok=False).stdout
    assert "E321" not in out, out  # allow entry covers it now


@case
def structure_python_and_ts(root: Path) -> None:
    """pyproject packages.find + package.json workspaces both drive M; nested
    container dirs no manifest declares are E321."""
    repo = root / "repo"
    init_repo(repo, '[structure]\nkind = "mixed"\n')
    _write(repo, "pyproject.toml",
           '[project]\nname = "x"\n\n[tool.setuptools.packages.find]\n'
           'where = ["src"]\ninclude = ["pkga", "pkgghost"]\n')
    _write(repo, "src/pkga/__init__.py", "")
    _write(repo, "package.json",
           '{"name":"w","workspaces":["packages/*"]}')
    _write(repo, "tsconfig.json", "{}")
    _write(repo, "packages/app/package.json", '{"name":"app"}')
    commit_all(repo)

    out = run(repo, "structure", "check", ok=False).stdout
    assert "E320" in out and "src/pkgghost" in out, out

    _write(repo, "libs/extra/pyproject.toml", '[project]\nname="e"\n')
    out = run(repo, "structure", "check", ok=False).stdout
    assert "E321" in out and "libs/extra" in out, out


@case
def structure_lean_and_empirical(root: Path) -> None:
    """lakefile.toml lean_lib roots -> M; experiments/*.toml need id+
    prereg_sha256 (W321 when missing)."""
    repo = root / "repo"
    init_repo(repo, '[structure]\nkind = "mixed"\n')
    _write(repo, "lakefile.toml",
           '[[lean_lib]]\nname = "Demo"\nroots = ["./Lake"]\n'
           '[[lean_exe]]\nname = "tool"\nroots = ["./App"]\n')
    _write(repo, "Lake/Demo.lean", "")
    _write(repo, "App/Main.lean", "")
    _write(repo, "experiments/study1.toml", 'id = "s1"\n')
    commit_all(repo)

    out = run(repo, "structure", "check", ok=False).stdout
    assert "prereg_sha256" in out, out  # W321 degraded manifest
    # declared+present lean roots produce no E320
    assert "E320" not in out, out

    _write(repo, "lakefile.toml",
           '[[lean_lib]]\nname = "Demo"\nroots = ["./Lake", "./Gone"]\n')
    out = run(repo, "structure", "check", ok=False).stdout
    assert "E320" in out and "Gone" in out, out


@case
def structure_ephemeral_denylist(root: Path) -> None:
    """A declaration that allows an ephemeral dir name is E322."""
    repo = root / "repo"
    init_repo(repo, '[structure]\nkind = "kb"\n\n'
                    '[layout]\nenabled = true\nallowed_top_dirs = ["src", "dist"]\n')
    out = run(repo, "lint", ok=False).stdout
    assert "E322" in out and "dist" in out, out


# ---------------------------------------------------------------- pre-commit hook

@case
def precommit_hook_blocks_unacked(root: Path) -> None:
    """The shipped hook refuses a commit staging a protected path without a
    current Contract-Ack, and passes once the amend+trailer flow lands."""
    repo = root / "repo"
    init_repo(repo, '[contract]\nmode = "enforce"\n')
    env = contract_env(root)
    # install the hook from the template (same bytes install-hook emits)
    run(repo, "contract", "install-hook", "--target", "pre-commit", "--apply")
    hook = repo / ".git" / "hooks" / "pre-commit"
    assert hook.is_file() and os.access(hook, os.X_OK)

    (repo / "docs" / "INTENT.md").write_text("# i\n")
    # Baseline commit must land BEFORE any ack exists. The hook resolves
    # GENOME_BIN-or-PATH `genome`; once a contract-capable genome is installed
    # on PATH the hook would (correctly) refuse this initial protected-path
    # commit. Point GENOME_BIN at a nonexistent path for the baseline only —
    # the hook's documented fail-open ("not on PATH — skipping") — so the case
    # stays deterministic regardless of the host's installed genome.
    git(repo, "add", "-A")
    subprocess.run(["git", "commit", "-qm", "intent"], cwd=repo, check=True,
                   env={**os.environ, "GENOME_BIN": "/nonexistent-genome"})
    (repo / "docs" / "INTENT.md").write_text("# i v2\n")
    git(repo, "add", "docs/INTENT.md")

    genv = {**env, "GENOME_BIN": G}
    r = subprocess.run(["git", "commit", "-qm", "change"], cwd=repo,
                       capture_output=True, text=True, env={**os.environ, **genv})
    assert r.returncode != 0 and "Contract-Ack" in r.stderr, r.stderr

    # approve + commit with the trailer -> the hook passes
    prop = json.loads(run(repo, "contract", "propose", "--json", env=env).stdout)
    run(repo, "contract", "amend", "--approve", "--reviewer", "human",
        "--reason", "intent", "--token", prop["approve_token"], env=env)
    h = json.loads(run(repo, "contract", "status", "--json", env=env).stdout)["hash"]
    r = subprocess.run(["git", "commit", "-qm", "change",
                        "-m", f"Contract-Ack: {h}"], cwd=repo,
                       capture_output=True, text=True, env={**os.environ, **genv})
    assert r.returncode == 0, r.stderr


@case
def precommit_hook_fails_loud_on_missing_chain_key(root: Path) -> None:
    """Regression: a GENOME_BIN whose `contract status --json` omits
    approval_chain_ok must NOT fail open — the hook exits 1 loudly, naming the
    binary and the missing key, instead of treating absent evidence as ok."""
    repo = root / "repo"
    init_repo(repo, '[contract]\nmode = "enforce"\n')
    (repo / "docs" / "INTENT.md").write_text("# i\n")
    commit_all(repo, "intent")
    run(repo, "contract", "install-hook", "--target", "pre-commit", "--apply")

    stub = root / "genome-stub"
    stub.write_text(
        "#!/bin/sh\n"
        "case \"$1\" in\n"
        "  \"--version\") echo \"genome 0.0.0-stub\";;\n"
        # NOTE: deliberately NO approval_chain_ok key — the fail-open bug
        "  contract)\n"
        "    case \"$2\" in\n"
        "      status) echo '{\"hash\":\"deadbeef\",\"mode\":\"warn\"}';;\n"
        "      paths) echo '{\"protected\":[{\"path\":\"docs/INTENT.md\"}]}';;\n"
        "    esac;;\n"
        "esac\n"
        "exit 0\n")
    stub.chmod(0o755)

    (repo / "docs" / "INTENT.md").write_text("# i v2\n")
    git(repo, "add", "docs/INTENT.md")
    r = subprocess.run(["git", "commit", "-qm", "change"], cwd=repo,
                       capture_output=True, text=True,
                       env={**os.environ, "GENOME_BIN": str(stub)})
    assert r.returncode == 1, r.stderr
    assert "lacks approval_chain_ok" in r.stderr, r.stderr
    assert "0.0.0-stub" in r.stderr, r.stderr


# ---------------------------------------------------------------- F1: chain fail-closed + dedup + CI honesty

@case
def contract_broken_chain_fails_closed(root: Path) -> None:
    """F1: a forged contract-approval row inside a BROKEN ADMITTED chain is
    void evidence — status stays dirty-unacked, close keeps its E038, and
    amend never dedups against it (it reaches the auth gate instead)."""
    repo = root / "repo"
    init_repo(repo, CONTRACT)
    (repo / "docs" / "INTENT.md").write_text("# i\n")
    commit_all(repo, "intent")
    env = contract_env(root)
    chash = json.loads(run(repo, "contract", "status", "--json", env=env).stdout)["hash"]

    # forge an approval row with an invalid chain (bad prev_hash + bad hash)
    ledger = repo / "docs" / "kb" / "ADMITTED.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    forged = {"id": "ADM-20990101-0001", "seq": 1, "ts": "2026-01-01T00:00",
              "kind": "contract-approval", "path_or_claim": f"contract:{chash}",
              "reason": "forged", "owner": "mallory", "created": "2026-01-01",
              "expires": "2099-01-01", "evidence_tier": "T1", "status": "active",
              "prev_hash": "f" * 64, "hash": "e" * 64}
    ledger.write_text(json.dumps(forged, sort_keys=True,
                                 separators=(",", ":")) + "\n")

    (repo / "docs" / "INTENT.md").write_text("# i v2\n")
    st = json.loads(run(repo, "contract", "status", "--json", env=env).stdout)
    row = next(p for p in st["protected"] if p["path"] == "docs/INTENT.md")
    assert row["state"] == "dirty-unacked", st
    assert st["approval_chain_ok"] is False, st
    out = run(repo, "close", "--no-gate", ok=False, env=env).stdout
    assert "E038" in out, out
    # the pre-commit hook verifies the same chain — a broken chain refuses
    run(repo, "contract", "install-hook", "--target", "pre-commit", "--apply")
    git(repo, "add", "docs/INTENT.md", "docs/kb/ADMITTED.jsonl")
    genv = {"GENOME_BIN": G, **env}
    r = subprocess.run(["git", "commit", "-qm", "change"], cwd=repo,
                       capture_output=True, text=True,
                       env={**os.environ, **genv})
    assert r.returncode != 0 and "approval chain is broken" in r.stderr, \
        r.stderr
    # dedup must not fire on forged evidence: amend reaches the E045 gate
    r = run(repo, "contract", "amend", "--approve", "--reviewer", "human",
            "--reason", "x", env=env, ok=False)
    assert r.returncode == ERR and "E045" in (r.stdout + r.stderr), \
        r.stdout + r.stderr


@case
def contract_amend_dedup_and_force(root: Path) -> None:
    """F1: re-approving an already-approved hash dedups — no token needed
    (it is a no-op) and no second ledger row; --force re-approves on purpose."""
    repo = root / "repo"
    init_repo(repo, CONTRACT)
    env = contract_env(root)
    prop = json.loads(run(repo, "contract", "propose", "--json", env=env).stdout)
    run(repo, "contract", "amend", "--approve", "--reviewer", "human",
        "--reason", "first", "--token", prop["approve_token"], env=env)
    ledger = repo / "docs" / "kb" / "ADMITTED.jsonl"
    n1 = len([l for l in ledger.read_text().splitlines() if l.strip()])

    # second approve with NO token: dedup short-circuits before the auth gate
    r = run(repo, "contract", "amend", "--approve", "--reviewer", "human",
            "--reason", "again", env=env)
    assert "already approved" in r.stdout, r.stdout
    assert len([l for l in ledger.read_text().splitlines() if l.strip()]) == n1

    # --force with a fresh token appends a deliberate second row
    prop2 = json.loads(run(repo, "contract", "propose", "--json", env=env).stdout)
    run(repo, "contract", "amend", "--approve", "--reviewer", "human",
        "--reason", "again", "--token", prop2["approve_token"], "--force",
        env=env)
    rows = [json.loads(l) for l in ledger.read_text().splitlines() if l.strip()]
    appr = [x for x in rows if x.get("kind") == "contract-approval"]
    assert len(appr) == 2, rows


@case
def contract_ci_template_enforces(root: Path) -> None:
    """F1: the shipped CI workflow's contract-lint step is ENFORCING — no
    `--advisory`, no `|| true` — and both shipped templates state the honest
    threat boundary (unkeyed chain + trailer = tamper-evident, not crypto)."""
    yml = (REPO_ROOT / "templates" / "ci" / "genome-contract.yml").read_text()
    lint_line = next(l for l in yml.splitlines() if "genome lint --code" in l)
    assert "--advisory" not in lint_line and "|| true" not in lint_line, lint_line
    assert "tamper-EVIDENT" in yml and "CODEOWNERS" in yml, yml[:400]
    hook = (REPO_ROOT / "templates" / "hooks"
            / "genome-contract-pre-commit").read_text()
    assert "tamper-EVIDENT" in hook and "F6" in hook, hook[:600]
    # the embedded emitter bytes ARE the shipped templates (no drift, F-11)
    repo = root / "repo"
    init_repo(repo, CONTRACT)
    doc = json.loads(run(repo, "contract", "install-hook", "--target", "ci",
                         "--json", env=contract_env(root)).stdout)
    assert doc["content"] == yml
    doc = json.loads(run(repo, "contract", "install-hook", "--target",
                         "pre-commit", "--json", env=contract_env(root)).stdout)
    assert doc["content"] == hook


# ---------------------------------------------------------------- F2: covers bare-dir normalization

@case
def covers_bare_dir_normalized(root: Path) -> None:
    """F2: `covers: src/` names a directory — it must match/hash everything
    under src/, never the empty set. No W404, W401 fires on a covered edit,
    and on a [contract] repo E406 fires off covers_sha256 drift."""
    # --- v1 path: W404 stays silent, W401 catches the covered edit
    repo = root / "repo"
    init_repo(repo)
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "app.py").write_text("x = 1\n")
    doc = repo / "docs" / "MANUAL.md"
    doc.parent.mkdir(exist_ok=True)
    doc.write_text("---\ncovers: src/\n---\n# manual\n")
    commit_all(repo, "manual")
    run(repo, "verify", "docs/MANUAL.md", "--reviewed")
    (repo / "src" / "app.py").write_text("x = 2\n")
    commit_all(repo, "edit")
    out = run(repo, "lint").stdout
    assert "W404" not in out, out
    assert "W401" in out and "src/app.py" in out, out

    # --- [contract] path: covers_sha256 drift fires E406 immediately
    repo2 = root / "repo2"
    init_repo(repo2, CONTRACT)
    (repo2 / "src").mkdir(exist_ok=True)
    (repo2 / "src" / "app.py").write_text("x = 1\n")
    doc2 = repo2 / "docs" / "MANUAL.md"
    doc2.parent.mkdir(exist_ok=True)
    doc2.write_text("---\ncovers: src/\n---\n# manual\n")
    commit_all(repo2, "manual")
    run(repo2, "verify", "docs/MANUAL.md", "--reviewed", "--reviewer", "human")
    (repo2 / "src" / "app.py").write_text("x = 2\n")
    commit_all(repo2, "edit")
    out = run(repo2, "lint", ok=False).stdout
    assert "E406" in out and "docs/MANUAL.md" in out, out
    assert "W404" not in out, out


# ---------------------------------------------------------------- F7: sync --apply ephemeral polish

@case
def structure_sync_preserves_ephemeral_allow(root: Path) -> None:
    """F7: `structure sync --apply` never proposes ephemeral dirs, carries a
    pre-existing E322 allow entry through verbatim (extra keys intact), and
    warns about it instead of silently rewriting."""
    repo = root / "repo"
    init_repo(repo, '[structure]\nkind = "kb"\n'
                    'allow = [{path = "dist", kind = "module", reason = "hand", '
                    'note = "keep-me"}]\n')
    # an undeclared tree container sync legitimately wants to allow
    (repo / "pkgs" / "pkg-a").mkdir(parents=True)
    (repo / "pkgs" / "pkg-a" / "package.json").write_text("{}\n")
    r = run(repo, "structure", "sync", "--apply")
    assert "pkgs/pkg-a" in r.stdout, r.stdout
    assert "ephemeral" in r.stdout and "dist" in r.stdout, r.stdout
    toml = (repo / "genome.toml").read_text()
    assert 'note = "keep-me"' in toml, toml
    assert 'path = "pkgs/pkg-a"' in toml, toml
    # the E322 finding still stands — sync warned, it did not silently fix
    out = run(repo, "lint", "--only", "structure", ok=False).stdout
    assert "E322" in out and "dist" in out, out


# ---------------------------------------------------------------- v1 silence

@case
def v1_repo_silent(root: Path) -> None:
    """Zero [contract]/[structure] -> the verbs die honestly, lint emits no
    contract/structure findings, guard ALLOWs."""
    repo = root / "repo"
    init_repo(repo)
    for cmd in (("contract", "status"), ("structure", "check")):
        r = run(repo, *cmd, ok=False)
        assert r.returncode == ERR and "presence-gated" in (r.stdout + r.stderr), \
            r.stdout + r.stderr
    out = run(repo, "lint").stdout
    for code in ("E037", "E038", "E320", "E321", "E040", "W033", "W034"):
        assert code not in out, out
    d = guard(repo, {"tool_name": "Write",
                     "tool_input": {"file_path": "genome.toml", "content": "x"}})
    assert d["code"] != "E037", d


# ---------------------------------------------------------------- runner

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
    return 1


def main() -> int:
    names = [a for a in sys.argv[1:] if a != "--jobs"
             and not a.isdigit()] or list(CASES)
    unknown = [n for n in names if n not in CASES]
    if unknown:
        print(f"unknown cases: {', '.join(unknown)}", file=sys.stderr)
        return 2
    jobs = _jobs()
    results = []
    if jobs == 1 or len(names) == 1:
        results = [_one(n) for n in names]
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            results = list(ex.map(_one, names))
    failed = 0
    for name, ok, tb in results:
        print(f"{'PASS' if ok else 'FAIL'} {name}")
        if not ok:
            failed += 1
            print(tb)
    print(f"{len(results) - failed}/{len(results)} cases passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
