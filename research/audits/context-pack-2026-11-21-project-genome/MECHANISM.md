# F-ANALYSIS — the mechanism, verbatim from the tree

Three artefacts under review. Each is quoted from the working tree at the commit this round
was built from, so the reviewer reads what runs rather than a description of it.

## F1 — the kind taxonomy and what each kind permits (`src/16b_installs.py`)
```python
KINDS = ("skill", "bin", "vendored", "kb", "dev")

# Kinds whose WORKING TREE this registry watches for uncommitted and unpushed work.
# `skill` stays out: install.sh owns its bytes and resets it from origin. `dev` is in,
# because uncommitted work is not a defect there — it is the normal state of a tree
# being developed in, and the point is that it is REPORTED rather than invisible.
WATCHED_KINDS = ("vendored", "bin", "dev")
WATCHED_KINDS = ("vendored", "bin", "dev")

```

## F2 — the two checks that read the kind, and the comment that decides who may act
```python
    uncommitted = []
    for r in rows:
        if r.get("kind") not in WATCHED_KINDS:
            continue    # a skills root is a checkout of the publisher, not a working tree
        p = Path(r["path"])
        found = _uncommitted_cli(p)
        if found:
            uncommitted.append((r, found))
```

## F3 — the guard that now refuses before it writes (`scripts/build.py`)
```python
ledger = os.environ.get("GENOME_NO_LEDGER") != "1"
if ledger:
    lines = rel.read_text().splitlines() if rel.exists() else []
    # A released version's checksum is a promise: `genome upgrade` compares a vendored copy against it to
    # tell a release from a hand-patched one. Rewriting that line after the fleet has vendored the build
    # makes every copy look patched. So a build that changes the bytes but not the version is refused,
    # and the fix is a version bump, not a new checksum for the same version.
    #
    # THIS REFUSAL MUST PRECEDE THE WRITE. It used to sit after `out.write_text(built)`,
    # so a refused build still overwrote scripts/genome: the tree was left holding bytes
    # that matched no release, and `build.py --check` then passed against them because
    # it compares the file to src/. A guard that fires after the damage reports a
    # refusal the working tree has already ignored. Measured 2026-11-21.
    prior = next((ln.split()[1] for ln in lines if ln.startswith(ver + " ") and len(ln.split()) >= 2), None)
    if prior and prior != sha:
        sys.exit(f"refusing: {ver} was released as {prior} and this build is {sha}.\n"
                 "A released version's checksum must not change: the fleet's vendored copies are compared\n"
                 "against it by sha, and a new checksum makes every one of them look hand-patched.\n"
                 "Bump VERSION in src/01_constants.py instead.")
out.write_text(built)
out.chmod(0o755)
if ledger:
    lines = [ln for ln in lines if not ln.startswith(ver + " ")]
    rel.write_text("\n".join(lines + [f"{ver} {sha}"]) + "\n")
```

## F4 — install.sh: the link branch that must precede the clone branch
```bash
  if [ -L "$CANON_DEST" ]; then
    # A LINK AT THE CANONICAL DESTINATION IS A DELIBERATE UNIFICATION, NOT A BROKEN
    # INSTALL. It points at the repository this machine develops, and that repository
    # is the source of truth — so a link is reported and left alone.
    #
    # This branch MUST come before the `-d .git` test below, because `-d` FOLLOWS
    # LINKS: with a linked canonical root the old ordering could not tell a link from
    # a clone, and the fetch/reset --hard then ran against the DEVELOPER'S OWN WORKING
    # TREE — the one place uncommitted work lives, and a reset there destroys it. The
    # only guard in that path checked `scripts/genome` alone, so every other uncommitted
    # file was unprotected.
    #
    # Measured 2026-11-21: six consumer roots linked at the dev repo. The branch this
    # replaces ("is a symlink, not a clone — replacing it with a real copy") would have
    # deleted the unification and re-cloned a second divergent copy on the next run,
    # which is the exact failure the unification exists to end.
    info "skill: $CANON_DEST -> $(readlink -f "$CANON_DEST") — a link, left alone"
    info "  update it by updating that repository: git -C $(readlink -f "$CANON_DEST") pull"
  elif [ -d "$CANON_DEST/.git" ]; then
```
