# ------------------------------------------------------- remediation classes

# WHAT A FINDING ASKS FOR, AND WHO MAY DO IT.
#
# `genome lint` is report-only: it names 67 codes and each one's remedy lives in prose
# (references/lint-rules.md). That is correct for a human reader and useless to an agent,
# which needs to know two things the prose does not state: which CLASS of action a code
# calls for, and whether the action is REVERSIBLE BY CONSTRUCTION.
#
# Those two facts decide whether an unsupervised agent may act. Class R re-derives a
# generated zone from its source, so it cannot lose information and needs no judgement.
# Class X synthesises an assertion no artefact backs — a "current state" that outranks the
# tree in a reader's trust, or a config key whose consumer is a CLI version not yet
# installed. Automating that class produces confident, well-formatted, wrong output that
# nothing detects, which is why the agent may propose it and never apply it.
#
# The table lives HERE, beside the checks that emit the codes, because the class is a
# property of the code. A copy in an agent's prompt would drift from the checks the moment
# either moved, and the drift is silent: the agent would keep acting on the old class.
#
# classes:  R re-emit   A archive   L link   T prose   H hygiene   G build   V verify   X never
# reversible: yes | report-only | no
REMEDIATION: dict[str, str] = {
    # -- R: the zone is derived from a source. Re-running the emitter cannot lose
    #    information, so an agent may always do it.
    "E006": "R",   # a generated zone was hand-edited (sha mismatch)
    "E015": "R",   # the numbered worklog's index zone is stale or absent
    "E104": "R",   # an emitted zone (records/idmap, or the outline stack) is stale
    "W007": "R",   # an archive file is missing from its INDEX / generation manifest
    "E103": "R",   # a Superseded/Retired record is still in an active dir
    "E102": "R",   # a record ID is used twice

    # -- A: archive moves a document to archive/ with an INDEX row. Nothing is deleted, so
    #    the action is reversible; the judgement is only WHICH document survives.
    "W006": "A",   # two dated plans with overlapping titles — keep one owner
    "E513": "A",   # two live entities share a key_fields tuple — keep one owner
    "W011": "A",   # a living plan keeps a section whose heading says superseded
    "W009": "A",   # a docs page reachable from neither README nor another page
    "W008": "A",   # README and a docs page answer the same question

    # -- L: a pointer is wrong. The edit is mechanical; the risk is that a rename to
    #    satisfy one code breaks every inbound link, so this class always re-lints.
    "E001": "L",   # the agent contract points at a missing file
    "E303": "L",   # a link surface cites a path that does not exist
    "E005": "L",   # the agent contract points at a tombstone
    "E019": "L",   # a tombstone points at an archived file that does not exist
    "W00A": "L",   # pointer_ignore names a path that exists: the suppression suppresses nothing
    "W00B": "L",   # pointer_ignore names a glob/file whose directory exists but matches nothing
    "W404": "L",   # `covers` matches no tracked file
    "E652": "L",   # a declared entry or manifest does not exist

    # -- T: the text does not exist yet. Additive only, and any state it asserts must cite
    #    a path. A synthesised "Resume here" that misstates the tree is the highest-risk
    #    action in the whole table, because it reads as authoritative and is checked by
    #    nothing — so W012 is NOT here, it is X.
    "W010": "T",   # a listed doc is longer than the budget with no table of contents
    "W651": "T",   # a required doc is over the line budget with no table of contents
    "W653": "T",   # a required doc is under the minimum line count
    "E653": "T",   # a required document is absent, or holds nothing beyond its heading
    "E654": "T",   # a required doc is missing a declared section

    # -- H: use the declared vocabulary, and attach the real evidence path. Bounded.
    "E002": "H",   # register status outside the declared vocabulary
    "E003": "H",   # a terminal register row without a dated evidence arrow
    "E009": "H",   # the ledger cites a missing evidence file
    "E010": "H",   # a terminal register row cites a missing evidence file
    "E013": "H",   # an ask with a bad status, or an applied-to path that is missing
    "E204": "H",   # hypothesis status outside the declared vocabulary
    "E205": "H",   # an accepted/rejected hypothesis without evidence
    "E206": "H",   # a rejected hypothesis without a re-open condition
    "W105": "H",   # a record cites an unknown ID
    "E105": "H",   # record frontmatter: ID != file name, missing field, bad Date
    "E106": "H",   # `Supersedes` names an unknown or still-active record
    "E107": "H",   # an active record is named by no governing row outside its zones
    "E301": "H",   # a file in an owner location is not listed in the ownership map
    "E304": "H",   # a code file is reachable from no live surface
    "E311": "T",   # a code unit is named by no coverage doc — cite it or exempt it with a reason
    "W013": "H",   # a ruling is not applied to any owner

    # -- G: the defect is in the repo's plumbing or in the code itself.
    "E305": "G",   # regenerable bulk / an oversized file is tracked in git
    "E316": "G",   # agent-tool residue tracked in git — untrack + ignore (or exempt)
    "E317": "X",   # binary/audit bloat tracked in git — a size judgement about what history to drop
    "E318": "G",   # runtime state (.genome/, *.pyc, *.genome-lock) tracked in git — `genome state migrate`
    "E319": "G",   # vendored CLI bytes differ from its claimed release — upgrade or declare the patch
    "E309": "G",   # a file is tracked AND ignored at the same time
    "E310": "X",   # sensitive file tracked, staged, or unignored on disk
    "E315": "X",   # compiled doc refused to inline sensitive or git-ignored file
    "E030": "G",   # polyglot code file exceeds [code_budgets] in error mode
    "W030": "G",   # polyglot code file exceeds [code_budgets] in warn mode
    "E601": "A",   # classified doc sits outside its declared allowed_dirs
    "E602": "H",   # classified doc is missing required frontmatter fields
    "E603": "T",   # doc exceeds typology max_chars budget (error)
    "W603": "T",   # doc exceeds typology max_chars budget (warn)
    "W604": "A",   # directory exceeds typology max_flat_files
    "W605": "A",   # ephemeral doc past grace/TTL ready for `genome archive`
    "W606": "A",   # multiple competing state docs
    "E607": "H",   # [typology] profile name unknown — fell back to minimal; fix the spelling
    "W607": "T",   # typology enabled with no declared profile — name it explicitly
    "E306": "G",   # a layout rule: root placement, suffix, required dir file, stale term
    "E307": "G",   # a tracked symlink points out of the repo
    "E308": "G",   # a directory whose NAME is illegal, or collides after normalisation
    "E312": "G",   # a doc-claims script reports DRIFT — run/fix the declared script
    "E313": "G",   # a library-pages script reports a contract break — run/fix it
    "E314": "G",   # a gates-present script reports a lost check — restore the marker
    "E211": "G",   # a declared [hooks.<cmd>] corpus resolves to nothing — fix the declaration
    "E212": "G",   # a [rules.<id>] artefact refusal fired — satisfy the declared rule
    "E213": "G",   # a declared [rules.<id>] can never fire — fix `when`/`scope`
    "E214": "G",   # the alternation gate refused: an open cycle's synthesis is unintegrated
    "E658": "G",   # an install script is not executable
    "W655": "G",   # an install script names no verification step
    "E022": "G",   # a runtime database is tracked in git
    "W015": "A",   # a flat directory with no index
    "W016": "A",   # two living docs answer the same question
    "W017": "G",   # a script or a top-level directory no role points at
    "W018": "G",   # a workflow auto-fires on push/PR/schedule — metered minutes
    "E651": "G",   # a declared build/test/typecheck/lint phase failed
    "W654": "G",   # an advisory fmt/doc phase failed
    "E655": "G",   # a declared directory does not exist
    "E656": "G",   # a declared directory exists and is empty
    "E657": "G",   # a declared or inferred install script does not exist
    "W402": "G",   # `covers` without `verified`

    # -- V: re-review is the control. Passing `verify --reviewed` on an agent's own
    #    authority would make the control decorative, so these stay read-only.
    "W401": "V",   # a manual's covered paths changed after its verified sha
    "E401": "V",   # the same, as an error
    "W403": "V",   # the `verified` sha is not in this repo's history

    # -- X: never automatic. Each is one of: an assertion only a human can make (W014,
    #    W012), a config deletion whose consumer may be a future CLI (E017), an authoring
    #    task with no single owner (W000), a size judgement about what history to drop
    #    (E016), a repo-wide migration (E018, W507), an authority call about which document
    #    owns a question (W506), or FROZEN evidence whose mutation IS the finding and must
    #    never be auto-reverted (E203). E304 is H, not X: unreachable code is usually an
    #    oversight, and the agent may report it — the earlier text here named E304 as an X
    #    case, which the table never produced.
    "W014": "X",   # an operator question has been open longer than the budget
    "W012": "X",   # a living plan has no "Resume here" section
    "E017": "X",   # genome.toml has a key this CLI does not read
    "W000": "X",   # there is no agent contract
    "E016": "X",   # an entry surface exceeds its byte budget
    "E203": "X",   # a frozen pre-registration's spec changed

    # -- the 25 codes that had NO row, so every one of them silently defaulted to X.
    #    The default is the right safe direction for a code nobody has classified, but it
    #    was load-bearing for a quarter of the catalogue: an agent was forbidden from
    #    creating a document declared by [project] surfaces (W659) while permitted to create
    #    one declared by [docs] (E653), decided by an omission rather than a judgement. Each
    #    row below is classified by what its own lint message says the remedy is.
    #
    # A declared project-contract document is the SAME shape as a [docs] required one, so
    # it is T: additive, and any state it asserts must cite a path.
    "E659": "T",   # a declared project-contract doc is absent (surfaces)
    "E660": "T",   # a declared project-contract doc holds nothing beyond its heading
    "W659": "T",   # a required doc for a declared surface is absent
    "W660": "T",   # the E660 shape on a project that has not reviewed its seed yet
    # A `[kinds]` schema defect is plumbing: E501 alone leaves graph/show/card/impact/place
    # unable to run at all, so it is the most mechanical G in the catalogue.
    "E501": "G",   # a declared kind breaks its schema
    "E502": "G",   # the same, another kind edge
    "E503": "G",
    "E504": "G",
    "E505": "G",
    "E506": "G",
    "E507": "G",
    "E508": "G",
    "E509": "G",
    "E510": "G",   # an edge to a tainted target
    "E511": "G",   # a required relation is missing
    "W501": "G",   # a declared kind's schema is not wired
    "W509": "R",   # a generated zone no declared view writes: `genome emit` drops it (a hand-written one is reported, never deleted)
    # T: the text does not exist yet — an agent can write the prediction or the test.
    "W511": "X",   # transitive taint: the hop order is a reviewed decision, never automatic
    "W512": "T",   # a hypothesis past `proposed` without a prediction or a test
    # V: the reviewer's own judgement is the control, so an agent may prepare but not pass it.
    "W502": "V",
    # H: vocabulary and evidence hygiene — the declared status word, the real evidence path.
    "E004": "H",   # a plan/audit file without a date stamp
    "E101": "H",   # a record without a title
    "W106": "H",   # a live file cites a record retired with no successor
    "W201": "H",   # a research section has a figure but no evidence class
    "W202": "T",   # a normative surface quotes declared banned vocabulary — rewrite or exempt
    "W203": "T",   # alternation cycles are open — write INTEGRATION.md or settle the round
    # G: the fix is a tool invocation or a renumbering, not a judgement.
    "E008": "G",   # an in-progress board row without a well-formed claim
    "E014": "G",   # two worklog files share a number — rename one
    # X, stated EXPLICITLY so the default is not carrying them. Each prescribes a repo-wide
    # migration the agent must not run unsupervised.
    "E018": "X",   # schema_version is behind: `genome migrate` rewrites the whole repo
    "W506": "X",   # two dated plans overlap: choosing the survivor is an authority call
    "W507": "X",   # a [paths] key is retired: `genome migrate` removes it
    "E202": "X",   # a quarantined figure appears on a research surface
}

# Codes an agent may act on without a human. Everything absent from REMEDIATION is X by
# construction, so a NEW code defaults to "propose only" until someone classifies it. That
# is the safe direction: a newly added check cannot silently acquire write authority.
AGENT_MAY_ACT = {"R", "A", "L", "T", "H", "G"}

# What each class means for a reader of `remediate --json`. One line, because the consumer
# is an agent deciding whether to act.
CLASS_MEANING: dict[str, str] = {
    "R": "re-derive the zone from its source; idempotent, loses nothing",
    "A": "archive the document; nothing is deleted, so it is reversible",
    "L": "repair the pointer; re-lint afterwards because a rename breaks inbound links",
    "T": "add the missing text; additive only, and cite the evidence path",
    "H": "use the declared vocabulary and attach the real evidence path",
    "G": "fix the plumbing or the code the phase ran",
    "V": "re-review, then run `genome verify <doc> --reviewed`; never on an agent's word",
    "X": "propose only; the action creates an assertion no artefact backs",
}


def classify(code: str) -> str:
    """The class for a code. Unknown codes are X — propose only.

    Defaulting to X is deliberate. A check added without a classification must not be able
    to acquire write authority by being forgotten here; the worst it can do is ask.
    """
    return REMEDIATION.get(code, "X")


def cmd_remediate(args) -> None:
    """JOIN live lint findings to the class table and print the plan.

    Read-only. It never acts, and it cannot: the plan is derived from the same findings
    `lint` reports, and every command it names is one the operator or an agent chooses to
    run. The value is that the CLASS and the REVERSIBILITY become machine-readable at the
    point they are defined, so an agent does not carry a 67-row table in its prompt that
    drifts from the checks that emit the codes.

    --json emits one document, grouped by class, in the order an agent should attempt them:
    R before A before L, because re-emitting can clear a finding that would otherwise be
    misdiagnosed as a broken pointer.
    """
    cfg = find_cfg()
    found = run_lint(cfg)
    rows = []
    for f in sorted(found):
        code = f[:4]
        if not code or code[0] not in "EW":
            continue
        rows.append({"code": code, "class": classify(code), "text": f[5:],
                     "agent_may_act": classify(code) in AGENT_MAY_ACT})
    # --agent-only drops what an agent may NOT act on, and says what it dropped. The CLI
    # itself never refuses on AGENT_MAY_ACT — it is a rendering flag, not a guard — so an
    # agent reading the plan had to interpret the gate itself. Filtering here gives the CLI
    # and the plugin ONE definition of "may act" instead of two that can drift.
    if getattr(args, "agent_only", False):
        withheld = [r for r in rows if not r["agent_may_act"]]
        rows = [r for r in rows if r["agent_may_act"]]
        counts = {}
        for r in rows:
            counts[r["class"]] = counts.get(r["class"], 0) + 1
    else:
        withheld = []
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["class"]] = counts.get(r["class"], 0) + 1
    if args.json:
        print(json.dumps({
            "classes": CLASS_MEANING,
            "counts": counts,
            "findings": rows,
            "total": len(rows),
            "withheld": withheld,
            "agent_only": bool(getattr(args, "agent_only", False)),
        }))
        return
    if not rows:
        print("remediate: nothing to plan — lint is clean"
              + (f" ({len(withheld)} finding(s) withheld as propose-only)" if withheld else ""))
        return
    for cls in ("R", "A", "L", "T", "H", "G", "V", "X"):
        group = [r for r in rows if r["class"] == cls]
        if not group:
            continue
        gate = "agent may act" if cls in AGENT_MAY_ACT else "PROPOSE ONLY"
        print(f"\n{cls}  ({len(group)})  {CLASS_MEANING[cls]}  [{gate}]")
        for r in group:
            print(f"  {r['code']} {r['text']}")
    if withheld:
        print(f"\nwithheld: {len(withheld)} finding(s) — propose only, an action here asserts "
              f"something no artefact backs")
        for r in withheld:
            print(f"  [{r['class']}] {r['code']} {CLASS_MEANING[r['class']]}")
    print(f"\nremediate: {len(rows)} finding(s) across {len(counts)} class(es)")