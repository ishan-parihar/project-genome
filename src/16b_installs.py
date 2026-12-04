# ---------------------------------------------------------------- installation registry

# The five kinds a registered install can be, and what each one MEANS for who owns
# its bytes. The distinction is load-bearing: `installs verify` decides what it may
# conclude from a row by its kind, so a kind that describes the wrong relationship
# silently removes a row from a check.
#
#   skill     a checkout of the publisher (install.sh clones and refreshes it).
#   bin       a single executable on PATH, usually a symlink to a skill root.
#   vendored  a copy of scripts/genome committed INSIDE another repository.
#   kb        a knowledge base: the genome's data, with no CLI of its own.
#   dev       the repository this machine DEVELOPS genome in. Not a copy of a
#             release — the thing releases are made FROM.
#
# `dev` exists because the publisher's own tree was wearing `skill`, and `skill` is
# exempt from the uncommitted check on the sound argument that a checkout of the
# publisher is not a vendored copy. That argument is correct and it is also why the
# kernel could not see itself: measured 2026-11-21, the dev tree held 12 modified
# files, 1,376 uncommitted insertions and 3 commits the remote did not have, and
# `installs verify --against-shipped` named three published copies as BEHIND while
# the tree they are published FROM was absent from every verdict. The check added on
# 2026-11-02 after UNCOMMITTED-COPY-AUDIT.md — "a guard that checks a write landed,
# and nothing that checks it stayed landed, is a guard that certifies a
# regression-in-waiting as healthy" — was written in that repo and could not run on it.
KINDS = ("skill", "bin", "vendored", "kb", "dev")

# EVERY row with a clone and a CLI is watched, so this is KINDS rather than a list of
# its own. It used to be a four-kind list with `kb` left out, on the assumption that a
# knowledge base holds DATA and no CLI. Measured 2026-11-21: `pioneer-qf` is a registered
# `kb` row and it has BOTH `scripts/genome` and a `.git`. A `/tmp/kbtest` fixture
# confirmed the consequence — a `kb` row with a vendored CLI and uncommitted work was
# registered and `installs verify --against-shipped` said nothing at all.
#
# The kind was the wrong axis. What makes a row watchable is a CLONE at a path with a
# CLI, and `_uncommitted_cli` already checks for exactly that, returning None otherwise.
# Gating on the label added a second way to skip the check and then became the only way —
# which is how `skill` stayed exempt after the invariant that justified it was falsified,
# and how `kb` stayed exempt while holding a CLI the whole time.
#
WATCHED_KINDS = KINDS

# Kinds whose CLI lives INSIDE a repository, so an upgrade can be applied in place by
# dispatching to each row. `bin` moves by reinstall (`genome upgrade` names the command)
# and `skill` by install.sh at publish, so neither is a dispatch target; `dev` is the
# repository the others are published FROM and is never a target either.
#
# Named because this is the third place a kind list appeared, and the first two are
# what let `skill` stay exempt after the invariant that justified it had been falsified.
# A list written out inline is a list nobody greps for.
DISPATCHED_KINDS = ("vendored", "kb")

# The fleet problem this module solves: `genome` is installed in several places
# per machine (skills roots, ~/.local/bin, sometimes /usr/local/bin, plus every
# repo that vendors scripts/genome), and an upgrade that touches only the
# known paths leaves the others silently stale — exactly what the machine this
# was first written on showed: two skills roots two commits behind origin and
# the PATH copy two VERSION stamps behind the skill, with nothing tracking it.
#
# The registry is one JSON manifest in the user's home, written by install.sh
# and by `genome installs register`, read by `genome installs list|verify`:
#   {"schema": 1, "installs": [{"kind": "skill|bin|vendored|kb", "path": "...",
#     "version": "...", "registered": "ISO8601", "note": "..."}]}
# `kind` drives the upgrade advice: skills roots are updatable by install.sh's
# update branch, bins are re-linked by it, vendored copies upgrade via
# `genome upgrade --apply` (or `git pull` where the repo tracks them).
# A vendored entry is informational — this CLI never writes outside the home
# manifest without a command that names the target.
#
# `kb` is the knowledge-base kind: a directory holding genome.toml (or the legacy
# kb.toml) that may or may not vendor a CLI copy. It exists because every activated
# genome is a KB whether or not it vendors the CLI, and the vendored rows alone left
# three live KBs off the registry (the meta-root, pioneer-qf, and a nested KB that
# defers to its parent). A kb row with no local CLI reads version 'none' — present
# and legitimate, nothing to compare — and is never reported as a broken install.

import json
import os
import re
import subprocess
from pathlib import Path

INSTALLS_SCHEMA = 1


def installs_manifest() -> Path:
    return Path(os.environ.get("GENOME_INSTALLS") or "~/.config/genome/installs.json").expanduser()


def load_installs() -> dict:
    p = installs_manifest()
    if not p.is_file():
        return {"schema": INSTALLS_SCHEMA, "installs": []}
    data = json.loads(p.read_text())
    if not isinstance(data, dict) or "installs" not in data:
        die(f"{p}: not an installs manifest (expected JSON with an 'installs' list)")
    data.setdefault("schema", INSTALLS_SCHEMA)
    return data


def save_installs(data: dict) -> None:
    p = installs_manifest()
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    # A FIXED `.tmp` name is the defect: two concurrent runs write the same temp file,
    # so the second clobbers the first mid-write and `.replace()` publishes the other
    # run's JSON — silently, because the file is valid. The guard serialises the
    # read-render-write; the per-process temp name keeps the rename atomic.
    with Guarded(p):
        tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
        tmp.write_text(text)
        tmp.replace(p)


def _version_key(v: str) -> tuple:
    """A VERSION stamp as a sortable key: YYYY.MM.DD-N tuples compare chronologically, so
    'the freshest registered copy' is a max(), not a string compare."""
    m = re.match(r"(\d{4})\.(\d{2})\.(\d{2})-(\d+)$", v or "")
    return tuple(int(g) for g in m.groups()) if m else (0, 0, 0, 0)


def current_release(rows: list | None = None) -> str:
    """The release everything is measured against: max(running CLI, registered floor).

    The registered floor is the freshest skill/bin copy, which install.sh refreshes
    only at publish time: on a development day the floor sits one release behind the
    CLI actually running, and a comparison against it names a target that no longer
    exists. So the running CLI wins when it is newer, and a registry with no skill/bin
    row falls back to the running CLI alone — `genome kb list` and
    `_dispatch_upgrade` ask this same question and get the same answer."""
    skill_bin = [r for r in (rows if rows is not None else load_installs()["installs"])
                if r.get("kind") in ("skill", "bin")]
    floor = max((_version_of(Path(r["path"])) for r in skill_bin), key=_version_key, default="-")
    me = _file_version(Path(__file__).read_text())
    return me if not floor or _version_key(me) >= _version_key(floor) else floor


def _verify_against_shipped(rows: list, refresh: bool = False, as_json: bool = False) -> None:
    """The check the registry clause actually needs: every registered install against the
    SHIPPED reference, not against its own registration record. The reference is the
    freshest live version among the skill/bin rows — the copies install.sh manages —
    RAISED to the running CLI's own VERSION, because those rows are only as current as
    the last publish while the repo under development is by definition newer. A row whose
    live version is older is BEHIND and listed with the delta; a row whose version is not
    comparable (a fork with a local stamp) is reported UNKNOWN rather than silently
    green. Exit 2 when anything is behind: 'all upgrades are seamless' has to start
    with knowing which copies are behind."""
    live = {r["path"]: _version_of(Path(r["path"])) for r in rows}
    refs = [live[r["path"]] for r in rows if r.get("kind") in ("skill", "bin") and _version_key(live[r["path"]]) > (0,) * 4]
    if not refs:
        die("no skill/bins copy registered to use as the shipped reference — run install.sh "
            "or `genome installs register skill <root>` first", ERR)
    ref = max(refs, key=_version_key)
    # Same correction the dispatch needed (2026-10-31, commit for `2026.10.30-25`): the
    # registered floor is a PUBLISH-TIME snapshot, so on a development day it is one
    # release behind the CLI actually running, and this check then calls every copy "at
    # the shipped version" for a shipped version that no longer exists. Measured: the
    # four skill roots are at `2026.10.30-22`, the running CLI at `-25`, and this command
    # printed "shipped is 2026.10.30-22" — so an operator reading it learned the wrong
    # target. The running CLI wins for the same reason it wins in `_dispatch_upgrade`: it
    # is the newest thing the operator can name, and the floor still prevents dragging a
    # repo backwards from an older checkout.
    me = _file_version(Path(__file__).read_text())
    if _version_key(me) > _version_key(ref):
        ref = me
    behind, unknown, tampered, patched = [], [], [], []
    missing = []
    for r in rows:
        v = live[r["path"]]
        if v == "none" and r.get("kind") == "kb":
            # A kb row with no local CLI is the PATH-install shape (Q1, ruled
            # 2026-12-04): the repo works, it simply holds no copy to compare
            # against the shipped release — the same reason the dispatcher skips
            # it (`_repo_cli` is None). Reporting it MISSING would call a healthy
            # KB a lost install, which is what 56 migrated rows read on
            # 2026-12-04 before this branch existed.
            continue
        if v in ("missing", "none"):
            # A row whose path is gone. Skipping it here is what made `verify
            # --against-shipped` report 28 behind / 0 corrupted while 62 registered
            # paths did not exist: the rows that would have made the fleet verdict
            # honest were the rows this line dropped. A row whose copy is absent
            # tells the operator nothing about the SHIPPED comparison, so it is not
            # BEHIND — but it is the fleet losing a registered install, which is a
            # verdict of its own, printed and counted.
            missing.append((r, v))
        elif _version_key(v) < _version_key(ref):
            behind.append((r, v))
        elif _version_key(v) == (0,) * 4:
            unknown.append((r, v))
        elif not _matches_ledger(Path(r["path"]), v):
            # A copy that claims a released version but does not carry that release's
            # bytes. This is the integrity question the install-time check exists for:
            # a hand-edit, a bad merge, a file restored from the wrong backup, or a
            # partial write all look like a valid release from the version line alone.
            # The fleet's whole premise is that a vendored copy is the released file,
            # so a copy that is not reported CORRUPTED is a copy the operator cannot
            # trust — and it would otherwise pass this check as clean.
            #
            # EXCEPT when the repo DECLARES the divergence. Measured 2026-11-04:
            # holon's vendored CLI differs from the -74 release by 127 lines, and the
            # difference is the F1 rules (W00A/W00B) that upstream does not carry. That
            # divergence was not damage: the -71-era vendor was byte-identical to the
            # release AND carried ZERO F1 rules, because a re-vendor had wiped them. The
            # divergence appeared exactly when the rules were restored (commit edb9018).
            #
            # So the one alarm whose implied remedy — re-vendor to match the release —
            # would RE-BREAK the repo it names. The same sha comparison is called
            # "local patch" by `upgrade` and by `federation swap`; verify calling it
            # CORRUPTED was the same bytes with a contradictory label, and a gating
            # one. A declared patch is reported, not failed.
            if _declares_local_patch(Path(r["path"])):
                patched.append((r, v))
            else:
                tampered.append((r, v))
    for r, v in behind:
        print(f"BEHIND  {r['kind']:8} {r['path']} — {v}, shipped is {ref}")
    for r, v in missing:
        print(f"MISSING  {r['kind']:8} {r['path']} — the registered path does not exist; "
              f"`genome installs register {r['kind']} {r['path']}` re-registers it, "
              f"or `genome installs unregister {r['path']}` forgets a row whose install is gone")
    for r, v in unknown:
        print(f"UNKNOWN {r['kind']:8} {r['path']} — version {v!r} does not compare (a local stamp?)")
    for r, v in tampered:
        print(f"CORRUPTED {r['kind']:6} {r['path']} — claims {v} but its bytes differ from the release "
              f"(a hand-edit, a partial write, or the wrong restore)")
    for r, v in patched:
        print(f"PATCHED   {r['kind']:6} {r['path']} — claims {v} and its bytes differ from the release, "
              f"as its genome.toml declares (a deliberate local patch; the release bytes would drop it)")
    # The fourth question, added 2026-11-02 after the census measured 68 of 85 rows at
    # the shipped bytes on disk and older bytes at HEAD: a copy can be CURRENT and still
    # be one `git restore` from a regression. Behind/tampered are about what the bytes
    # ARE; this is about what git will let them STAY. It does not gate the exit code,
    # because a repo that intentionally gitignores its generated copy is healthy — this
    # prints the fact and lets the operator decide, which is the one judgement here that
    # 68 owners hold and this seat does not.
    uncommitted = []
    for r in rows:
        if r.get("kind") not in WATCHED_KINDS:
            continue
        p = Path(r["path"])
        found = _uncommitted_cli(p)
        if found:
            uncommitted.append((r, found))
    for r, (cli, st) in uncommitted:
        try:
            shown = cli.relative_to(Path(r["path"]))
        except ValueError:
            shown = cli
        print(f"UNCOMMITTED {r['kind']:6} {r['path']} — {shown} is modified in the working tree "
              f"({st}); git can discard it on the next restore/checkout")
    if uncommitted:
        print(f"note: {len(uncommitted)} row(s) hold the shipped bytes but have not committed them — "
              f"verify reads the disk, git holds the history, and only the owner knows which one is "
              f"authoritative")
    # The FIFTH question, added 2026-11-05: the rung above. A copy can be committed
    # AND clean AND still be nowhere the remote can reach it. `_uncommitted_cli`
    # asks about the working tree, and a committed copy has a clean working tree,
    # so that check is blind to this case by construction. Measured over the fleet
    # that same day: 62 of 63 repos with a reachable remote were ahead of it, 46
    # carrying an unpushed dispatch commit, and NO check anywhere reported it.
    # A copy the remote does not hold is a copy a fresh clone loses, so this is
    # the rung that says whether "the fleet carries it" is true of the REMOTE or
    # only of this machine. Like the rung above it is a report, not a gate: whose
    # commits belong on whose remote is the owner's call, and 46 owners hold it.
    unpushed = []
    # The REFRESH, when asked for. It is opt-in because the default path must stay
    # fast and must work with no network at all - the d12 defect was a check that
    # needed the network, and a 49-minute offline hang is worse than a stale ref.
    #
    # A refresh that FAILED is reported on its own line and changes NO verdict:
    # it says nothing about whether a commit is pushed, so it must not create an
    # UNPUSHED row, and it must not be silent, so the operator knows the verdict
    # below came from this machine's last known state. A failed refresh that
    # silently reused the local ref would be exactly the silent-green class this
    # session has been about.
    refresh_failures = []
    for r in rows:
        if r.get("kind") not in WATCHED_KINDS:
            continue
        p = Path(r["path"])
        if refresh:
            resolved = _push_remote(p)
            if resolved:
                remote, ref = resolved
                # Only refresh a remote this checkout has ALREADY contacted. Fetching
                # a remote it has never contacted would CREATE a tracking ref, and
                # that would silently convert the "never been fetched or pushed to"
                # unknown into a false certainty - the defect d12's state 4 covers.
                if ref:
                    ok, note = _refresh_tracking_refs(p, remote)
                    if not ok:
                        refresh_failures.append((r, note))
        found = _unpushed_cli(p)
        if found:
            unpushed.append((r, found))
    for r, note in refresh_failures:
        print(f"STALE-REF {r['kind']:6} {r['path']} — {note}; the push verdict below is from "
              f"this machine's last known state, not from the remote")
    for r, (cli, detail) in unpushed:
        try:
            shown = cli.relative_to(Path(r["path"]))
        except ValueError:
            shown = cli
        print(f"UNPUSHED  {r['kind']:6} {r['path']} — {shown}: {detail}; "
              f"a fresh clone of the remote does not have it")
    if unpushed:
        print(f"note: {len(unpushed)} row(s) hold a commit the remote does not — "
              f"verify reads the disk, the remote holds what everyone else gets, and only the owner "
              f"knows whether that commit belongs there")
    if not behind and not unknown and not tampered and not missing:
        if patched:
            print(f"verify: all {len(rows)} registered install(s) at the shipped version {ref} "
                  f"({len(patched)} carrying a declared local patch)")
        else:
            print(f"verify: all {len(rows)} registered install(s) at the shipped version {ref}")
        if as_json:
            jprint({"release": ref, "rows": len(rows), "ok": True,
                   "behind": [], "unknown": [r["path"] for r, _ in unknown],
                   "corrupted": [], "missing": [r["path"] for r, _ in missing],
                   "patched": [r["path"] for r, _ in patched],
                   "uncommitted": [], "unpushed": []})
        return
    die(f"{len(behind)} behind, {len(unknown)} unknown, {len(tampered)} corrupted, "
        f"{len(missing)} missing (shipped {ref})", ERR)


def _declares_local_patch(root: Path) -> bool:
    """True when the repo DECLARES that its vendored CLI carries a local patch.

    The declaration lives in the repo's own genome.toml, so the owner of the divergence
    says so in the file the owner controls, and the check has a fact to read rather than
    a guess. It is deliberately NOT inferred: an inferred "this looks intentional" would
    make the alarm silent exactly where it matters, since corruption and an intentional
    patch look identical on disk.

    The key is `[core] vendored_cli_patch`, a string naming the reason (a repo's own
    rules, or where the patch lives). An empty or absent value means "no declaration",
    which is the default for every repo in the fleet.
    """
    for name in ("genome.toml", "kb.toml"):
        f = root / name
        if not f.is_file():
            continue
        try:
            data = tomllib.loads(f.read_text())
        except (OSError, ValueError):
            continue
        val = (data.get("core") or {}).get("vendored_cli_patch")
        if isinstance(val, str) and val.strip():
            return True
    return False


def _release_ledger() -> dict[str, str]:
    """VERSION -> sha256 from the release ledger, or {} when no ledger is on the machine.

    The ledger lives beside the SKILL copy (`scripts/releases.txt`), which is the
    published source of truth, not beside each vendored copy. Measured 2026-10-31: a
    vendored repo holds `scripts/genome` and no `releases.txt` at all — so a check that
    looked beside every copy would find nothing on the entire fleet and report the
    estate clean. That is the defect this whole function exists to catch, reproduced
    inside the fix: reading the ledger from the copy instead of from the publisher.

    The kernel checkout counts too, since on a development day its ledger is ahead of
    the last publish and the operator is iterating against it.

    THE NEWEST LEDGER WINS, NOT THE FIRST. The first version of this returned the
    FIRST path that exists, and the four skills roots are listed before the kernel
    checkout, so on a development day the stale published ledger silently won over
    the current one. Measured 2026-11-06: all four skill copies carried a ledger
    ending at `2026.11.05-21` (115 rows) while `project-genome/scripts/releases.txt`
    was at `2026.11.05-23` (117 rows), so the two newest releases were invisible to
    the trust check. The consequence was not a cosmetic lag: `scripts/test_fleet_installs.py`
    case `test_i` relabels a copy's bytes to a version that IS recorded and the check
    must catch it, and it could not — `_matches_ledger` returned True for bytes that
    were not that release, because the ledger it consulted had no row for the version
    the copy claimed. A check that trusts a stale ledger does not fail closed; it
    fails OPEN on exactly the versions it cannot see.

    So every candidate ledger is read and the one with the newest recorded release
    is used. "Newest" is measured by the highest version in the ledger, not by file
    mtime: a ledger copied around the machine carries a fresh mtime and stale
    contents, and mtime is exactly the kind of proxy that makes a number wrong.

    `GENOME_LEDGER` overrides the candidate list with ONE path. It exists for the
    same reason the meta-root's `GENOME_REPO_LEDGER` exists: without it, the
    in-flight branch can only be exercised by editing a live ledger, and a test
    that asserts whatever the live state happens to be is a tautology rather than
    a check. With it, a test can point the check at a FIXTURE ledger and prove the
    check fails closed when the ledger is stale.
    """
    override = os.environ.get("GENOME_LEDGER")
    if override:
        candidates = (Path(override).expanduser(),)
    else:
        candidates = (Path("~/.agents/skills/project-genome/scripts/releases.txt").expanduser(),
                      Path("~/.claude/skills/project-genome/scripts/releases.txt").expanduser(),
                      Path("~/.codex/skills/project-genome/scripts/releases.txt").expanduser(),
                      Path("~/.zcode/skills/project-genome/scripts/releases.txt").expanduser(),
                      Path(__file__).resolve().parent.parent / "scripts" / "releases.txt")
    best: dict[str, str] = {}
    best_key: tuple = ()
    for c in candidates:
        if not c.is_file():
            continue
        out = {}
        for ln in c.read_text(errors="replace").splitlines():
            parts = ln.split()
            if len(parts) >= 2 and not ln.startswith("#"):
                out[parts[0]] = parts[1]
        if not out:
            continue
        key = _ledger_newest(out)
        if not best or key > best_key:
            best, best_key = out, key
    return best


def _ledger_newest(ledger: dict[str, str]) -> tuple:
    """The highest version a ledger records, as a comparable tuple.

    Version strings are `YYYY.MM.DD-N`, and the build number orders NUMERICALLY:
    `2026.11.05-10` is newer than `2026.11.05-2`, which as text it is not. A
    version this shape cannot order sorts lowest, so a ledger of only unorderable
    versions never wins over one that has a real release in it.
    """
    def key(v: str):
        m = re.match(r"^(\d{4})\.(\d{2})\.(\d{2})-(\d+)$", v.strip())
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))) if m else (0, 0, 0, 0)
    return max((key(v) for v in ledger), default=(0, 0, 0, 0))


def _matches_ledger(path: Path, version: str) -> bool:
    """True when a copy's bytes are the released bytes for its own VERSION.

    A copy whose sha matches the ledger is the release; one that does not is local, and
    the caller says so rather than trusting a version line a local edit left in place.
    This is the integrity question: without it, a hand-edit, a partial write, a bad
    merge, and a restore-from-the-wrong-backup are all indistinguishable from a genuine
    release, because each of them left the version line alone.

    Three states are deliberately NOT failures. A version with no ledger entry (an
    unreleased build the operator is iterating on, or a fork's own stamp), a path that is
    not a file (a register mistake, which `missing` already reports), and an unreadable
    file all return True: calling them corrupted would fail every machine
    mid-development. A False is reserved for bytes that provably differ from a release
    that IS recorded — the state where the operator has to look."""
    script = _script_of(path)
    if not script.is_file():
        return True
    ledger = _release_ledger()
    known = ledger.get(version, "")
    if not known:
        return True
    try:
        actual = hashlib.sha256(script.read_bytes()).hexdigest()
    except OSError:
        return True
    return actual.startswith(known)


def _script_of(path: Path) -> Path:
    """A registered path's genome script: the path itself when it is one (bin symlink or vendored
    scripts/genome), or the skills root's scripts/genome when the path is the root directory.

    A repo can vendor the CLI somewhere other than scripts/genome — pioneer-qf ships
    bin/genome — so both are probed. A path that has neither is a KB with no local CLI
    (the meta-root, a nested KB that defers to its parent): that is not 'missing', it is
    'no CLI here', and the caller must not report it as a broken install.

    A PACKAGE install is a third shape, and it was invisible here. `~/.local/bin/genome`
    is a console-script stub that uv/pip generates — a few lines of `import sys; from
    project_genome import main` — so it carries no VERSION line, and resolving the symlink
    lands on that stub instead of the CLI. Measured 2026-10-31: the registry reported the
    bin row as `?` while the real file beside it inside the uv environment was
    `2026.10.30-23`, one release ahead of every skills root on the machine. A registry
    that reads its own install as unknown cannot tell the operator what is behind, and
    that line was the only aggregate a fleet view could have been built on.

    The real CLI sits beside the stub inside the same environment:
    `<env>/lib/python*/site-packages/project_genome/_genome.py`. Probing it is what makes
    the registry, `installs list`, `installs verify` and every aggregate see an installed
    package as a versioned install rather than an unknown."""
    p = path
    if p.is_dir():
        for cand in (p / "scripts" / "genome", p / "bin" / "genome"):
            if cand.exists():
                return _package_cli(cand)
        return p / "scripts" / "genome"  # the canonical location, absent — reported as such
    return _package_cli(p)


def _package_cli(p: Path) -> Path:
    """A console-script stub's real CLI inside its environment, or the path unchanged.

    A real CLI carries a VERSION line in its head — a vendored `scripts/genome`, a skills
    root's copy, and the packaged `_genome.py` module itself all do — and is returned
    untouched. pioneer-qf's `bin/genome` is a vendored copy that carries VERSION, so this
    leaves it alone too.

    A bin with no VERSION line is read two ways, which is the whole of the honest answer:
    the path itself, and the path its symlink points at. Each is a `bin/` directory inside
    an environment, so each environment root is probed for
    `lib/python*/site-packages/*/_genome.py` — the uv-tool and plain-venv layouts
    respectively. When nothing is there the path is returned as given, so a genuinely
    unversioned path stays unversioned rather than being dressed up as an install."""
    try:
        if not p.is_file():
            return p
        if "VERSION" in p.read_text(errors="replace")[:512]:
            return p
    except OSError:
        return p
    bases = [p.parent]
    try:
        if p.resolve() != p:
            bases.append(p.resolve().parent)
    except OSError:
        pass
    for base in dict.fromkeys(bases):
        for cand in sorted((base.parent / "lib").glob("python*/site-packages/*/_genome.py")):
            if cand.is_file():
                return cand
    return p


def _is_kb(path: Path) -> bool:
    """A directory is an activated knowledge base when it holds genome.toml (or the
    legacy kb.toml). A KB may vendor no CLI at all — the meta-root and a nested KB
    that defers to its parent are both legitimate — so 'no local CLI' is a fact about
    the KB, not a broken install."""
    return (path / "genome.toml").is_file() or (path / "kb.toml").is_file()


def _version_of(path: Path) -> str:
    """A registered install's VERSION stamp, or 'missing'/'?' — the same regex `upgrade` trusts.

    A kb row with no local CLI reads 'none', not 'missing': the KB is present and
    working, it simply has no copy of the CLI to compare against. Reporting it as
    MISSING would put a healthy KB on the broken list."""
    p = _script_of(path)
    if not p.exists():
        return "none" if _is_kb(path) else "missing"
    if p.is_symlink():
        try:
            p = p.resolve()
        except OSError:
            return "?"
    if not p.is_file():
        return "none" if _is_kb(path) else "missing"
    m = re.search(r'^VERSION = "([^"]+)"', p.read_text(errors="replace"), re.M)
    if m:
        return m.group(1)
    return _version_by_asking(p)


def _version_by_asking(p: Path) -> str:
    """A third entry-point shape: the LAUNCHER. pioneer-qf's `bin/genome` is 251 lines
    that import `Shared.genome_lib` — the VERSION stamp lives in the package's
    `core.py`, not in the file the registry opens, so the regex above reads `?` and
    verify calls a healthy install UNREADABLE ("reinstall it" — advice that cannot
    work, because the decayed-package remedy does not apply to a modular fork).
    Measured 2026-12-04: the launcher answers `genome --version` with
    `genome 2026.11.05-21` — the install knows its own version; the registry just
    never asked. So it asks: `<cli> --version`, parsed for the stamp, only for a
    row that already reads `?` — the subprocess cost lands on the rare unreadable
    row, never on the fleet. A file that cannot answer (a decayed stub whose
    import fails, a non-Python path) still reads `?`, so the UNREADABLE verdict
    keeps meaning what it meant."""
    try:
        r = subprocess.run([sys.executable, str(p), "--version"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return "?"
    if r.returncode != 0:
        return "?"
    m = re.search(r"(\d{4}\.\d{2}\.\d{2}-\d+)", r.stdout + r.stderr)
    return m.group(1) if m else "?"


def _uncommitted_cli(repo: Path) -> tuple[Path, str] | None:
    """(cli file, `git status` line) when a repo's vendored CLI is modified but not
    committed, else None.

    Why this exists: measured 2026-11-02, the fleet's `2026.10.31-40` dispatch landed
    correctly in **68 of 85** registered rows and none of them committed it — `M
    scripts/genome` in `git status`, disk at the shipped bytes, HEAD one release train
    behind. `installs verify --against-shipped` read the disk and reported all 68
    healthy, so the estate's own check could not see that every one of them is one
    `git restore` / `checkout .` / `clean -fd` away from a nine-release rollback.
    **A guard that checks a write landed, and nothing that checks it stayed landed, is
    a guard that certifies a regression-in-waiting as healthy.** This is that missing
    rung, and it is deliberately a *report*, not a fix: 68 owners decide whether their
    vendored copy is tracked (committed) or generated (gitignored), and neither answer
    is this seat's to give.

    A repo with no .git is not uncommitted, it is unversioned, and a CLI that is
    committed-and-clean is exactly the state we want to leave alone."""
    if not (repo / ".git").exists():
        return None
    cli = _repo_cli(repo)
    if not cli:
        return None
    # A vendored copy reached through a symlink lives somewhere else in the same repo:
    # holon/scripts/genome -> holon/vendor/genome.py. `git status` on the LINK path
    # reports the link, which is clean and unchanged, while the TARGET it points at is
    # the modified file (measured 2026-11-02: ` M holon/vendor/genome.py`). Ask git
    # about the resolved path, so a symlinked copy is not reported clean when the bytes
    # it resolves to are the ones one `git restore` away from disappearing.
    try:
        rel = cli.resolve().relative_to(repo.resolve())
    except (OSError, ValueError):
        try:
            rel = cli.relative_to(repo)
        except ValueError:
            return None
    try:
        r = subprocess.run(["git", "-C", str(repo), "status", "--short", "--", rel],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    # An empty pathspec is a git error (exit 128), not an empty result: a copy git does
    # not know about at all reads exactly like a clean one if the failure is mistaken for
    # silence. Assert the call itself succeeded before believing what it does not say.
    if r.returncode != 0:
        return None
    out = r.stdout.strip()
    return (cli, out) if out else None


def _push_remote(repo: Path) -> tuple[str, str] | None:
    """(remote name, local tracking ref) for the branch this repo actually pushes to.

    The remote NAME varies across the fleet and is not always `origin`: measured
    2026-11-05, automaton has `github` and `gitlab` and NO `origin`. Asking only
    for `origin` reported 25 repos that DO have a remote as having none at all.
    The order is the branch's own upstream, else `origin`, else the first remote
    that has a local tracking ref.

    The upstream's remote NAME is not enough: `@{u}` is a local tracking ref that
    may be stale, and it names a REMOTE/BRANCH pair, so only the remote half is
    taken from it.

    THE SECOND HALF IS THE POINT, and it is what the first version of this function
    got wrong. The first version asked the LIVE REMOTE (`git ls-remote`), and that
    made a local check depend on the network. Measured 2026-11-05 over the whole
    fleet: the live-remote version cost **58.75s of ls-remote** against 0.63s for
    every local git call combined — a 200x slowdown on the command an operator runs
    to check their estate. And the offline case was not a corner case: with every
    remote pointed at a blackhole address, ONE unreachable `ls-remote` hit the
    60s timeout, and 63 repos with a remote extrapolated to **49 MINUTES** of
    hanging on a plane, offline, or behind a firewall.

    A check that takes 49 minutes offline does not run, so it sees nothing. The
    question this check asks — "is there a local commit the remote has not been
    told about" — is answered EXACTLY by the local tracking ref, which git
    updates on every push and fetch, with no network at all.

    So the ref is the comparison point, and the remote NAME is only reported so
    the operator knows which remote the verdict is about."""
    up = subprocess.run(["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "@{u}"],
                        capture_output=True, text=True, timeout=10)
    spec = up.stdout.strip() if up.returncode == 0 else ""
    names = subprocess.run(["git", "-C", str(repo), "remote"],
                           capture_output=True, text=True, timeout=10)
    if names.returncode != 0:
        return None
    remotes = names.stdout.split()
    # The candidate remotes, in the order the fleet's push audit settled on.
    order = []
    if spec and "/" in spec and spec.split("/")[0] in remotes:
        order.append(spec.split("/")[0])
    if "origin" in remotes:
        order.append("origin")
    order.extend(n for n in remotes if n not in order)
    for name in order:
        return (name, _tracking_ref(repo, name, spec))
    return None


def _tracking_ref(repo: Path, remote: str, spec: str) -> str | None:
    """The local ref that records what `remote` was last known to hold, or None.

    Three shapes, in order of precision:
      1. the branch's own upstream ref — the most precise, when the branch has one;
      2. the remote's `HEAD` symbolic ref — the remote's default branch;
      3. any other branch the remote is tracking — the least precise, and only
         used when nothing better exists.

    A repo with a remote but NO tracking ref has never fetched or pushed to it,
    so what the remote holds is UNKNOWN — and unknown is not clean."""
    if spec and spec.startswith(remote + "/"):
        cand = f"refs/remotes/{spec}"
        if _ref_exists(repo, cand):
            return cand
    sym = subprocess.run(["git", "-C", str(repo), "symbolic-ref",
                           f"refs/remotes/{remote}/HEAD"],
                          capture_output=True, text=True, timeout=10)
    if sym.returncode == 0 and sym.stdout.strip():
        cand = sym.stdout.strip()
        if _ref_exists(repo, cand):
            return cand
    out = subprocess.run(["git", "-C", str(repo), "for-each-ref",
                          "--format=%(refname)", f"refs/remotes/{remote}"],
                         capture_output=True, text=True, timeout=10)
    if out.returncode != 0:
        return None
    refs = sorted(r for r in out.stdout.split() if not r.endswith("/HEAD"))
    return refs[0] if refs else None


def _ref_exists(repo: Path, ref: str) -> bool:
    r = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", ref],
                       capture_output=True, text=True, timeout=10)
    return r.returncode == 0


def _refresh_tracking_refs(repo: Path, remote: str) -> tuple[bool, str]:
    """Fetch the remote so the tracking refs are current. Returns (refreshed, note).

    `refreshed` is True only when the fetch SUCCEEDED. A fetch that failed is a
    measurement that could not be taken, and it must never read as a refresh that
    was taken.

    THE BOUNDS ARE THE POINT. The d12 defect was a check that needed the network:
    one unreachable `ls-remote` hit a 60s timeout, and 63 repos extrapolated to 49
    MINUTES of hanging. So this fetch is bounded three ways:
      - a subprocess timeout of 10s, so a blackholed remote cannot hang the sweep;
      - git's own `http.lowSpeedLimit`/`lowSpeedTime`, so a slow-but-not-dead
        remote is also cut off;
      - `GIT_TERMINAL_PROMPT=0` and an empty `GIT_ASKPASS`, so it cannot wait on a human.
    """
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_ASKPASS"] = ""
    cmd = ["git", "-C", str(repo), "-c", "http.lowSpeedLimit=1", "-c", "http.lowSpeedTime=5",
           "fetch", "--quiet", remote]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10, env=env)
    except subprocess.TimeoutExpired:
        return (False, f"the fetch from {remote} timed out after 10s")
    except OSError as e:
        return (False, f"the fetch from {remote} could not be run: {e}")
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "").strip().splitlines()
        why = detail[0] if detail else f"git fetch exited {r.returncode}"
        return (False, f"the fetch from {remote} failed: {why}")
    return (True, "")


def _unpushed_cli(repo: Path) -> tuple[Path, str] | None:
    """(cli file, detail) when a repo's vendored CLI is committed but its commit is
    not on the remote, else None.

    This is the rung ABOVE `_uncommitted_cli`, and it exists because that rung is
    blind to this case BY CONSTRUCTION: it asks whether the working tree is
    modified, and a committed-but-unpushed copy has a CLEAN working tree. So the
    check that exists says nothing about the check that was missing.

    Measured 2026-11-05 over the whole fleet (77 vendored rows): 62 of the 63
    repos with a reachable remote are AHEAD of it, and 46 of those carry an
    unpushed dispatch commit — the fleet's own upgrade, committed and not pushed.
    The kernel had NO check for this at all: grepping all of `src/` for
    `ls-remote`, `rev-parse @{` and `upstream` finds nothing that compares a
    vendored repo to its remote, and no repo in the fleet has a genome `pre-push`
    hook (the one `pre-push` in the estate is git-lfs's). So the dispatch's
    promise — "the commit carries the CLI and nothing else" — was true only
    LOCALLY, and a fresh clone of any of those remotes got the old CLI.

    Like `_uncommitted_cli`, this is deliberately a *report*, not a fix, and it
    does NOT gate the exit code: whether a fleet repo's commits belong on its
    remote is the owner's call, and 46 owners hold it. What was missing was the
    FACT being visible at all.

    THE COMPARISON IS AGAINST THE LOCAL TRACKING REF, not the live remote, and
    that is a deliberate change from the first version of this check. The first
    version asked `git ls-remote` for the remote's HEAD, which made a local
    question depend on the network. Measured 2026-11-05 over the whole fleet:
    that cost **58.75s of network** against 0.63s for every local git call
    combined, and with the remotes unreachable it hit the 60s timeout per repo
    — **49 MINUTES** for the estate. A check that takes 49 minutes offline does
    not run, so it sees nothing.

    The tracking ref answers the SAME question exactly: git updates
    `refs/remotes/<remote>/<branch>` on every push and fetch, so "is there a
    local commit the remote has not been told about" is answered by comparing
    HEAD against it. Measured on the fleet: the local-only verdict agreed with
    the live-remote verdict on **78 of 78** repos, and took 0.33s against 59.4s.

    A repo with no remote is not unpushed, it is unversioned — the same
    distinction `_uncommitted_cli` draws for a repo with no .git. A repo whose
    remote has never been fetched or pushed to has NO tracking ref, so what the
    remote holds is UNKNOWN, never clean."""
    if not (repo / ".git").exists():
        return None
    cli = _repo_cli(repo)
    if not cli:
        return None
    resolved = _push_remote(repo)
    if not resolved:
        # No remote at all: unversioned, not unpushed.
        return None
    remote, ref = resolved
    if not ref:
        # A remote that has NEVER been fetched or pushed to has no tracking ref,
        # so what it holds is UNKNOWN. Unknown is not clean: reporting this as
        # pushed would be a measurement that could not be taken reading as a
        # pass, which is the silent-green class this check exists to end.
        return (cli, f"remote {remote} has never been fetched or pushed to, so whether "
                     f"the local commit is pushed cannot be decided")
    count = subprocess.run(["git", "-C", str(repo), "rev-list", "--count",
                             f"{ref}..HEAD"],
                            capture_output=True, text=True, timeout=10)
    if count.returncode != 0:
        # The ref is known but the comparison could not be made. That is a
        # measurement that could NOT be taken, and it must not read as a pass.
        return (cli, f"whether the local commit is pushed cannot be decided "
                     f"(remote {remote}, ref {ref})")
    n = count.stdout.strip()
    if not n:
        return None
    if n == "0":
        # Every local commit is already on the remote's last known state, so
        # there is nothing to push.
        return None
    return (cli, f"{n} commit(s) on HEAD are not on {remote}")


def _repo_cli(path: Path) -> Path | None:
    """The CLI a repo vendors, or None when it vendors none. bin/genome counts:
    pioneer-qf ships its copy there, and looking only in scripts/ made it invisible."""
    for cand in (path / "scripts" / "genome", path / "bin" / "genome"):
        if cand.is_file():
            return cand
    return None


def _dispatch_upgrade(rows: list, apply: bool, roots: list | None = None) -> None:
    """Dispatch an upgrade to every registered copy that is behind the shipped one.

    Each repo is upgraded by ITS OWN vendored CLI, run inside that repo — the
    vendored copy knows the repo's layout, and `upgrade` already refuses to swap a
    copy that carries a local patch (it keeps the diff and asks first), so a patched
    copy is never silently overwritten.

    A DRY RUN is the default: this writes into other people's repositories, and a
    fleet-wide rewrite is the operator's call. --apply performs it; every repo's
    result is reported, and one failure does not stop the rest.

    `--roots` scopes the dispatch. Measured 2026-10-30, the flag was parsed and then
    ignored — every byte of scope logic lived in `cmd_upgrade`, and the dispatcher
    ran the whole fleet regardless — so the sanctioned scoped test could not be
    performed at all. A scope that matches nothing now dies: an all-clear printed
    to a `--roots no-such-repo` request is the one output that must never appear,
    because the operator reading it concludes the fleet is current.

    THE REFERENCE IS MAX(RUNNING CLI, REGISTERED FLOOR). The registered floor came
    from the skills roots, which install.sh refreshes only at publish time: on a
    development day the roots sit one release behind the CLI actually running, and
    the dispatch reported that lagging copy as the target. `GENOME_SKILL` is handed
    to each vendored CLI, which already reads it, so a fleet dispatched from -23
    converges on -23 rather than stopping at the roots' -22 — the bootstrap
    failure proven in a sandbox, where a -23 dispatch delegated to each repo's own
    old CLI and the whole fleet pinned at -22."""
    skill_bin = [r for r in rows if r.get("kind") in ("skill", "bin")]
    if not skill_bin:
        die("no skill/bin copy registered to use as the shipped reference — "
            "run install.sh first", ERR)
    ref = current_release(rows)
    if roots:
        wanted = {r.strip().rstrip("/") for r in roots if r.strip()}
        before = len(rows)
        rows = [r for r in rows
                if str(Path(r["path"]).resolve().name) in wanted
                or r["path"].rstrip("/") in wanted
                or os.path.basename(r["path"].rstrip("/")) in wanted]
        if not rows:
            # 2026-10-30, `--roots no-such-repo` printed the all-clear line, which is the
            # one output that must never be produced by a scoped request that matched
            # nothing — an operator reading it would conclude the fleet is current.
            names = sorted({Path(r["path"]).resolve().name for r in load_installs()["installs"]})
            die("no registered install matches " + ", ".join(sorted(wanted))
                + f" ({before} registered; `genome installs list` names them)", ERR)
    # bin and skill rows are deliberately outside every dispatch: the installed CLI owns its
    # own update (a reinstall — `genome upgrade` names the command), and skills roots are
    # install.sh's publish-time job. Deliberate is not silent: name them, so an all-clear
    # line cannot stand next to copies this dispatch never even looked at.
    #
    # The names are DERIVED, not written out. The old sentence said "bin/skill row(s)"
    # regardless of what was actually skipped, so it kept describing a taxonomy that had
    # already changed — and a stale note beside a live list is how a reader concludes the
    # list is wrong.
    skipped = [r for r in rows if r.get("kind") not in DISPATCHED_KINDS]
    if skipped:
        skipped_kinds = sorted({r.get("kind") for r in skipped})
        print(f"note: {len(skipped)} {', '.join(skipped_kinds)} row(s) sit outside every dispatch — "
              f"the installed CLI moves by reinstall (`genome upgrade` names the command), "
              f"skills roots by install.sh at publish, a dev tree by its own git")
    targets = []
    for r in rows:
        if r.get("kind") not in DISPATCHED_KINDS:
            continue
        p = Path(r["path"])
        cli = _repo_cli(p)
        if cli is None:
            continue
        v = _version_of(p)
        if v and _version_key(v) < _version_key(ref):
            targets.append((r, cli, v))
    if not targets:
        print(f"dispatch: nothing to upgrade (every registered copy is at {ref})")
        return
    print(f"dispatch: {len(targets)} cop(y/ies) behind {ref}"
          + ("" if apply else " — DRY RUN (--apply performs the upgrade)"))
    # The swap source each repo's own CLI reads. `skill_copy()` probes the four
    # skills roots and picks the newest, so it resolves the release even when one
    # root lags — but a repo whose vendored CLI is OLDER than this dispatch still
    # hardcodes a single root inside ITSELF. Handing it the right source through the
    # env it already reads closes the bootstrap problem for every version at once,
    # which is the only way a fleet dispatched from -23 can reach -23.
    swap_source = skill_copy()
    env = dict(os.environ)
    if swap_source.is_file():
        env["GENOME_SKILL"] = str(swap_source)
        sv = _file_version(swap_source.read_text())
        if _version_key(sv) < _version_key(ref):
            # Say it out loud rather than letting a slow skills root pin the fleet:
            # the dispatch would report the target while every repo lands on the
            # source's version. The drill is to publish first (or point
            # GENOME_SKILL at the release), and this line names both.
            print(f"note: the swap source is {sv}, the dispatch target is {ref}")
            print(f"      each repo swaps in the source, so publish first, or "
                  f"GENOME_SKILL=<the {ref} copy> genome installs upgrade --apply")
        else:
            print(f"swap source: {swap_source} ({sv})")
    ok = skipped = failed = 0
    broken_out: list[tuple] = []  # (row, old_version, reason, child_output): upgraded, but left broken
    landed_rows: list = []        # rows whose disk re-read proved the swap landed at ref
    for r, cli, v in targets:
        cmd = [sys.executable, str(cli), "upgrade"] + (["--apply"] if apply else [])
        try:
            res = subprocess.run(cmd, cwd=str(Path(r["path"])), capture_output=True,
                                 text=True, timeout=300, env=env)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"ERROR  {r['path']} — {e}")
            failed += 1
            continue
        out = (res.stdout + res.stderr).strip()
        # THE VERDICT IS THE CHILD'S, NOT THE DISPATCH'S. `upgrade` exit 0 means the
        # swap happened, and a swap that leaves the KB broken still returns 0 — the
        # post-upgrade finding list only ever goes to stdout. Measured 2026-10-31 on
        # the live estate: the fleet run reported `dispatch: 74 ok` while one repo had
        # been left with a stale records zone the new CLI correctly caught, and the
        # fleet's own summary said nothing was wrong. So the dispatcher reads the
        # verdict the child already printed and reclassifies: a child whose post-upgrade
        # list names errors is NOT ok, whatever its exit status.
        broken = _child_broken(out)
        # THE SWAP IS ALSO VERIFIED ON DISK. A child that printed `upgraded ... to
        # <ref>` and exited 0 has still only CLAIMED it moved: the file could be
        # unchanged (a permissions hiccup in atomic_write's rename), land on the wrong
        # bytes (a stale GENOME_SKILL), or be half-written. Re-reading the copy after
        # the child exits is the one check that cannot be fooled by a report. This is
        # the integrity gate the operator asked for, and it runs whether the child
        # succeeds or fails: a repo claiming a successful swap that did not happen is
        # the state that must never read as green.
        if apply and res.returncode == 0:
            landed = _version_of(Path(r["path"]))
            if landed == ref:
                landed_rows.append(r)
            else:
                broken = broken or f"the copy is {landed} on disk, not {ref}"
            # THE DISPATCHER LINTS WITH THE NEW CLI, NOT THE CHILD'S VERDICT. The child
            # that just swapped its own vendored copy is running the OLD kernel — it
            # was started before the swap — so its post-upgrade lint is the OLD lint,
            # which cannot find what only the NEW kernel checks. Measured 2026-11-27 on
            # aportal: child said `lint: clean`, the new kernel on the identical tree
            # reported six E020 errors. This process holds the new code, so it is the
            # one place a fresh verdict is possible without a second upgrade pass.
            fresh = _new_cli_findings(Path(r["path"]) / "scripts" / "genome")
            if fresh:
                errs_n = sum(1 for f in fresh if f.startswith("E"))
                if errs_n:
                    broken = broken or f"{errs_n} error(s) under the new CLI: {fresh[0][:80]}"
        if res.returncode == 0:
            if not broken:
                ok += 1
                print(f"{'upgraded' if apply else 'would upgrade':14} {r['path']}  {v} → {ref}")
            else:
                # The swap succeeded, so the file moved — the KB needs a fix, not a
                # retry, and the line must say so. Reporting `ok` here is the whole
                # defect: it is the line an operator scans, and a `dispatch: 74 ok`
                # summary over a fleet with a broken member reads as a green fleet.
                broken_out.append((r, v, broken, out))
                print(f"{'upgraded but BROKEN':22} {r['path']}  {v} → {ref}  ({broken})")
            # The new lint output is part of the result, not noise: a fleet run that
            # prints only the version line leaves every post-upgrade fix list unread.
            # The header is the line an operator scans for, so it is named explicitly
            # rather than left to a numbered-line heuristic that would miss it.
            # Skip the first line: it is the child's own `path: a -> b` header, which the
            # dispatch already prints on its own target line above. Printing it twice is
            # how the duplicate `genome.toml: schema_version ...` line appeared.
            for line in out.splitlines()[1:]:
                s = line.strip()
                if not s:
                    continue
                if (s.startswith("lint:") or s.startswith("genome.toml:")
                        or s.startswith("post-upgrade:") or s.startswith("remedies:")
                        or s.startswith("after fixing:")):
                    print(f"        {s}")
            # The numbered findings themselves: `  1. E017 genome.toml: ...` — strip the
            # leading spaces and the `N. ` prefix is the marker. Capped at 5 because
            # lint output is read by agents and every line costs.
            shown = 0
            for line in out.splitlines():
                s = line.strip()
                if re.match(r"^\d+\. ", s) and shown < 5:
                    print(f"        {s}")
                    shown += 1
        elif "local edits" in out or "patch" in out.lower():
            # the copy carries a local patch: `upgrade` refused, which is the right
            # answer — it is reported, never forced through with --accept-patch-loss
            skipped += 1
            print(f"skipped (local patch)  {r['path']}  {v}")
        else:
            failed += 1
            # A child that produced no output still owes a REASON, not an exit status:
            # a crash and a clean refusal both surface as bare 1 otherwise, and the
            # whole point of a per-repo line is that it is actionable.
            why = (out.splitlines()[0] if out else
                   "exit " + str(res.returncode) + " (no output — run it directly: " + " ".join(cmd) + ")")
            print(f"ERROR  {r['path']} — {why}")
    if apply and landed_rows:
        # THE REGISTRY RECORDS WHAT THE DISPATCH LANDED. The manifest row's version is a
        # PUBLISH-TIME snapshot from registration day, and nothing refreshed it — so after
        # every dispatch `installs verify` called every copy it had just upgraded STALE
        # ("changed since registration"): true, and noise that drowns the row that drifted
        # for real. This dispatch already re-read the disk (the swap is verified on land),
        # so it is the writer that knows; it records the version it proved. `registered`
        # stays untouched — that field answers "when did we first see this", not "when
        # did it last change". Reload before writing: `--roots` filtered this view, and
        # saving the filtered subset would drop the rows it excluded.
        data = load_installs()
        landed_paths = {r["path"] for r in landed_rows}
        hit = 0
        for row in data["installs"]:
            if row["path"] in landed_paths:
                row["version"] = ref
                hit += 1
        save_installs(data)
        print(f"registry: {hit} row(s) recorded at {ref}")
    # A copy that upgraded but was left broken is its OWN category: it is not ok (the
    # KB needs a fix), not failed (the swap worked, a retry would not help), and not
    # skipped (nothing refused). Folding it into `ok` is what made a broken fleet report
    # itself green, so it is counted separately, printed with its fix list, and it fails
    # the run: a fleet that finished with a broken member has NOT finished.
    if broken_out:
        for r, v, why, out in broken_out:
            print(f"\nBROKEN {r['path']} — {why}")
            for line in out.splitlines():
                s = line.strip()
                if s.startswith("post-upgrade:") or s.startswith("remedies:") \
                        or s.startswith("after fixing:") or re.match(r"^\d+\. ", s):
                    print(f"        {s}")
        print(f"\ndispatch: {ok} ok, {len(broken_out)} upgraded but BROKEN, "
              f"{skipped} skipped (local patch), {failed} failed")
        die(f"{len(broken_out)} copy/copies upgraded but left broken — "
            f"`genome fleet lint` shows them, fix each then re-run", ERR)
    print(f"\ndispatch: {ok} ok, {skipped} skipped (local patch), {failed} failed")
    if failed:
        die(f"{failed} copy/copies failed to upgrade", ERR)


def _child_broken(out: str) -> str:
    """A child upgrade's own post-upgrade verdict, or '' when the child reported none.

    The child prints `post-upgrade: <N> error(s), <M> warning(s) to fix in this KB` after
    it swaps. Errors there are the new CLI saying this KB is now wrong, which is the one
    signal a dispatcher cannot see in the exit code: the swap succeeded and the operator
    still has work to do.

    Only ERRORS count. Warnings are advice about prose this release found, and an estate
    of 77 KBs carries 100 of them by design — treating them as breakage would fail every
    run for the normal state of the world, which is how a gate gets disabled.

    Returns the reason as a phrase for the line, so the dispatcher's report names what
    is wrong instead of just counting it."""
    for ln in out.splitlines():
        s = ln.strip()
        if not s.startswith("post-upgrade:"):
            continue
        m = re.search(r"(\d+)\s+error", s)
        if m and int(m.group(1)) > 0:
            return s.replace("post-upgrade:", "").strip()
    return ""


def _relocate(dry_run: bool) -> None:
    """Re-point registered rows whose directory moved; forget the ones that are gone.

    Measured on this machine 2026-12-04 (the numbers below are that day's, not a
    standing claim — re-derive before quoting them): the registry held 70 rows,
    every registered path existed, and `installs verify --against-shipped`
    reported 3 MISSING, not the 55 an earlier measurement of a different estate
    shape produced. MISSING means "this install is gone"; a registry that cannot
    follow a move reports the fleet losing installs it still has, and the
    operator hand-triages every row to find the ones really gone.

    A row is re-pointed ONLY when the corresponding new path EXISTS: a relocation
    is a fact on disk, never a pattern this guesses at. A row whose install is
    gone everywhere is forgotten, and verify keeps its MISSING list honest.
    """
    data = load_installs()
    moved, gone, kept, unchanged = [], [], [], 0
    for r in list(data["installs"]):
        old = Path(r["path"])
        if old.exists():
            unchanged += 1
            kept.append(r)
            continue
        # the registered path is gone: strip the moved component and see if the
        # same relative path still lives one directory up
        parts = old.parts
        i = next((k for k, seg in enumerate(parts) if seg == "my-projects"), None)
        cand = Path(*parts[:i], *parts[i + 1:]) if i is not None and len(parts) > i + 1 else old
        if cand != old and cand.exists():
            r["path"] = str(cand)
            r["moved_from"] = str(old)
            r["version"] = _version_of(cand)
            r["registered"] = today_iso()
            moved.append((str(old), str(cand)))
            kept.append(r)
            continue
        gone.append(str(old))
    if dry_run:
        for a, b in moved:
            print(f"would re-point  {a} -> {b}")
        for p in gone:
            print(f"would forget    {p} -- the install is gone")
        print(f"relocate: {len(moved)} to re-point, {len(gone)} to forget, "
              f"{unchanged} unchanged (dry run)")
        return
    data["installs"] = kept
    for a, b in moved:
        print(f"re-pointed      {a} -> {b}")
    for p in gone:
        print(f"forgot          {p} -- the install is gone")
    if moved or gone:
        save_installs(data)
        print(f"relocate: {len(moved)} row(s) re-pointed, {len(gone)} forgotten, "
              f"{unchanged} unchanged")
    else:
        print("relocate: every registered path exists, nothing to re-point")


def cmd_installs(args) -> None:
    """installs: list | verify | register | scan -- the machine's genome installs, one manifest."""
    if args.installs_cmd == "relocate":
        _relocate(getattr(args, "dry_run", False))
        return
    if args.installs_cmd == "upgrade":
        _dispatch_upgrade(load_installs()["installs"], getattr(args, "apply", False),
                         getattr(args, "roots", None))
        return
    if args.installs_cmd == "list":
        data = load_installs()
        rows = data["installs"]
        if not rows:
            print(f"no installs registered — install.sh registers them, or `genome installs register <kind> <path>`")
            if getattr(args, "json", False):
                jprint({"installs": []})
            return
        for r in rows:
            v = _version_of(Path(r['path']))
            # 'none' on a kb row is the PATH-install shape (Q1, 2026-12-04): the repo
            # runs the PATH CLI, so no local copy's version can drift — say that, or
            # 'none' reads as "unknown" forever.
            shown = "none (PATH install)" if v == "none" and r['kind'] == "kb" else v
            print(f"{r['kind']:8} {r['path']}")
            print(f"         version {shown} · registered {r.get('registered', '?')}"
                  + (f" · {r['note']}" if r.get("note") else ""))
        if getattr(args, "json", False):
            jprint({"installs": [{"kind": r["kind"], "path": r["path"],
                                 "version": _version_of(Path(r["path"])),
                                 "registered": r.get("registered"), "note": r.get("note", "")}
                                for r in rows]})
        return
    if args.installs_cmd == "register":
        kind = args.kind
        raw = Path(args.path).expanduser()
        # Record the path AS GIVEN (not resolved): a bin entry is the symlink the
        # operator manages, and resolving it would point the registry inside a skills
        # root that install.sh updates separately. _version_of reads through the link.
        path = str(raw) if raw.is_absolute() else str(raw.resolve())
        if kind not in KINDS:
            die(f"kind must be {' | '.join(KINDS)} (got {kind})", ERR)
        data = load_installs()
        rows = [r for r in data["installs"] if r["path"] != path]
        rows.append({"kind": kind, "path": path,
                     "version": _version_of(Path(path)), "registered": today_iso(),
                     "note": args.note or ""})
        data["installs"] = rows
        save_installs(data)
        print(f"registered: {kind} {path} (version {_version_of(Path(path))})")
        return
    if args.installs_cmd == "unregister":
        # The registry had no way to forget, so a path that no longer exists stayed
        # listed forever: measured 2026-10-30, `holon-personal` (and its nested
        # `holon-personal/holon`) were still registered as kb rows although the
        # directory is gone, and every upgrade dry run counted them as targets. A
        # registry that cannot forget reports a fleet size that is too high, which is
        # the same class of lie as an empty registry reporting green.
        cand = getattr(args, "kind", None)
        # The path is the FIRST positional, but `installs` shares its positionals
        # with `register` (kind, then path), so `unregister <path>` puts the path in
        # `kind` and leaves `path` None. Accept either: the four real kinds are
        # refused so a typo like `unregister kb` says so instead of hunting for a
        # repo called "kb".
        if not args.path and cand and cand not in KINDS:
            args.path, cand = cand, None
        if not args.path:
            die("unregister needs the path: `genome installs unregister <path>` "
                "(or `installs list` to see them)", ERR)
        raw = Path(args.path).expanduser()
        data = load_installs()
        rows = data["installs"]
        # Exact path first. A NAME match is offered only when it is unambiguous:
        # `holon` and `project-genome` each resolve to several rows (the four skill
        # roots), and a name match there would drop rows the operator never named.
        hit = [r for r in rows if r["path"] == str(raw)
               or r["path"] == str(raw.resolve())]
        if not hit:
            by_name = [r for r in rows if Path(r["path"]).name == raw.name]
            if len(by_name) > 1:
                die(f"'{raw.name}' matches {len(by_name)} registered installs — "
                    "pass one in full: " + ", ".join(r["path"] for r in by_name), ERR)
            hit = by_name
        if not hit:
            print(f"no registered install matches {raw} — nothing to unregister")
            return
        gone = [r["path"] for r in hit]
        data["installs"] = [r for r in rows if r not in hit]
        save_installs(data)
        for p in gone:
            print(f"unregistered: {p}")
        print(f"{len(gone)} row(s) removed")
        return
    if args.installs_cmd == "verify":
        data = load_installs()
        rows = data["installs"]
        # An EMPTY registry is not a pass: on a fresh machine nothing has proven
        # itself yet, and a green line here is exactly the silent failure this
        # registry exists to catch. Say nothing-tested and exit 2, so a new
        # agent or a post-install gate cannot read "0 installs" as healthy.
        if not rows:
            die("no installs registered — this machine has proven nothing: run install.sh "
                "(it registers everything it creates), or `genome installs scan`", ERR)
        if getattr(args, "against_shipped", False):
            _verify_against_shipped(rows, refresh=getattr(args, "refresh", False),
                                    as_json=getattr(args, "json", False))
            return
        stale, broken, unreadable = [], [], []
        # The file this command is running FROM. A registered row that resolves to it
        # cannot be stale against itself: on the kernel machine every skills root and
        # the PATH bin are symlinks into this repo, so each release would flag all of
        # them until someone re-registered — noise that teaches the reader to ignore
        # STALE. A real copy (pipx env, npx skill dir, vendored file) resolves
        # elsewhere and is still checked.
        self_script = Path(__file__).resolve()
        for r in rows:
            p = Path(r["path"])
            v = _version_of(p)
            if v == "missing":
                broken.append((r, v))
            elif v == "none":
                # a KB with no local CLI: present and legitimate, nothing to compare
                continue
            elif v == "?":
                # A registered copy whose entry point carries no VERSION stamp — the measured
                # shape is a decayed package install (the uv tool venv on this machine lost its
                # package; the shim stayed on PATH and every invocation tracebacks). "?" against
                # the manifest's own "?" compares equal, so the silence here is the exact silent
                # failure this registry exists to catch. And the copy cannot doctor itself: the
                # CLI is the thing that is broken.
                unreadable.append((r, v))
            elif r.get("version") and r["version"] != "?" and v != r["version"]:
                if _script_of(p).resolve() == self_script:
                    continue
                stale.append((r, v))
        for r, v in broken:
            print(f"MISSING {r['kind']} {r['path']} (was version {r.get('version', '?')})")
        for r, v in unreadable:
            print(f"UNREADABLE {r['kind']} {r['path']} — no VERSION stamp in the entry point; "
                  f"the install is decayed — reinstall it (genome upgrade names the command)")
        for r, v in stale:
            print(f"STALE   {r['kind']} {r['path']} — manifest says {r['version']}, on disk {v}; "
                  f"`genome installs register {r['kind']} {r['path']}` re-stamps it if the new "
                  f"version is the one you meant to ship")
        if not broken and not unreadable and not stale:
            print(f"verify: all {len(rows)} registered install(s) present, versions unchanged")
            return
        die(f"{len(broken)} missing, {len(unreadable)} unreadable, {len(stale)} changed since registration", ERR)
    if args.installs_cmd == "scan":
        # Find installs the manifest does not know about. Skills roots come from the
        # harness conventions install.sh probes; bins from PATH; vendored copies by
        # walking parents is out of scope — a machine's repos are too many to sweep.
        known = {r["path"] for r in load_installs()["installs"]}
        # every registered path's resolution too: a bin LINK and the script it points at
        # are the same install recorded two ways
        rows = load_installs()["installs"]
        resolved_known = {k for r in rows
                          for k in (r["path"], str(_script_of(Path(r["path"])).resolve()))}
        # and every registered ROOT's resolution: on a machine whose skills roots are
        # symlinks into one real directory (this one: all six resolve to the kernel
        # repo), the resolved candidate IS the registered install — comparing it
        # against the unresolved `known` strings reported the same repo once per
        # root, exit 2, on every scan (measured 2026-12-05).
        resolved_roots = {str(Path(r["path"]).resolve()) for r in rows}
        found = []
        seen = set()
        # An ACTIVATED GENOME sweep: a directory holding genome.toml (or the legacy
        # kb.toml) is a knowledge base, whether or not it vendors a CLI copy. Walking
        # a root for those is how a repo that has no scripts/genome — a meta-root, a
        # nested KB that defers to its parent — still reaches the registry, and it is
        # the sweep that finds KBs nobody registered by hand.
        for root in (getattr(args, "roots", None) or []):
            rp = Path(root).expanduser().resolve()
            if not rp.is_dir():
                die(f"scan root is not a directory: {rp}", ERR)
            for cand in sorted(rp.rglob("genome.toml")) + sorted(rp.rglob("kb.toml")):
                d = cand.parent
                if not any(x in d.parts for x in (".git", "node_modules", "target", ".venv", "venv", "__pycache__")):
                    if str(d) not in known and ("kb", str(d)) not in seen:
                        seen.add(("kb", str(d)))
                        found.append(("kb", str(d)))
        for root in ("~/.agents/skills/project-genome", "~/.claude/skills/project-genome",
                     "~/.operant/skills/project-genome", "~/.local/share/agents/skills/project-genome",
                     "~/Library/Application Support/agents/skills/project-genome"):
            p = Path(root).expanduser()
            if not p.is_dir():
                continue
            rp = str(p.resolve())
            # silenced when the root itself, or what it resolves to, is registered —
            # a link into a tracked root is the same install, exactly as for bins
            if str(p) in known or rp in known or rp in resolved_roots or rp in resolved_known:
                continue
            if ("skill", rp) not in seen:
                seen.add(("skill", rp))
                found.append(("skill", str(p)))
        for d in os.environ.get("PATH", "").split(os.pathsep):
            b = Path(d).expanduser() / "genome"
            # Three ways this bin can be accounted for, any one of which silences scan:
            # (1) its own path was registered (a bin entry records the link as given);
            # (2) its RESOLUTION is a registered path or a registered root's script
            #     (a link into an already-tracked skills root is the same install);
            # (3) nothing above — then it is a real unregistered install.
            try:
                bres = str(b.resolve())
            except OSError:
                bres = ""
            if b.exists() and str(b) not in resolved_known and bres not in resolved_known \
                    and ("bin", str(b)) not in seen:
                seen.add(("bin", str(b)))
                found.append(("bin", str(b)))
        if not found:
            print("scan: no unregistered installs found")
            return
        for kind, p in found:
            print(f"unregistered {kind} {p} — `genome installs register {kind} {p}`")
        die(f"{len(found)} unregistered install(s) — register them so upgrades reach them", ERR)


def today_iso() -> str:
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M")
