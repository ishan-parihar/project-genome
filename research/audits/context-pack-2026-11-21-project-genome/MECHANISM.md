# F-ANALYSIS — the mechanism, verbatim from the tree

Three artefacts under review, quoted from the working tree at the commit this round

was built from, so the reviewer reads what runs rather than a description of it.

Extracted by `measure_round.py`-adjacent slicing at build time, not hand-copied, so

the quoted bytes cannot drift from the tree.


## F1 — the kind taxonomy and what each kind permits (`src/16b_installs.py`)

```python
KINDS = ("skill", "bin", "vendored", "kb", "dev")

# Kinds whose WORKING TREE this registry watches for uncommitted and unpushed work.
# `dev` is in, because uncommitted work is not a defect there — it is the normal state
# of a tree being developed in, and the point is that it is REPORTED rather than invisible.
#
# `skill` is in TOO, and that is a correction. It was out, on the invariant that
# "install.sh owns its bytes and resets it from origin". The same change that gave the
# kernel a `dev` row also made `install.sh` leave a linked canonical destination alone —
# so for any symlinked skill root that invariant is now FALSE, and the exemption was
# covering rows that hold exactly the uncommitted work this check exists to report.
#
# Measured 2026-11-21, after the unification: a `skill` row whose tree held a modified
# file was registered and `installs verify --against-shipped` printed nothing. The
# kernel escaped only because it ALSO carries a `dev` row. Verified again as a
# `/tmp/sk-root` experiment before this change.
#
# A kind added later lands here or it lands in a red test; the alternative is a new
# kind defaulting to exempt, which is the silent-forew class this whole module exists
# to prevent.
WATCHED_KINDS = ("skill", "bin", "vendored", "dev")
```

## F2 — the check that reads the kind, and the comment that decides who may act

```python
    uncommitted = []
    for r in rows:
        if r.get("kind") not in WATCHED_KINDS:
            continue    # a skills root is a checkout of the publisher, not a working tree
        p = Path(r["path"])
        found = _uncommitted_cli(p)
        if found:
```

## F3 — the guard that now refuses before it writes (`scripts/build.py`)

```python

ver = re.search(r'^VERSION = "([^"]+)"', built, re.M).group(1)
sha = hashlib.sha256(built.encode()).hexdigest()
rel = root / "scripts" / "releases.txt"
lines = rel.read_text().splitlines() if rel.exists() else []
prior = next((ln.split()[1] for ln in lines if ln.startswith(ver + " ") and len(ln.split()) >= 2), None)
if prior and prior != sha:
    sys.exit(f"refusing: {ver} was released as {prior} and this build is {sha}.\n"
             "A released version's checksum must not change: the fleet's vendored copies are compared\n"
             "against it by sha, and a new checksum makes every one of them look hand-patched.\n"
             "Bump VERSION in src/01_constants.py instead.")
out.write_text(built)
out.chmod(0o755)
if os.environ.get("GENOME_NO_LEDGER") != "1":
    # GENOME_NO_LEDGER=1 marks a TRANSIENT build: the artifact is built and used, but the
    # ledger must not learn its checksum, because a test build's row is a trust record for
    # bytes nobody released. Measured pollution: the live ledger carried 2026.11.05-5/-6
    # rows from harness runs that bumped VERSION on the way to a real release, and a
    # poisoned ledger is worse than an empty one — `installs verify` compares copies
    # against exactly these rows.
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
    if [ -e "$CANON_DEST/scripts/genome" ] && ! git -C "$CANON_DEST" diff --quiet -- scripts/genome 2>/dev/null; then
      warn "$CANON_DEST has its own uncommitted scripts/genome — not resetting it"
      warn "  inspect it with: git -C $CANON_DEST diff -- scripts/genome"
      warn "  upgrade that copy with: genome installs upgrade --apply (from inside $CANON_DEST)"
    elif git -C "$CANON_DEST" fetch origin "$BRANCH" --quiet && git -C "$CANON_DEST" reset --hard "origin/$BRANCH" --quiet; then
      info "updated skill: $CANON_DEST"
    else
      warn "could not update $CANON_DEST — is another process holding it?"
    fi
  elif git clone --depth 1 --branch "$BRANCH" "$REPO" "$CANON_DEST" --quiet 2>/dev/null; then
    info "installed skill: $CANON_DEST"
  else
    warn "could not clone the skill into $CANON_DEST"
  fi
```
