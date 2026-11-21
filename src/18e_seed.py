# ---------------------------------------------------------------- project seed
#
# The cold-start foundation and the checks that keep it true. `genome init --surface`
# scaffolds the project contract; `genome seed --reviewed` certifies that its
# placeholders were replaced with project-specific content; `genome lint` fails hard on
# a seeded project whose foundation is missing, incomplete, or stale.
#
# Why this is a module rather than more rows in `core`: the questions it asks belong to
# the project's own contract, not to genome's memory spine, and a repo that has not
# opted in must be able to ignore the whole slice. Silence is the default — a genome
# with no `[project]` declaration is a legacy repo and no seed check asks anything of
# it, which is what lets 64 live repositories upgrade the CLI without going red.

import re as _re
from pathlib import Path as _Path


def seed_surfaces(cfg) -> dict[str, dict]:
    """The surface registry this repo sees: the built-ins plus any it declares itself.

    A custom surface extends the registry without forking the CLI, which is what keeps
    "any project" honest: genome enforces the declaration, it does not need to know the
    technology. A custom entry that omits a key inherits the built-in's shape.
    """
    out = {name: dict(spec) for name, spec in SURFACES.items()}
    for name, spec in (cfg.get("project", "custom", {}) or {}).items():
        merged = dict(spec)
        base = SURFACES.get(name, {})
        for key in ("docs", "sections"):
            if not merged.get(key) and base.get(key):
                merged[key] = base[key]
        out[name] = merged
    return out


def seed_state(cfg) -> str:
    return str(cfg.get("project", "state", "") or "")


def seed_required_docs(cfg, surfaces: dict | None = None) -> dict[str, tuple[str, ...]]:
    """{path: required sections} for every seed document this repo has declared.

    Built from the surface registry so one question has one owner: a repo states its
    surfaces and the registry says what that surface owes. A legacy repo states
    nothing and gets nothing.
    """
    surfaces = surfaces if surfaces is not None else seed_surfaces(cfg)
    sections = {name: tuple(SEED_SECTIONS[name]) for name in SEED_CORE_DOCS}
    # Only the surfaces this repo DECLARES contribute their sections. Passing the whole
    # registry would give a CLI repo the "Authority and citation" heading a knowledge
    # base owes, and every project the documentation of every other kind.
    declared = set(cfg.get("project", "surfaces", []) or [])
    for name in (declared or set(surfaces)):
        spec = surfaces.get(name, {})
        # A surface's `sections` are architecture headings: "Command surface",
        # "Request lifecycle", "Device boundary". They attach to the architecture
        # document, which is where a reader looks for what the boundary does — not to
        # a document of their own, which would answer the same question twice.
        # Built sections come first so the registry's own titles lead.
        extra = tuple(spec.get("sections", ()))
        if extra:
            sections["docs/ARCHITECTURE.md"] = sections["docs/ARCHITECTURE.md"] + extra
        for doc in spec.get("docs", ()):
            sections.setdefault(doc, ())
    return {p: tuple(s) for p, s in sections.items()}


def _seed_lines(text: str) -> list[str]:
    """Lines with the generated zones blanked, so a zone body is never read as prose."""
    body = text
    for _, (_, content) in _zones(text).items():
        body = body.replace(content, "")
    return body.splitlines()


def _zones(text: str) -> dict[str, tuple[str, str]]:
    """{zone name: (sha, body)} — a dict, because a caller reads the bodies to blank them."""
    return {m.group(1): (m.group(2), m.group(3)) for m in ZONE_RE.finditer(text)}


def _section_names(lines: list[str]) -> set[str]:
    return {_re.sub(r"\s+", " ", ln.lstrip("# ").strip().lower()) for ln in lines if ln.startswith("#")}


def lint_seed(cfg) -> list[str]:
    """E659/E660/W656/W657: the project contract a repo declares, kept true.

    The four states a seeded project's foundation can be in, and why each is an error
    rather than a warning:

    - **missing** — the repository declares a project contract and the document is not
      there. A declaration that points at nothing reads as satisfied and is not, which
      is the same defect E653 carries for outward docs.
    - **incomplete** — the document exists but still carries its scaffold marker or is
      missing a required section. This is the half a naive existence check cannot see,
      and it is the half that mattered on the estate: an architecture stub satisfies
      "exists" and tells an agent nothing about the system.
    - **stale** — the architecture's verification map names a claim or a check the
      intent no longer carries, or names a check that does not exist. A map against an
      intent that moved is a map against nothing.
    - **untraceable** — an acceptance claim in the intent has no row in the
      verification map. A claim nobody can test is a statement, not an acceptance
      criterion, and the project's own contract is what makes that visible.

    Severity is `E` because a repo that has run `genome seed --reviewed` has asserted
    its foundation is complete; a degraded assertion is the one integrity fact that must
    stop a commit. A `scaffolded` repo is still filling in and reports `W` instead, so a
    fresh project can commit its scaffold without being told it is broken.
    """
    surfaces = seed_surfaces(cfg)
    declared = [s for s in cfg.get("project", "surfaces", []) or [] if s in surfaces]
    if not declared:
        return []  # legacy: no project contract declared, no seed question asked
    state = seed_state(cfg)
    err = "E" if state == "seeded" else "W"
    out: list[str] = []
    lines_by_doc = {}

    for path, sections in seed_required_docs(cfg, surfaces).items():
        p = cfg.root / path
        if not p.is_file():
            out.append(f"{err}659 {path} is part of the declared project contract "
                       f"(surfaces: {', '.join(declared)}) and does not exist")
            continue
        text = read(p)
        lines_by_doc[path] = text
        if SEED_MARK in text:
            out.append(f"{err}659 {path} still carries `{SEED_MARK}` — run `genome seed` "
                       f"after replacing its scaffold statements with project-specific content")
        lines = _seed_lines(text)
        names = _section_names(lines)
        # A required section is satisfied by its heading OR by a table whose header
        # column carries it. The scaffold's runbook answers "commands" and "environment
        # traps" as `| task | command | traps |`, so demanding the heading form would
        # report the tool's own scaffold as incomplete — a warning that fires on the
        # scaffolding is a warning the reader learns to skip.
        columns = {c.strip().lower() for ln in lines if ln.lstrip().startswith("|")
                   for c in ln.strip().strip("|").split("|")}
        table_alias = {"commands": "command", "command surface": "command",
                       "environment traps": "traps"}
        for sec in sections:
            if sec.lower() in names:
                continue
            if table_alias.get(sec.lower(), sec.lower()) in columns:
                continue
            out.append(f"{err}659 {path} is missing the required section `{sec}`")
        # a required doc holding nothing but headings and markers is the E653 shape
        body = [ln for ln in lines if ln.strip() and not ln.lstrip().startswith("#") and SEED_MARK not in ln]
        if not body:
            out.append(f"{err}660 {path} holds no content beyond its headings — a document "
                       f"that exists and says nothing is the failure this check is for")

    # ---- traceability: intent claims must reach the verification map ----
    # The gate is "the two documents are present", not "the project is seeded": the
    # review gate itself calls this function to decide whether the project is ready to
    # be promoted, so gating on the promoted state made the traceability check blind at
    # exactly the moment it had to bite — `genome seed --reviewed` certified an
    # unmapped claim because the check that would have named it skipped itself.
    intent = lines_by_doc.get("docs/INTENT.md", "")
    arch = lines_by_doc.get("docs/ARCHITECTURE.md", "")
    claims = set(_re.findall(r"\bAC-\d+\b", intent))
    if intent and arch is not None:
        mapped = set(_re.findall(r"\bAC-\d+\b", arch))
        for cid in sorted(claims - mapped):
            out.append(f"{err}660 acceptance claim {cid} in docs/INTENT.md has no row in the "
                       f"docs/ARCHITECTURE.md verification map — a claim no check proves is a statement")
        # a check that names a path which does not exist is a declaration pointing at nothing
        evidence_col = 4
        for ln in _seed_lines(arch):
            cells = ln.split("|")
            if len(cells) > evidence_col and _re.search(r"`[\w./-]+", cells[evidence_col]):
                for tok in _re.findall(r"`([\w./@+-]+)`", cells[evidence_col]):
                    if "." in tok and "/" in tok and not (cfg.root / tok).exists():
                        out.append(f"{err}660 docs/ARCHITECTURE.md verification map names evidence "
                                   f"`{tok}`, which does not exist — a check that cannot be read is not a check")
    return out


def cmd_seed(args) -> None:
    """Seed the project contract: scaffold it, or certify that it is complete.

    Two modes, because the two halves are different work. Without `--reviewed` this
    scaffolds: it creates the seed documents this repo's declared surfaces require and
    never overwrites an existing one, so adoption is safe on a repo with a real
    INTENT.md. With `--reviewed` it promotes the project from `scaffolded` to
    `seeded`, which is the assertion that lets the lint switch from W to E — the same
    shape `genome verify` uses for a manual, and for the same reason: a human reading
    the document is the only thing that can certify the prose means what it says.
    """
    cfg = find_cfg()
    surfaces = seed_surfaces(cfg)
    declared = [s for s in cfg.get("project", "surfaces", []) or [] if s in surfaces]
    if not declared:
        die("no [project] surfaces declared — run `genome init --surface <name>` first "
            "(a repo that declares no project contract has no seed to fill)")
    made = []
    for path in seed_required_docs(cfg, surfaces):
        p = cfg.root / path
        if p.exists():
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        body = {"docs/INTENT.md": INTENT_TPL, "docs/ARCHITECTURE.md": ARCHITECTURE_TPL}.get(path, RUNBOOK_SEED_TPL)
        p.write_text(body)
        made.append(path)
    # The runbook already exists on every scaffold, so the seed's half of it is
    # appended rather than replaced: `genome seed` must never overwrite a real
    # command table the project already wrote.
    rb = cfg.root / "docs/RUNBOOK.md"
    if rb.is_file() and "## Capabilities and tools" not in read(rb):
        with open(rb, "a") as f:
            f.write("## Capabilities and tools\n\nWhat this project provides and consumes, "
                    "and the tool that does each.\n\n## Not available here\n\n")
        made.append("docs/RUNBOOK.md (+capabilities)")
    if not args.reviewed:
        for path in made:
            print(f"  + {path}")
        print(f"seed: {len(made)} document(s) scaffolded for surfaces {', '.join(declared)}")
        print("next: replace every `<!-- seed:unfilled -->` statement, then `genome seed --reviewed`")
        return
    # Every seed finding blocks the promotion, not only the E-prefixed ones. The point
    # of `--reviewed` is that a reader confirmed the documents say what the project
    # does; a W659 "still carries the scaffold marker" means that did not happen yet,
    # and letting it through would flip the lint from W to E on a document nobody
    # filled in — the certification asserting more than the evidence supports.
    findings = lint_seed(cfg)
    if findings:
        print("cannot mark seeded — the project contract is not complete:")
        for f in findings:
            print("  " + f)
        print("\nreplace each statement, run `genome seed` to re-scaffold anything missing, "
              "then retry `genome seed --reviewed`")
        raise SystemExit(2)
    f = cfg.root / ("kb.toml" if cfg.legacy else "genome.toml")
    text = f.read_text()
    # The `state` key must be written INSIDE `[project]`, never by a bare line match:
    # `[paths] state = "docs/handoff/STATE.md"` is a different key in a different
    # section that happens to share the name, and a `(?m)^state` match reaches it
    # first. Measured: the first cut of this substituted the role path with the
    # literal string `seeded`, which silently repointed the state role and left the
    # project state unset — a config corruption every lint then reads as healthy.
    # So the write is section-scoped: split at the header, edit only its own block.
    # The section boundary must be a line that OPENS a table, not any `[`: the
    # scaffolded `[project]` block carries a comment naming a custom surface as
    # `[project.custom.<name>]`, and a "stop at the next bracket" match chopped the
    # block inside its own comment — which duplicated the section and left both state
    # keys behind.
    m = _re.search(r'(?ms)^\[project\].*?(?=^\[[A-Za-z]|\Z)', text)
    if m:
        block = m.group(0)
        if _re.search(r'(?m)^state\s*=', block):
            new_block = _re.sub(r'(?m)^state\s*=.*$', 'state = "seeded"', block, count=1)
        else:
            new_block = block.rstrip("\n") + '\nstate = "seeded"\n'
        text = text[:m.start()] + new_block + text[m.end():]
    else:
        text = text.rstrip("\n") + '\n\n[project]\nstate = "seeded"\n'
    atomic_write(f, text)
    print(f"project state: seeded ({', '.join(declared)}) — `genome lint` now enforces the contract")


