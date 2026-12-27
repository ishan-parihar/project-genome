#!/usr/bin/env python3
"""WP-3 self-check: ADMITTED ledger + RECEIPTS ledger + derived trust tiers.

Run: python3 scripts/test_v2_admit_trust.py [case ...]   (stdlib only; every case
builds its own throwaway repo). Every selected case runs even when one fails.

Covered: hash-chain happy path + tamper (E331/E334), expired rows (E330),
append-only resolve, migrate-v1 over the four v1 escape hatches, the close
summary hook, receipts record/list/verify (no shell exec), and trust derivation
across software / lean / empirical / corpus — including the rules that matter:
commentary can never reach T0, a dirty lean tree caps at T2, and a missing or
drifted prereg caps empirical at T2.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

G = str(Path(os.environ.get("GENOME_UNDER_TEST") or Path(__file__).with_name("genome")))
ERR = 2
CASES: dict = {}


def case(fn):
    CASES[fn.__name__] = fn
    return fn


def run(cwd, *args, ok=True, env=None, genome=None, inp=None):
    r = subprocess.run([sys.executable, genome or G, *args], cwd=cwd,
                       capture_output=True, text=True, input=inp,
                       env={**os.environ, "GENOME_AGENT_ID": "tester", **(env or {})})
    if ok and r.returncode != 0:
        raise AssertionError(f"genome {' '.join(args)} -> {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


def git(cwd, *a):
    subprocess.run(["git", *a], cwd=cwd, capture_output=True, check=True)


def commit_all(root: Path, msg: str = "c") -> None:
    git(root, "add", "-A")
    git(root, "commit", "-qm", msg)


def new_repo(root: Path) -> None:
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@t")
    git(root, "config", "user.name", "t")


def write_toml(root: Path, extra: str = "") -> None:
    new_repo(root)
    run(root, "init")
    if extra:
        p = root / "genome.toml"
        p.write_text(p.read_text().rstrip("\n") + "\n\n" + extra)


def admit_repo(root: Path, extra: str = "") -> None:
    write_toml(root, "[admit]\n" + extra)


def toml_insert(root: Path, section: str, text: str) -> None:
    """Insert `text` right after `[section]` in genome.toml (or append the table)."""
    p = root / "genome.toml"
    s = p.read_text()
    if f"[{section}]" in s:
        s = s.replace(f"[{section}]", f"[{section}]\n{text}", 1)
    else:
        s = s.rstrip("\n") + f"\n\n[{section}]\n{text}"
    p.write_text(s)


def w(root: Path, rel: str, text: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


# ---------------------------------------------------------------- ledger primitives

def _canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def ledger_append(path: Path, fields: dict, id_prefix: str) -> dict:
    """Append a VALID hash-chained row (test-side twin of _adm_append/_rcp_append)
    so cases can seed expired/legacy rows the CLI refuses to mint."""
    rows = []
    if path.is_file():
        for line in path.read_text().splitlines():
            if line.strip():
                rows.append(line.strip())
    seq = 1
    prev = "0" * 64
    for raw in rows:
        try:
            o = json.loads(raw)
            if isinstance(o.get("seq"), int):
                seq = max(seq, o["seq"] + 1)
        except Exception:
            pass
        prev = _sha(raw)
    row = {"id" if id_prefix == "ADM" else "receipt_id":
           f"{id_prefix}-20260101-{seq:04d}", "seq": seq,
           "ts": "2026-01-01T00:00", **fields, "prev_hash": prev}
    row["hash"] = _sha(_canon(row))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(_canon(row) + "\n")
    return row


# ---------------------------------------------------------------- ADMITTED

@case
def admit_chain_happy(root: Path) -> None:
    """add → list → verify: rows are hash-chained, expiry derived from
    default_ttl_days, and `admit list --verify` reports a clean chain."""
    admit_repo(root)
    r = run(root, "admit", "add", "--kind", "exception", "--path-or-claim", "src/legacy.py",
            "--reason", "vendor shim", "--owner", "ishan", "--json")
    row = json.loads(r.stdout)["row"]
    assert row["kind"] == "exception" and row["status"] == "active"
    assert row["prev_hash"] == "0" * 64 and len(row["hash"]) == 64
    assert row["expires"] > row["created"]
    run(root, "admit", "add", "--kind", "bulk", "--path-or-claim", "docs/archive/**",
        "--reason", "bulk allow migration", "--owner", "ishan")
    rows = [json.loads(l) for l in (root / "docs/kb/ADMITTED.jsonl").read_text().splitlines()]
    assert len(rows) == 2 and rows[1]["prev_hash"] == _sha(_canon(rows[0]))
    out = run(root, "admit", "list", "--verify").stdout
    assert "chain: ok" in out and "src/legacy.py" in out, out
    assert run(root, "lint", "--only", "admit").returncode == 0


@case
def admit_tamper_e331(root: Path) -> None:
    """Editing any ledger line breaks the chain → E331 at lint, BROKEN at list --verify."""
    admit_repo(root)
    run(root, "admit", "add", "--kind", "exception", "--path-or-claim", "a.py",
        "--reason", "r", "--owner", "o")
    run(root, "admit", "add", "--kind", "debt", "--path-or-claim", "b.py",
        "--reason", "r", "--owner", "o")
    p = root / "docs/kb/ADMITTED.jsonl"
    lines = p.read_text().splitlines()
    lines[0] = lines[0].replace("a.py", "zzz.py")  # edit row 1's content, keep its hash
    p.write_text("\n".join(lines) + "\n")
    out = run(root, "admit", "list", "--status", "all", "--verify").stdout
    assert "BROKEN" in out, out
    lint = run(root, "lint", "--only", "admit", ok=False).stdout
    assert "E331" in lint, lint


@case
def admit_expired_e330(root: Path) -> None:
    """An expired active row is a hard E330 finding and lists under --status expired;
    resolving it clears the finding without rewriting history."""
    admit_repo(root)
    ledger_append(root / "docs/kb/ADMITTED.jsonl", {
        "kind": "exception", "path_or_claim": "old.py", "reason": "stale admit",
        "owner": "o", "created": "2020-01-01", "expires": "2020-02-01",
        "evidence_tier": "T2", "status": "active"}, "ADM")
    lint = run(root, "lint", "--only", "admit", ok=False).stdout
    assert "E330" in lint and "old.py" in lint, lint
    out = run(root, "admit", "list", "--status", "expired").stdout
    assert "old.py" in out and "expired" in out, out
    rid = json.loads((root / "docs/kb/ADMITTED.jsonl").read_text().splitlines()[0])["id"]
    run(root, "admit", "resolve", rid, "--reason", "no longer needed")
    # the original row is byte-identical; a resolution row was appended
    rows = (root / "docs/kb/ADMITTED.jsonl").read_text().splitlines()
    assert len(rows) == 2 and json.loads(rows[1])["resolves"] == rid
    assert "E330" not in run(root, "lint", "--only", "admit", ok=False).stdout
    assert "chain: ok" in run(root, "admit", "list", "--status", "all", "--verify").stdout


@case
def admit_audit_rows_never_expire(root: Path) -> None:
    """WP-2<->WP-3 seam: `contract-approval` rows are audit records (ten-year
    horizon) and `resolution` rows are closers — an expired-dated row of either
    kind must NOT raise E330/W331 (or count toward W330)."""
    admit_repo(root)
    ledger_append(root / "docs/kb/ADMITTED.jsonl", {
        "kind": "contract-approval", "path_or_claim": "contract:abc123",
        "reason": "amend approved", "owner": "reviewer",
        "created": "2020-01-01", "expires": "2020-02-01",
        "evidence_tier": "T1", "status": "active"}, "ADM")
    ledger_append(root / "docs/kb/ADMITTED.jsonl", {
        "kind": "resolution", "resolves": "ADM-20260101-0001",
        "path_or_claim": "contract:abc123", "reason": "closed",
        "owner": "reviewer", "created": "2020-01-02", "expires": "2020-02-02",
        "evidence_tier": "T1", "status": "active"}, "ADM")
    lint = run(root, "lint", "--only", "admit", ok=False).stdout
    assert "E330" not in lint and "W331" not in lint, lint
    assert "contract:abc123" not in lint, lint


@case
def admit_resolve_append_only(root: Path) -> None:
    """resolve appends a resolution row — the admission row is never rewritten —
    and a second resolve of the same id dies."""
    admit_repo(root)
    run(root, "admit", "add", "--kind", "trust", "--path-or-claim", "claim::X",
        "--reason", "r", "--owner", "o")
    rid = json.loads((root / "docs/kb/ADMITTED.jsonl").read_text().splitlines()[0])["id"]
    before = (root / "docs/kb/ADMITTED.jsonl").read_text()
    run(root, "admit", "resolve", rid, "--reason", "verified by audit")
    after = (root / "docs/kb/ADMITTED.jsonl").read_text()
    assert after.startswith(before) and len(after.splitlines()) == 2
    out = run(root, "admit", "list", "--status", "resolved").stdout
    assert rid in out or "claim::X" in out, out
    run(root, "admit", "resolve", rid, "--reason", "again", ok=False)


@case
def admit_migrate_v1(root: Path) -> None:
    """migrate-v1 drafts rows for all four v1 escape hatches, dry-run by default,
    --apply appends them, and genome.toml's v1 keys are NEVER touched."""
    admit_repo(root)
    toml_insert(root, "core", 'pointer_ignore = "scratch/ tmp/"\ntransients_mode = "archive"')
    toml_insert(root, "ops", 'bulk_allow = ["docs/archive/**"]\nagent_residue_exempt = [".cache/**"]')
    before = (root / "genome.toml").read_text()
    out = run(root, "admit", "migrate-v1").stdout
    for kind in ("bulk", "pointer", "residue", "transient"):
        assert kind in out, out
    assert not (root / "docs/kb/ADMITTED.jsonl").exists(), "dry run must not write"
    run(root, "admit", "migrate-v1", "--apply")
    rows = [json.loads(l) for l in (root / "docs/kb/ADMITTED.jsonl").read_text().splitlines()]
    kinds = {r["kind"] for r in rows}
    assert {"bulk", "pointer", "residue", "transient"} <= kinds, kinds
    assert all(r["owner"] == "v1-migrate" and r["status"] == "active" for r in rows)
    assert (root / "genome.toml").read_text() == before, "v1 keys must be untouched"
    # pointer_ignore's space-separated string became two pointer rows
    pocs = {r["path_or_claim"] for r in rows if r["kind"] == "pointer"}
    assert {"scratch/", "tmp/"} <= pocs, pocs


@case
def admit_close_summary(root: Path) -> None:
    """`genome close` prints the one-line ADMITTED summary when [admit] is on,
    and stays silent on a v1 repo (the hook returns None)."""
    admit_repo(root)
    run(root, "admit", "add", "--kind", "exception", "--path-or-claim", "x.py",
        "--reason", "r", "--owner", "o")
    out = run(root, "close", "--no-gate").stdout
    assert "ADMITTED:" in out and "1 open" in out, out
    bare = Path(tempfile.mkdtemp())
    try:
        write_toml(bare)
        out2 = run(bare, "close", "--no-gate").stdout
        assert "ADMITTED:" not in out2, out2
    finally:
        shutil.rmtree(bare, ignore_errors=True)


@case
def admit_v1_repo_silent(root: Path) -> None:
    """Zero noise on a v1 repo: no [admit] → the verbs die honestly and lint is clean."""
    write_toml(root)
    for v in (("admit", "list"), ("admit", "add", "--kind", "x"),
              ("trust", "all"), ("receipts", "list"), ("receipts", "verify")):
        r = run(root, *v, ok=False)
        assert "[admit]" in r.stdout + r.stderr or "admit" in r.stdout + r.stderr, (v, r.stdout, r.stderr)
        assert "Traceback" not in r.stderr, (v, r.stderr)
    assert "lint: clean" in run(root, "lint").stdout


# ---------------------------------------------------------------- RECEIPTS

@case
def receipts_record_list_verify(root: Path) -> None:
    """record hashes --stdout-file and the tree fingerprint, derives T0 for a
    clean exit-0 software run, and verify passes. The cmd is NEVER executed —
    shell metacharacters stay literal."""
    admit_repo(root)
    w(root, "src/app.py", "print('hi')\n")
    commit_all(root)
    marker = Path(tempfile.mkdtemp()) / "pwned.txt"
    w(root, "out.txt", "all good\n")
    r = run(root, "receipts", "record", "--contract-id", "src/app.py",
            "--cmd", f"pytest -q && touch {marker}", "--stdout-file", "out.txt", "--json")
    rec = json.loads(r.stdout)["receipt"]
    assert rec["receipt_id"].startswith("RCP-") and rec["seq"] == 1
    assert rec["exit_code"] == 0 and rec["stdout_sha256"] == _sha("all good\n")
    assert rec["input_sha256"] and len(rec["input_sha256"]) == 64
    assert rec["derived_tier"] == "T0", rec
    assert not marker.exists(), "receipts record must never execute --cmd"
    assert "chain: ok" in run(root, "receipts", "verify").stdout
    assert "src/app.py" in run(root, "receipts", "list").stdout or "pytest" in run(root, "receipts", "list").stdout


@case
def receipts_tamper_e334(root: Path) -> None:
    """Editing a receipt row breaks the chain → verify exits 1 and lint emits E334."""
    admit_repo(root)
    commit_all(root)
    w(root, "o.txt", "x\n")
    run(root, "receipts", "record", "--cmd", "true", "--stdout-file", "o.txt")
    run(root, "receipts", "record", "--cmd", "false", "--exit-code", "1")
    p = root / "docs/kb/RECEIPTS.jsonl"
    lines = p.read_text().splitlines()
    lines[0] = lines[0].replace('"true"', '"tampered"')
    p.write_text("\n".join(lines) + "\n")
    r = run(root, "receipts", "verify", ok=False)
    assert r.returncode != 0 and "BROKEN" in r.stdout, (r.returncode, r.stdout)
    lint = run(root, "lint", "--only", "admit", ok=False).stdout
    assert "E334" in lint, lint


@case
def receipts_non_git_caps_t1(root: Path) -> None:
    """Outside git there is no input fingerprint → input_sha256 null and the
    derived tier can never exceed T1."""
    admit_repo(root)
    shutil.rmtree(root / ".git")
    w(root, "o.txt", "x\n")
    r = run(root, "receipts", "record", "--cmd", "make", "--stdout-file", "o.txt", "--json")
    rec = json.loads(r.stdout)["receipt"]
    assert rec["input_sha256"] is None and rec["derived_tier"] in ("T1", "T2"), rec


# ---------------------------------------------------------------- trust

@case
def trust_software(root: Path) -> None:
    """Software: no receipts → T2; a fresh exit-0 receipt with matching input
    fingerprint covering the target → T0; an ADMITTED row annotates, never raises."""
    admit_repo(root)
    w(root, "src/app.py", "print(1)\n")
    commit_all(root)
    assert "tier=T2" in run(root, "trust", "src/app.py").stdout
    w(root, "o.txt", "ok\n")
    run(root, "receipts", "record", "--contract-id", "src/app.py",
        "--cmd", "pytest src/app.py", "--stdout-file", "o.txt")
    out = run(root, "trust", "src/app.py").stdout
    assert "tier=T0" in out, out
    # a target the receipt does not cover stays at the honest default
    assert "tier=T2" in run(root, "trust", "src/other.py").stdout
    # ADMITTED overlay annotates without raising the tier
    run(root, "admit", "add", "--kind", "exception", "--path-or-claim", "src/app.py",
        "--reason", "r", "--owner", "o", "--evidence-tier", "T2")
    out = run(root, "trust", "src/app.py").stdout
    assert "tier=T0" in out and "admitted=" in out, out


@case
def trust_lean(root: Path) -> None:
    """Lean 4: clean tree + fresh `lake build` receipt → T0; a `sorry` token
    caps at T2 and is reported, never silently trusted."""
    admit_repo(root)
    w(root, "Proofs.lean", "theorem t : 1 + 1 = 2 := by decide\n")
    w(root, "lakefile.lean", "lean_lib «x» where\n")
    commit_all(root)
    w(root, "o.txt", "built\n")
    run(root, "receipts", "record", "--contract-id", "Proofs.lean",
        "--cmd", "lake build", "--stdout-file", "o.txt")
    out = run(root, "trust", "Proofs.lean").stdout
    assert "tier=T0" in out, out
    # introduce sorry → the scan caps at T2
    w(root, "Proofs.lean", "theorem t : 1 + 1 = 2 := by sorry\n")
    out = run(root, "trust", "all").stdout
    assert "tier=T2" in out and "sorry" in out, out


@case
def trust_empirical(root: Path) -> None:
    """Empirical: prereg sha256 locked in the experiment manifest + a fresh
    replication receipt → T0; missing/drifted prereg → T2."""
    admit_repo(root)
    w(root, "docs/PREREG.md", "# prereg\nhypothesis: x helps\n")
    pre_sha = hashlib.sha256((root / "docs/PREREG.md").read_bytes()).hexdigest()
    w(root, "experiments/study/experiment.toml",
      f'prereg = "docs/PREREG.md"\nprereg_sha256 = "{pre_sha}"\n')
    commit_all(root)
    w(root, "o.txt", "replicated\n")
    run(root, "receipts", "record", "--contract-id", "experiments/study",
        "--cmd", "python run_replication.py", "--stdout-file", "o.txt")
    out = run(root, "trust", "experiments/study").stdout
    assert "tier=T0" in out, out
    # drift the prereg → the lock breaks → T2 (missing control)
    w(root, "docs/PREREG.md", "# prereg\nhypothesis: y helps\n")
    out = run(root, "trust", "experiments/study").stdout
    assert "tier=T2" in out and "mismatch" in out, out


@case
def trust_corpus(root: Path) -> None:
    """Corpus: a canonical text verified against its declared edition hash +
    receipt → T0; commentary is barred from T0 at both record and trust time."""
    admit_repo(root)
    canon = "corpus/sutta-1.md"
    w(root, canon, "Thus have I heard.\n")
    sha = hashlib.sha256((root / canon).read_bytes()).hexdigest()
    w(root, "corpus/manifest.toml",
      '[[texts]]\npath = "corpus/sutta-1.md"\nsha256 = "' + sha + '"\n')
    w(root, "corpus/commentary/notes.md", "A later gloss.\n")
    commit_all(root)
    w(root, "o.txt", "verified\n")
    run(root, "receipts", "record", "--contract-id", canon,
        "--cmd", "verify-edition", "--stdout-file", "o.txt")
    out = run(root, "trust", canon).stdout
    assert "tier=T0" in out, out
    # commentary: record derives ≤T2 and trust can never report T0
    r = run(root, "receipts", "record", "--contract-id", "corpus/commentary/notes.md",
            "--cmd", "verify-edition", "--stdout-file", "o.txt", "--json")
    assert json.loads(r.stdout)["receipt"]["derived_tier"] != "T0"
    out = run(root, "trust", "corpus/commentary/notes.md").stdout
    assert "tier=T2" in out, out


@case
def trust_domain_pack_overrides(root: Path) -> None:
    """F4 (audit F-07): an active pack's [trust]/[receipts] suggestions are
    live config — `zero_sorry = false` un-caps a sorry'd lean tree and a
    pack-declared `gate_cmd` makes a non-lake cmd count as the build
    receipt. Without the pack both defaults would hold the tier at T2."""
    admit_repo(root)
    w(root, "domains/leanx.toml",
      'schema = 1\nname = "leanx"\nversion = 1\n'
      'description = "test pack"\ndetect = ["lakefile.toml"]\n\n'
      '[trust]\nzero_sorry = false\n\n'
      '[receipts]\ngate_cmd = "verify-tree"\n')
    toml_insert(root, "domains", 'packs = ["leanx"]')
    w(root, "Proofs.lean", "theorem t : 1 + 1 = 2 := by sorry\n")
    w(root, "lakefile.lean", "lean_lib «x» where\n")
    commit_all(root)
    w(root, "o.txt", "built\n")
    run(root, "receipts", "record", "--contract-id", "Proofs.lean",
        "--cmd", "verify-tree --all", "--stdout-file", "o.txt")
    out = run(root, "trust", "Proofs.lean").stdout
    # sorry present + non-lake cmd: only the pack's flags make this T0
    assert "tier=T0" in out, out
    assert "sorry" not in out, out


@case
def trust_commentary_dir_target(root: Path) -> None:
    """F7: a dir-level target (`trust corpus/commentary`) matches the
    commentary globs through the sentinel-child rule — same T2 cap and the
    same 'can never reach T0' note a file under it gets."""
    admit_repo(root)
    w(root, "corpus/sutta-1.md", "Thus have I heard.\n")
    w(root, "corpus/commentary/notes.md", "A later gloss.\n")
    commit_all(root)
    out = run(root, "trust", "corpus/commentary").stdout
    assert "tier=T2" in out, out
    assert "commentary can never reach T0" in out, out


@case
def trust_pack_edition_hash_override(root: Path) -> None:
    """F4: an active repo-local domain pack's [trust] suggestions reach the
    derivation — `edition_hash_required = false` lets a covered corpus file
    reach T0 on receipt evidence alone, where the default would cap it."""
    admit_repo(root)
    p = root / "genome.toml"
    p.write_text(p.read_text().rstrip("\n") + '\n\n[domains]\npacks = ["test"]\n')
    w(root, "domains/test.toml",
      'schema = 1\nname = "test"\nversion = 1\n'
      'description = "trust override pack"\ndetect = ["marker.txt"]\n\n'
      '[trust]\nedition_hash_required = false\n')
    w(root, "corpora/text.md", "# canonical text\n")
    w(root, "o.txt", "ok\n")
    commit_all(root)
    run(root, "receipts", "record", "--contract-id", "corpora/text.md",
        "--cmd", "verify-edition", "--stdout-file", "o.txt")

    out = run(root, "trust", "corpora/text.md").stdout
    assert "tier=T0" in out, out


@case
def admit_enabled_false_silent(root: Path) -> None:
    """[admit] enabled=false declares the module but keeps every surface silent:
    lint clean, verbs die honestly."""
    admit_repo(root, "enabled = false\n")
    assert "lint: clean" in run(root, "lint").stdout
    r = run(root, "admit", "list", ok=False)
    assert r.returncode != 0 and "Traceback" not in r.stderr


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
        print(f"test_v2_admit_trust: {len(names) - len(failed)}/{len(names)} cases ok "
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
    print(f"test_v2_admit_trust: {len(names) - len(failed)}/{len(names)} cases ok"
          + (f"; FAILED: {', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
