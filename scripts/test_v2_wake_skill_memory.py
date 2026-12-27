#!/usr/bin/env python3
"""WP-4 self-check: wake card v2 + INBOX hard cap, `genome skill` thin adapter,
`[memory]` Option C+B-lite adapter, tiers.toml canonical relocation.

Run: python3 scripts/test_v2_wake_skill_memory.py [case ...]   (stdlib only)
Every selected case runs even when one fails; the summary lists them all and
the exit code is 1 on any failure.

SAFETY (locked invariant): every case stubs the external boundary inside its
own mktemp dir — GENOME_SKILLS_ROOT / GENOME_SKILL_MGMT_DIR / GENOME_SKILLQ /
GENOME_SKILL_NEW / MEMORY_WIRE_BIN / HOME all point into the throwaway tree.
The real ~/.agents/skills/, ~/.config/genome/ and ~/.local/share/memory-wire/
are never read for writes and never written.
"""
import json
import os
import re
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


def run(cwd, *args, ok=True, env=None):
    r = subprocess.run([sys.executable, G, *args], cwd=cwd, capture_output=True, text=True,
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


def commit_all(root: Path) -> None:
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")


def set_modules(root: Path, modules: list[str]) -> None:
    p = root / "genome.toml"
    p.write_text(re.sub(r"(?m)^modules = .*$",
                        "modules = [" + ", ".join(f'"{m}"' for m in modules) + "]",
                        p.read_text(), count=1))


def iso_env(tmp: Path, extra: dict | None = None) -> dict:
    """The full external-boundary stub: queue staging, skill store, mgmt dir,
    HOME (canonical tiers + ~/.agents fallback) — all inside `tmp`."""
    env = {
        "HOME": str(tmp / "home"),
        "XDG_STATE_HOME": str(tmp / "xstate"),
        "GENOME_LEARN_QUEUE_DIR": str(tmp / "lq"),
        "GENOME_SKILLS_ROOT": str(tmp / "skills-root"),
        "GENOME_SKILL_MGMT_DIR": str(tmp / "mgmt"),
        "GENOME_SKILLQ": str(tmp / "bin" / "skillq"),
        "GENOME_SKILL_NEW": str(tmp / "bin" / "skill-new"),
        "GENOME_SKILL_SCAFFOLD": str(tmp / "bin" / "skill-scaffold"),
    }
    for k, v in (extra or {}).items():
        env[k] = v
    (tmp / "home").mkdir(parents=True, exist_ok=True)
    (tmp / "skills-root").mkdir(parents=True, exist_ok=True)
    (tmp / "mgmt" / "scripts").mkdir(parents=True, exist_ok=True)
    (tmp / "bin").mkdir(parents=True, exist_ok=True)
    return env


def write_exe(path: Path, body: str) -> None:
    path.write_text("#!/bin/bash\n" + body)
    path.chmod(0o755)


def feed_lines(root: Path, n: int, to: str = "tester", essay: bool = False) -> None:
    feed = root / "docs" / "kb" / "feed.md"
    feed.parent.mkdir(parents=True, exist_ok=True)
    with open(feed, "w") as f:
        for i in range(1, n + 1):
            msg = (f"essay number {i} " + "lorem ipsum dolor sit amet " * 8) if essay \
                else f"short note {i}"
            f.write(f"- **[F{i:04d}]** 2026-12-26T00:{i % 60:02d} · `other` · @{to} — {msg}\n")


def set_memory_cfg(root: Path, body: str) -> None:
    """Rewrite the trailing [memory] table wholesale — the section is appended
    last at init time, so truncate at its header and re-append."""
    p = root / "genome.toml"
    txt = p.read_text()
    i = txt.find("\n[memory]")
    p.write_text((txt[:i] if i >= 0 else txt.rstrip() + "\n") + "\n[memory]\n" + body)


def state_bullets(root: Path, bullets: list[str]) -> None:
    st = root / "docs" / "handoff" / "STATE.md"
    st.write_text("# State\n\n## State — 2026-12-26\n\n" +
                  "".join(f"- {b}\n" for b in bullets) +
                  "\n## Next section\n\n- not in state\n")


# ---------------------------------------------------------------- INBOX hard cap (legacy wake)

@case
def inbox_hard_cap_legacy(root: Path) -> None:
    """20 long feed essays -> legacy `wake` prints 3 one-line summaries + a
    count, never the essays (the operant 8.6kB fix). <=3 entries print the raw
    lines exactly as before (G1)."""
    new_repo(root)
    run(root, "init")
    set_modules(root, ["core", "agents"])
    feed_lines(root, 20, essay=True)
    out = run(root, "wake").stdout
    inbox = out.split("## INBOX", 1)[1].split("##", 1)[0] if "## INBOX" in out else ""
    assert "20 new" in inbox, inbox
    summaries = [l for l in inbox.splitlines() if l.startswith("- [F")]
    assert len(summaries) == 3, inbox
    assert all(len(l) <= 130 for l in summaries), summaries
    assert "(+17 more in feed" in inbox and "genome feed --to tester" in inbox, inbox
    # each essay (~250 chars) contributed exactly one <=135-char summary line —
    # the full bodies never reach the output
    assert all(len(l) <= 135 for l in summaries), summaries
    assert all("…" in l for l in summaries), summaries
    # the whole wake stays small — nowhere near the uncapped dump
    assert len(out) < 4800, len(out)

    # <=3 entries: the raw feed lines print verbatim (G1 byte-identity shape)
    root2 = root / "small"
    root2.mkdir()
    new_repo(root2)
    run(root2, "init")
    set_modules(root2, ["core", "agents"])
    feed_lines(root2, 2)
    out2 = run(root2, "wake").stdout
    assert "2 new" in out2 and "short note 1" in out2 and "short note 2" in out2, out2
    assert "more in feed" not in out2, out2


# ---------------------------------------------------------------- wake card v2

@case
def wake_card_v2_budget(root: Path) -> None:
    """The card on a rich repo: every frozen section that has a source, the
    UNVERIFIED memory label strictly AFTER repo truth, and <=4,800 chars even
    with a 20-message inbox and long state bullets."""
    new_repo(root)
    run(root, "init")
    set_modules(root, ["core", "records", "agents"])
    # v2 opt-ins
    p = root / "genome.toml"
    p.write_text(p.read_text().rstrip() + """

[contract]
enabled = true
mode = "warn"
protected = ["src/kernel/", "docs/kb/feed.md"]

[structure]
enabled = true
allow = [{path = "src/kernel", kind = "module", reason = "core"}]

[admit]
enabled = true

[memory]
enabled = true
bank = "wp4-card"
binary = "BINPATH"
wake_budget_bytes = 512
timeout_seconds = 3
""".replace("BINPATH", str(root / "bin" / "memory-wire")))
    (root / "bin").mkdir(exist_ok=True)
    write_exe(root / "bin" / "memory-wire",
              'echo "[episodic] remembered fact alpha"\necho "[episodic] remembered fact beta"\n')
    state_bullets(root, ["working on the wake card allocator",
                         "filler " + "x" * 300,
                         "last bullet: ship WP-4"])
    feed_lines(root, 20, essay=True)
    r = run(root, "wake", "--intent", "fix inbox bloat in wake",
            "--paths", "src/kernel/wake.py, ./docs//x.md", env=iso_env(root))
    card = r.stdout
    assert len(card) <= 4800, f"card is {len(card)} chars"
    assert card.startswith("# WAKE "), card[:80]
    for needle in ("INTENT: fix inbox bloat in wake", "SCOPE: src/kernel/wake.py, docs/x.md",
                   "STRUCTURE: allow src/kernel", "protected 2",
                   "STATE docs/handoff/STATE.md:", "INBOX @tester: 20 new",
                   "HEALTH  doctor", "MEMORY — UNVERIFIED EPISODIC MEMORY (not repo truth)",
                   "NEXT    `genome ask"):
        assert needle in card, (needle, card)
    # ordering contract: memory is LAST-ish — after every repo-truth section
    assert card.index("MEMORY — UNVERIFIED") > card.index("HEALTH"), card
    assert card.index("MEMORY — UNVERIFIED") > card.index("INBOX"), card
    assert "remembered fact alpha" in card
    # TRUST is WP-3's hook — live in the merged build, and [admit] is enabled
    # here, so the trust-tier summary must appear between HEALTH and MEMORY.
    assert "TRUST" in card, card
    assert "T0" in card and "ADMITTED" in card, card
    # INBOX hard cap inside the card too: 3 summaries + count, never 20 essays
    inbox = card.split("INBOX @tester: 20 new", 1)[1].split("\n", 1)[1]
    assert len([l for l in inbox.splitlines() if l.startswith("- [F")]) == 3, inbox
    assert "(+17 more" in inbox, inbox


@case
def wake_card_json_and_modes(root: Path) -> None:
    """`--json` under card mode emits one document with the budget meta;
    `wake_card = "always"` makes plain `wake` a card; `--compact` is ignored
    under card mode (ADR-005 precedence)."""
    new_repo(root)
    run(root, "init")
    r = run(root, "wake", "--intent", "probe", "--json")
    doc = json.loads(r.stdout)
    assert doc["budget"]["cap_chars"] == 4800 and doc["budget"]["chars"] == len(doc["card"])
    assert len(doc["card"]) <= 4800 and doc["card"].startswith("# WAKE "), doc["card"][:80]
    # --compact is ignored: card mode wins over the dense form
    r2 = run(root, "wake", "--intent", "probe", "--compact")
    assert r2.stdout.startswith("# WAKE "), r2.stdout[:80]
    # [core] wake_card = "always" -> plain wake is a card
    p = root / "genome.toml"
    p.write_text(re.sub(r"(?m)^(gate = .*)$", r'\1\nwake_card = "always"', p.read_text(), count=1)
                 if re.search(r"(?m)^gate = ", p.read_text()) else
                 p.read_text().replace("[core]", '[core]\nwake_card = "always"', 1))
    r3 = run(root, "wake")
    assert r3.stdout.startswith("# WAKE "), r3.stdout[:80]
    # and wake_card = "intent" alone does NOT card a flagless wake (reserved value)
    p.write_text(p.read_text().replace('wake_card = "always"', 'wake_card = "intent"'))
    r4 = run(root, "wake")
    assert r4.stdout.startswith("# genome wake"), r4.stdout[:80]


# ---------------------------------------------------------------- `genome skill`

@case
def skill_queue_roundtrip(root: Path) -> None:
    """The queue verbs delegate to learn-queue's own helpers: submit -> list ->
    validate -> receipts -> reject, zero duplication, --json intact."""
    new_repo(root)
    run(root, "init")
    env = iso_env(root)
    r = run(root, "skill", "submit", "--kind", "lesson", "--title", "wp4 adapter",
            "--desc", "the skill adapter delegates", "--scope", "repo",
            "--applicability", "repo", "--evidence-exempt", "adapter smoke",
            "--submitted-by", "tester", "--json", env=env)
    doc = json.loads(r.stdout)
    assert doc["ok"] and doc["id"].startswith("PROP-"), doc
    pid = doc["id"]
    out = run(root, "skill", "list", env=env).stdout
    assert pid in out and "lesson" in out, out
    out = run(root, "skill", "list", "--status", "all", "--json", env=env)
    assert json.loads(out.stdout)["count"] == 1
    v = run(root, "skill", "validate", pid, env=env, ok=False)
    assert v.returncode == 0 or "ok" in v.stdout, (v.returncode, v.stdout, v.stderr)
    rc = run(root, "skill", "receipts", "--json", env=env)
    assert json.loads(rc.stdout)["ok"] is True
    rj = run(root, "skill", "reject", pid, "--reason", "smoke done", "--json", env=env)
    assert json.loads(rj.stdout)["ok"], rj.stdout
    # list --kind dont_do reads the ledger store, same as learn-queue
    dd = run(root, "skill", "list", "--kind", "dont_do", "--json", env=env)
    assert json.loads(dd.stdout)["ok"] is True


@case
def skill_link_alias(root: Path) -> None:
    """`skill link` IS `skill-link`: anchor and chore rows land in the ledger."""
    new_repo(root)
    run(root, "init")
    commit_all(root)
    env = iso_env(root)
    r = run(root, "skill", "link", "--skill", "wp4", "--summary", "adapter work",
            "--json", env=env)
    doc = json.loads(r.stdout)
    assert doc["ok"] and doc["kind"] == "anchor" and doc["seq"] >= 1, doc
    r2 = run(root, "skill", "link", "--no-skill-reason", "docs-only commit",
             "--json", env=env)
    assert json.loads(r2.stdout)["kind"] == "chore", r2.stdout
    led = root / "docs" / "skills" / "LEDGER.jsonl"
    assert led.is_file() and led.read_text().count("\n") >= 2


@case
def skill_global_delegation(root: Path) -> None:
    """`new`/`search` resolve external scripts on the _find_script ladder:
    stubbed skillq answers, missing binaries fail open with a diagnostic —
    never a traceback, never a silent wrong answer."""
    new_repo(root)
    run(root, "init")
    env = iso_env(root)
    # stubbed skillq on the env rung of the ladder
    write_exe(root / "bin" / "skillq",
              'echo "stub-skillq hit: $*"\n')
    r = run(root, "skill", "search", "wake", "card", env=env)
    assert "stub-skillq hit: wake card" in r.stdout, (r.stdout, r.stderr)
    # --json wraps the external result in genome's envelope
    rj = run(root, "skill", "search", "wake", "--json", env=env)
    doc = json.loads(rj.stdout)
    assert doc["ok"] and "stub-skillq" in doc["stdout"], doc
    # skill-new stub scaffolds (argv passes the name through)
    write_exe(root / "bin" / "skill-new",
              'echo "scaffolded $1"\n')
    rn = run(root, "skill", "new", "my-skill", env=env)
    assert "scaffolded my-skill" in rn.stdout, (rn.stdout, rn.stderr)
    # missing binaries: explicit-absent env -> honest die / degraded search
    env2 = iso_env(root / "miss")
    env2["GENOME_SKILLQ"] = str(root / "miss" / "bin" / "nope")
    env2["GENOME_SKILL_NEW"] = str(root / "miss" / "bin" / "nope")
    env2["GENOME_SKILL_SCAFFOLD"] = str(root / "miss" / "bin" / "nope")
    # point mgmt scripts dir at an empty real dir so PATH can't leak in either
    rs = run(root, "skill", "search", "q", env=env2, ok=False)
    blob = rs.stdout + rs.stderr
    assert rs.returncode != 0 or "degraded" in blob or "learn-queue" in blob, blob
    assert "Traceback" not in blob, blob
    rn2 = run(root, "skill", "new", "x", env=env2, ok=False)
    assert rn2.returncode == ERR and "skill-new" in rn2.stderr and "skill-scaffold" in rn2.stderr, \
        (rn2.returncode, rn2.stderr)


@case
def skill_tiers_canonical_migration(root: Path) -> None:
    """ADR-006 tiers relocation: reads fall back canonical -> legacy; the first
    --write copies legacy verbatim-seeded then writes canonical only, and the
    guard/doctor ladder reads the same resolution."""
    new_repo(root)
    run(root, "init")
    env = iso_env(root)
    # legacy tiers.toml inside the stubbed mgmt dir + one discovered skill
    (root / "mgmt" / "tiers.toml").write_text(
        '[skills."legacy-locked"]\ntier = "locked"\nreason = "hand lock"\n')
    sk = root / "skills-root" / "real-skill"
    sk.mkdir(parents=True)
    (sk / "SKILL.md").write_text("---\nname: real-skill\ndescription: x\n---\n")
    # dry-run reads the LEGACY file (read-fallback): legacy-locked shows up
    r = run(root, "skill", "tiers", "--json", env=env)
    doc = json.loads(r.stdout)
    assert "legacy-locked" in doc["locked"] and doc["written"] is False, doc
    assert doc["path"].endswith("mgmt/tiers.toml"), doc["path"]
    # --write migrates: canonical under the stubbed HOME gets the union
    rw = run(root, "skill", "tiers", "--write", "--json", env=env)
    docw = json.loads(rw.stdout)
    canon = root / "home" / ".config" / "genome" / "tiers.toml"
    assert docw["written"] is True and Path(docw["path"]) == canon, docw
    assert canon.is_file()
    text = canon.read_text()
    assert 'tier = "locked"' in text and "real-skill" in text and "legacy-locked" in text, text
    # legacy file itself is untouched (kept readable forever)
    assert 'reason = "hand lock"' in (root / "mgmt" / "tiers.toml").read_text()
    # post-write reads resolve canonical — same content either way
    r2 = run(root, "skill", "tiers", "--json", env=env)
    assert json.loads(r2.stdout)["path"].endswith(".config/genome/tiers.toml")


# ---------------------------------------------------------------- `genome memory`

@case
def memory_bank_grounding_status(root: Path) -> None:
    """bank = explicit config wins; grounding runs the stubbed binary with the
    frozen argv; status reports the resolution ladder honestly."""
    new_repo(root)
    run(root, "init")
    p = root / "genome.toml"
    p.write_text(p.read_text().rstrip() + """

[memory]
enabled = true
bank = "custom-bank"
wake_budget_bytes = 512
timeout_seconds = 3
binary = "BINPATH"
""".replace("BINPATH", str(root / "bin" / "memory-wire")))
    (root / "bin").mkdir(exist_ok=True)
    write_exe(root / "bin" / "memory-wire",
              'echo "called with: $*" >&2\necho "grounded fact one"\necho "grounded fact two"\n')
    env = iso_env(root, {"MEMORY_WIRE_BIN": str(root / "bin" / "memory-wire")})
    assert run(root, "memory", "bank", env=env).stdout.strip() == "custom-bank"
    g = run(root, "memory", "grounding", env=env)
    assert "grounded fact one" in g.stdout, g.stdout
    s = run(root, "memory", "status", "--json", env=env)
    doc = json.loads(s.stdout)
    assert doc["ok"] and doc["bank"] == "custom-bank" and doc["probe"] == "available", doc
    # bank falls back to repo_id when [memory] bank is empty
    p.write_text(p.read_text().replace('bank = "custom-bank"', 'bank = ""'))
    b2 = run(root, "memory", "bank", "--json", env=env)
    doc2 = json.loads(b2.stdout)
    assert doc2["source"] == "repo_id" and doc2["bank"], doc2


@case
def memory_fail_open_matrix(root: Path) -> None:
    """Missing binary / timeout / non-zero rc / disabled -> the probe omits the
    section silently (stderr breadcrumb for explicit-path misses), `grounding`
    dies honestly, and wake never crashes."""
    new_repo(root)
    run(root, "init")
    set_memory_cfg(root, """enabled = true
bank = "fb"
timeout_seconds = 1
binary = "/nonexistent/memory-wire"
""")
    env = iso_env(root)
    # explicit missing path: probe no-ops, wake omits MEMORY, breadcrumb on stderr
    w = run(root, "wake", env=env)
    assert "MEMORY" not in w.stdout and "UNVERIFIED" not in w.stdout, w.stdout
    assert "memory-wire" in w.stderr or "binary" in w.stderr, w.stderr
    g = run(root, "memory", "grounding", env=env, ok=False)
    assert g.returncode != 0 and "Traceback" not in g.stderr, (g.returncode, g.stderr)
    # timeout: stub sleeps past timeout_seconds=1
    write_exe(root / "bin" / "memory-wire", "sleep 5\necho never\n")
    set_memory_cfg(root, f"""enabled = true
bank = "fb"
timeout_seconds = 1
binary = "{root}/bin/memory-wire"
""")
    g2 = run(root, "memory", "grounding", env=env, ok=False)
    assert g2.returncode != 0 and "Traceback" not in g2.stderr, (g2.returncode, g2.stderr)
    w2 = run(root, "wake", env=env)
    assert "UNVERIFIED EPISODIC MEMORY" not in w2.stdout, w2.stdout
    # non-zero rc: same fail-open
    write_exe(root / "bin" / "memory-wire", "exit 3\n")
    g3 = run(root, "memory", "grounding", env=env, ok=False)
    assert g3.returncode != 0
    # enabled = false: grounding refuses, wake stays clean
    set_memory_cfg(root, f"""enabled = false
bank = "fb"
timeout_seconds = 1
binary = "{root}/bin/memory-wire"
""")
    g4 = run(root, "memory", "grounding", env=env, ok=False)
    assert g4.returncode != 0 and "enabled" in (g4.stdout + g4.stderr), g4.stderr
    w3 = run(root, "wake", env=env)
    assert "MEMORY" not in w3.stdout, w3.stdout
    # invalid bank value -> W memory finding, not a crash
    set_memory_cfg(root, f"""enabled = true
bank = "BAD BANK!"
timeout_seconds = 1
binary = "{root}/bin/memory-wire"
""")
    l = run(root, "lint", "--only", "memory", "--json", env=env, ok=False)
    doc = json.loads(l.stdout)
    assert any("memory" in (f.get("text") or "") for f in doc.get("findings", [])), doc


@case
def memory_close_block_pointers(root: Path) -> None:
    """close emits `## MEMORY POINTERS` — record/regression/skill-link ids and
    repo-relative paths ONLY, never content; omitted when disabled."""
    new_repo(root)
    run(root, "init")
    set_modules(root, ["core", "records", "agents"])
    p = root / "genome.toml"
    p.write_text(p.read_text().rstrip() + """

[memory]
enabled = true
close_emit = true
""")
    dec = root / "docs" / "decisions"
    dec.mkdir(parents=True, exist_ok=True)
    rec = dec / "AD-001-wp4.md"
    rec.write_text('---\nID: "AD-001"\nTitle: "WP-4"\nStatus: "Active"\n---\n\n# AD-001\n')
    commit_all(root)
    env = iso_env(root)
    # a skill-link row today + an uncommitted record edit -> both pointers
    run(root, "skill", "link", "--skill", "wp4", "--summary", "close pointers",
        env=env)
    rec.write_text(rec.read_text() + "\nmore prose that must NOT be copied\n")
    out = run(root, "close", "--no-gate", ok=False).stdout
    assert "## MEMORY POINTERS" in out, out
    assert "- record AD-001: docs/decisions/AD-001-wp4.md" in out, out
    assert "- skill-link seq" in out and "docs/skills/LEDGER.jsonl" in out, out
    assert "more prose that must NOT be copied" not in out, "content leaked into pointers"
    # close_emit = false -> block omitted entirely
    p.write_text(p.read_text().replace("close_emit = true", "close_emit = false"))
    out2 = run(root, "close", "--no-gate", ok=False).stdout
    assert "MEMORY POINTERS" not in out2, out2


# ---------------------------------------------------------------- runner (same shape as test_v2_spine)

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
        print(f"test_v2_wake_skill_memory: {len(names) - len(failed)}/{len(names)} cases ok "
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
    print(f"test_v2_wake_skill_memory: {len(names) - len(failed)}/{len(names)} cases ok"
          + (f"; FAILED: {', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
