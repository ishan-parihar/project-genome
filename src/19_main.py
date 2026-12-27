# ---------------------------------------------------------------- main
#
# ---- kernel v2 spine (SA4 WP-1) ----
#
# `V2_HANDLERS` itself lives in 01_constants.py: the build concatenates src/ in
# name order, so an 18i-18p WP module executes BEFORE this file and can only
# populate a dict that already exists. Each WP ends with
# `V2_HANDLERS["<verb>"] = cmd_<verb>`; `_v2_fn` resolves at call time, so a verb
# whose WP has not landed dies honestly instead of raising NameError.
def _v2_fn(name: str):
    def _run(args) -> None:
        fn = V2_HANDLERS.get(name)
        if fn is None:
            die(f"`genome {name}` is registered by the kernel-v2 spine but its module "
                f"is not in this build (V2_HANDLERS[{name!r}] unset)", ERR)
        fn(args)
    return _run


# `run_lint` (09_lint_checks.py) dispatches CHECKS[mod] for every enabled module.
# The v2 modules are presence-gated, so a repo carrying e.g. `[contract]` reaches
# that loop the moment the section exists — before WP-2..5's real emitters land.
# The no-op keeps `lint` and `lint --only <mod>` resolving; each WP overwrites its
# entry with the real check (`CHECKS["contract"] = ...` beats setdefault).
for _v2_mod in ("contract", "structure", "admit", "memory", "domains"):
    CHECKS.setdefault(_v2_mod, lambda cfg: [])


# `genome admin <area>` is a pure alias layer (SA4 §8.2): every area maps 1:1 to
# a bare v1 command that keeps working unchanged. Dispatch rewrites argv and lets
# the real parser handle it — identical flags, identical --json contract, and no
# duplicated argument surface that could drift from the command it aliases.
_ADMIN_AREAS = (
    "installs", "upgrade", "migrate", "state", "repo-id",
    "card", "federate", "resolve", "fleet", "kb",
    "hooks", "guard", "mcp", "serve",
    "layout", "learn-queue", "skill-link",
    "wf", "claim", "unclaim", "claim-register", "done", "post", "feed", "label",
    "blueprint", "index",
)

_ADMIN_AREA_GROUPS = (
    ("estate", ("installs", "upgrade", "migrate", "state", "repo-id")),
    ("federation", ("card", "federate", "resolve", "fleet", "kb")),
    ("runtime", ("hooks", "guard", "mcp", "serve")),
    ("surfaces", ("layout", "learn-queue", "skill-link")),
    ("agents", ("wf", "claim", "unclaim", "claim-register", "done", "post", "feed", "label")),
    ("misc", ("blueprint", "index")),
)


def _admin_list() -> None:
    print("genome admin — machine surfaces, grouped; each alias runs the bare command unchanged:")
    for label, areas in _ADMIN_AREA_GROUPS:
        print(f"  {label:11} {' '.join(areas)}")


def main() -> None:
    # `admin` intercepts before argparse: `genome admin <area> ...` rewrites to
    # `genome <area> ...` so the alias inherits the real parser's flags, help and
    # --json failure contract exactly. Bare `admin` (or -h/--help) prints the area
    # list; an unknown area dies like any other bad argument.
    argv = sys.argv[1:]
    if argv[:1] == ["admin"]:
        if len(argv) == 1 or argv[1] in ("-h", "--help"):
            _admin_list()
            return
        if argv[1] not in _ADMIN_AREAS:
            die(f"unknown admin area `{argv[1]}` — `genome admin` lists the areas", ERR)
        sys.argv = [sys.argv[0], argv[1], *argv[2:]]
    p = argparse.ArgumentParser(prog="genome", description=__doc__.splitlines()[0])
    p.add_argument("--version", action="version", version=f"genome {VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, *aliases):
        s = sub.add_parser(name, help=help_, aliases=list(aliases))
        s.set_defaults(fn=fn, json=False)
        if name in JSON_CMDS:
            s.add_argument("--json", action="store_true", help="machine-readable output (one JSON document)")
        return s

    s = add("init", cmd_init, "scaffold the genome (never overwrites)")
    s.add_argument("--profile", choices=PROFILES)
    s.add_argument("--modules", help="comma list, e.g. records,research")
    s.add_argument("--surface", action="append", metavar="NAME",
                   help="declare an observable surface (library, cli, service, web, agent, data, ops, knowledge, "
                        "or a custom `[project] custom.<name>`); repeatable or comma list")
    s.add_argument("--blueprint", action="append", metavar="NAME|FILE", help="apply a blueprint (kinds, views, playbook, routes, seed); repeatable or comma list; works on an existing genome")
    s.add_argument("--v2", action="store_true",
                   help="also scaffold the five kernel-v2 opt-in tables "
                        "([contract] [structure] [admit] [memory] [domains]); never overwrites an existing section")
    s.add_argument("--force", action="store_true")
    add("modules", cmd_modules, "show which modules are on")
    s = add("lint", cmd_lint, "check every enabled module (exit 2 on error)")
    # These four belong to LINT. They were declared after a `remediate` registration that
    # discarded its return value, so they landed on THIS parser by accident and `remediate`
    # had none of them. Fixing the binding moved them to remediate, where they are also
    # meaningful — and left `cmd_lint` reading an `args.only` that no longer existed. Both
    # commands need their own; sharing them through a leaked binding is the defect.
    s.add_argument("--advisory", action="store_true")
    s.add_argument("--only", choices=MODULES)
    s.add_argument("--code", nargs="+", help="only these codes, e.g. E303 W007")
    s.add_argument("--all", action="store_true", help="print every finding (default: 5 per code)")
    s.add_argument("--fast", action="store_true", dest="fast",
                   help="skip the [app] toolchain phases (build/test of the app itself) — "
                        "`wake` reads their cached verdict, so this is the check that does not pay for them")
    s.add_argument("--format", choices=("text", "json"), default=None,
                   help="output form; `json` is exactly `--json` (added for consumers that "
                        "read a format flag rather than a boolean)")
    # The remediation plan. Read-only: it joins live findings to the class table in
    # 09c_remediation.py and prints what each finding asks for and who may do it.
    # `add` RETURNS the new subparser, so it must be bound to `s` before any
    # `s.add_argument`. Calling `add(...)` and discarding the result leaves `s` pointing at
    # the PREVIOUS subcommand, so the arguments land on the wrong parser and the new flag is
    # silently absent from the CLI while present in the source.
    s = add("remediate", cmd_remediate,
            "classify each lint finding into a remediation class (read-only)")
    # --agent-only drops every finding whose class is not in AGENT_MAY_ACT, and prints what
    # it dropped. It is a FILTER, not a permission check: `genome` never refuses on
    # AGENT_MAY_ACT, it renders it. The filter gives the CLI and the plugin's
    # `genome_check plan:true` one definition of "may act" instead of two that can drift.
    s.add_argument("--agent-only", action="store_true",
                   help="only the classes an agent may act on; prints what it withheld")
    s = add("seed", cmd_seed, "scaffold or certify the project contract (intent, architecture, capabilities)")
    s.add_argument("--reviewed", action="store_true",
                   help="mark `[project] state = \"seeded\"` once the documents carry project-specific content")
    s = add("doctor", cmd_doctor, "staleness, append-only violations, unapplied rulings, running-job edits")
    s.add_argument("--strict", action="store_true",
                   help="exit ERR when any finding is reported (a gate built on doctor can fail)")
    add("emit", cmd_emit, "regenerate every genome zone (records, ID map, worklog index, outline); close does this too")
    add("outline", cmd_outline, "emit the stack outline zone (derived facts; the prose is docs/OUTLINE.md)")
    add("outline-check", cmd_outline_check, "exit 2 when the stack outline zone is stale (a gate)")
    s = add("wake", cmd_wake, "one-call orientation: state, resume, asks, jobs, inbox, health")
    s.add_argument("--write", action="store_true", help="regenerate the handoff zone (was `handoff --write`)")
    s.add_argument("--intent", help="kernel v2 (WP-4): frame the wake for a task — "
                                    "grounds the memory card and narrows the brief; ignored by v1")
    s.add_argument("--paths", help="kernel v2 (WP-4): comma-separated paths the intent touches")
    s.add_argument("--full", action="store_true", help="do not cap the worklog dump (capped to 200 chars/line otherwise)")
    s.add_argument("--compact", action="store_true",
                   help="dense key=value lines instead of the sectioned text form")
    s = add("context", cmd_context, "the packed sections for one job, bounded by bytes")
    s.add_argument("query", nargs="*")
    s.add_argument("--path", help="a file or section range to pack instead of a question")
    s.add_argument("--budget", type=int, default=None, help="bytes of body text to print (a section is all or nothing; default core.context_bytes, else 6000)")
    s.add_argument("--k", type=int, default=6)
    s.add_argument("--for", dest="for_name", help="reweight these core.context_for_<name> surfaces first")
    s.add_argument("--index", action="store_true", help="pack from BM25 in .genome/index.db instead of the in-memory rank")
    s.add_argument("--include-archive", action="store_true", help="include archived docs (excluded from hot context by default)")
    s.add_argument("--show", type=int, nargs="?", const=60, default=0, help="print the best section (N lines)")
    s = add("ask", cmd_ask, "question → the owning sections (path:lines)")
    s.add_argument("question", nargs="+")
    s.add_argument("--k", type=int, default=6)
    s.add_argument("--all", action="store_true", help="search the cards of every federated repo (repo:<name>#<class> pointers)")
    s.add_argument("--index", action="store_true", help="rank with BM25 from .genome/index.db (also searches entities)")
    s.add_argument("--include-archive", action="store_true", help="include archived docs (excluded from hot context by default)")
    s.add_argument("--show", type=int, nargs="?", const=60, default=0, help="print the best section (N lines)")
    s = add("new", cmd_new, "create an entity of a declared kind")
    s.add_argument("kind", nargs="?"); s.add_argument("--title"); s.add_argument("--set", action="append", metavar="FIELD=VALUE")
    s.add_argument("--link", action="append", metavar="REL=ID", help="an edge set at creation (repeatable; REL=A,B for several)")
    s.add_argument("--batch", metavar="FILE|-", help='JSON lines, e.g. {"kind":"claim","title":"t","set":{"quote":"q"},"link":{"cites":"@2","subject":"CO-1,CO-2"}}; @N = line N of the input (forward or back); all or nothing')
    s.add_argument("--body"); s.add_argument("--agent")
    s = add("move", cmd_move, "move an entity to a state (transitions, evidence and human-only enforced)")
    s.add_argument("id", help="an id, or several comma-separated (all checked before any moves)")
    s.add_argument("state"); s.add_argument("--evidence", help="existing path | entity id | commit:<sha> | URL"); s.add_argument("--agent")
    s.add_argument("--human", metavar="NAME", help="sign-off by a person (required for human-only states)")
    s = add("set", cmd_set, "update an entity's fields: set <id> --set field=value (types enforced)")
    s.add_argument("id"); s.add_argument("--set", action="append", metavar="FIELD=VALUE"); s.add_argument("--agent")
    s = add("link", cmd_link, "add a typed relation: link <a> <relation> <b>")
    s.add_argument("a"); s.add_argument("rel"); s.add_argument("b")
    s.add_argument("--replace", action="store_true",
                   help="re-point a saturated relation: the old target is unlinked in the same guarded step "
                        "(a claim whose `cites` was wrong can then be corrected from the CLI, not by hand)")
    s = add("unlink", lambda a: cmd_link(a, True), "remove a typed relation")
    s.add_argument("a"); s.add_argument("rel"); s.add_argument("b")
    s = add("show", cmd_show, "entities: fields, relations both ways, recent history (show A,B,C reads several in one call)")
    s.add_argument("id")
    add("kinds", cmd_kinds, "the declared kinds and their record counts, from the tool's own loader")
    s = add("overview", cmd_overview,
            "a derived digest of every record: one line each, grouped by section (nothing committed)")
    s.add_argument("--json", action="store_true")
    s = add("find", cmd_find, "entities of a kind: find <kind> [--state S] [--where 'field op value']")
    s.add_argument("kind"); s.add_argument("--state"); s.add_argument("--where", action="append")
    s.add_argument("--limit", type=int, default=50)
    s = add("view", cmd_view, "print a saved view ([views.<name>] in genome.toml)")
    s.add_argument("name")
    s = add("impact", cmd_impact, "preview what moving <id> to a state would flag (E510), hop by hop, with the commands that follow")
    s.add_argument("id"); s.add_argument("--to", help="the state it would enter (default: the one state its pointers treat as taint)")
    s = add("graph", cmd_graph, "typed-edge queries: neighbors | path | hubs | cycles | bridges | gaps")
    s.add_argument("query"); s.add_argument("a", nargs="?"); s.add_argument("b", nargs="?")
    s.add_argument("--depth", type=int, default=2); s.add_argument("--top", type=int, default=10)
    s.add_argument("--kind", help="project onto one kind: K nodes linked directly or through one non-K node")
    s.add_argument("--across", metavar="REL|FIELD", help="namespace nodes by a relation's target or a field; keep only what crosses namespaces")
    s.add_argument("--max-degree", type=int, default=0, metavar="N", help="gaps: drop via-nodes whose degree exceeds N (hub suppression)")
    s.add_argument("--signed", action="store_true", help="gaps: drop a via-node whose two claim polarities oppose (inhibitor vs activator)")
    s.add_argument("--exclude-ontology", action="store_true", help="gaps: drop taxonomy-only nodes (concepts whose only claim edges are is_a/part_of) as via-nodes")
    s = add("blueprint", cmd_blueprint, "blueprints: list | show NAME | new NAME [--from BASE] | check [NAME|FILE]")
    s.add_argument("bp_cmd", choices=["list", "show", "new", "check"]); s.add_argument("name", nargs="?")
    s.add_argument("--from", dest="base", metavar="BASE", help="new: extend this blueprint")
    s.add_argument("--toml", action="store_true", help="show: the raw file"); s.add_argument("--playbook", action="store_true", help="show: the loop only")
    s.add_argument("--keep", action="store_true", help="check: keep the scratch genome")
    s.add_argument("--fast", action="store_true", help="check: declaration + smoke only; skip the per-state walk and taint probes")
    s = add("place", cmd_place, "where does this text land: candidate kinds, nearest entities, proposed edges")
    # `text` is OPTIONAL because `--file` is a whole other question asked through the same
    # command: `genome place --file plan` has no prose to place, and requiring it would force
    # a dummy argument.
    s.add_argument("text", nargs="*"); s.add_argument("--k", type=int, default=8)
    # `place --file` answers a different question from `place "<text>"`: it names the
    # canonical FILE for a thing, consulting the directory policy the repo declared.
    # The two share a command because someone asking "where does this go" should not
    # have to guess which verb to use; `--file` picks the branch, it does not add one.
    s.add_argument("--file", metavar="NAME",
                   help="name a FILE: the canonical directory for this name or kind, its naming "
                        "pattern, and a near-duplicate warning — e.g. `genome place --file plan")
    s = add("atlas", cmd_atlas, "the directory map: role, live files, entrypoints and owner per directory")
    s.add_argument("--path", default="", help="start at this sub-path (default: the repo root)")
    s.add_argument("--depth", type=int, default=2, help="how many directory levels to print (default: 2)")
    s = add("index", cmd_index, "build or refresh the search/graph cache (.genome/index.db)")
    s.add_argument("--rebuild", action="store_true")
    s.add_argument("--incremental", action="store_true",
                   help="refresh only changed files (the default; accepted so hooks can say what they mean)")
    s = add("guard", cmd_guard,
            "PreToolUse decision pipeline: reads one tool-call JSON on stdin, prints ALLOW|WARN|REDIRECT|DENY|SEAL (never fails)")
    s.add_argument("guard_cmd", nargs="?", choices=["install"],
                   help="install: emit/merge the host hook adapter (dry-run unless --apply)")
    s.add_argument("--host", choices=["claude-code", "codex", "cursor", "opencode", "pi"],
                   help="install: which host's hook surface to adapt")
    s.add_argument("--apply", action="store_true",
                   help="install: write the adapter (default: print the plan only)")
    s.add_argument("--enforce", action="store_true",
                   help="exit 2 on catastrophic writes only: SEAL, DENY E318/E034, or "
                        "DENY E031/E032/E033 under [layout] mode=\"deny\" (default: never exits non-zero)")
    s = add("layout", cmd_layout,
            "[layout] topology guardrails: allow <path> --kind --reason | list | check")
    ls = s.add_subparsers(dest="layout_cmd", required=True)
    la = ls.add_parser("allow", help="declare one path as allowed under [layout]")
    la.add_argument("path", help="repo-relative path the verdict exempts")
    la.add_argument("--kind", required=True, choices=["crate", "module", "component", "dir"],
                    help="what the allowed thing IS — the reason is the audit trail")
    la.add_argument("--reason", required=True,
                    help="why this path is allowed (1..200 chars; becomes the audit record)")
    la.add_argument("--dry-run", action="store_true",
                    help="show the [layout] edit without writing genome.toml")
    la.add_argument("--json", action="store_true")
    ll = ls.add_parser("list", help="the [layout] allow-list")
    ll.add_argument("--json", action="store_true")
    lc = ls.add_parser("check", help="lint the repo topology against [layout] (E031-E035, W031)")
    lc.add_argument("--json", action="store_true")
    s = add("skill-link", cmd_skill_link,
            "append a hash-chained skill-link anchor to docs/skills/LEDGER.jsonl")
    s.add_argument("--commits", help="record the commit range this link covers")
    s.add_argument("--skill", help="skill id the link is for")
    s.add_argument("--new", action="store_true", help="mark the link as a new skill")
    s.add_argument("--dir", help="skill directory the link covers")
    s.add_argument("--summary", help="one-line summary of the linked work")
    s.add_argument("--no-skill-reason",
                   help="record a kind:chore row instead — 'these commits needed no "
                        "skill' with a mandatory non-empty reason")
    s.add_argument("--json", action="store_true")
    s = add("learn-queue", cmd_learn_queue,
            "skill learn-queue: submit | list | validate | approve | reject | prune | tiers | receipts")
    lq = s.add_subparsers(dest="lq_cmd", required=True)
    q = lq.add_parser("submit", help="submit a proposal (flags, --file JSON, or JSON on stdin)")
    q.add_argument("--file", metavar="PATH|-", help="proposal JSON file (`-` = stdin)")
    q.add_argument("--kind", choices=["lesson", "failure", "skill", "fix", "lint_rule",
                                      "prose", "rule", "dont_do"])
    q.add_argument("--title"); q.add_argument("--desc")
    q.add_argument("--body"); q.add_argument("--body-file", metavar="PATH|-",
                                             help="proposal body from a file (`-` = stdin)")
    q.add_argument("--body-stdin", action="store_true", help="read the body from stdin")
    q.add_argument("--scope", choices=["repo", "global"])
    q.add_argument("--applicability", choices=["repo", "global", "conditional"])
    q.add_argument("--condition")
    q.add_argument("--evidence", action="append", help="existing repo path (repeatable)")
    q.add_argument("--evidence-exempt", help="why no evidence path is needed (audited)")
    q.add_argument("--evidence-session", action="append", dest="evidence_session",
                   help="session id that produced the evidence (repeatable; >=2 required to approve)")
    q.add_argument("--submitted-by", help="harness/agent name recorded on the row")
    q.add_argument("--trigger"); q.add_argument("--error"); q.add_argument("--consequence")
    q.add_argument("--defense"); q.add_argument("--reason")
    q.add_argument("--slug"); q.add_argument("--name")
    q.add_argument("--json", action="store_true")
    q = lq.add_parser("list", help="queued proposals (default: pending)")
    q.add_argument("--status", choices=["pending", "approved", "rejected", "stale",
                                        "archived", "all"], default="pending")
    q.add_argument("--kind", help="filter by kind (`dont_do` reads the ledger store)")
    q.add_argument("--json", action="store_true")
    q = lq.add_parser("validate", help="re-run static validation on one id or all pending")
    q.add_argument("id", nargs="?", help="proposal id, or `all`")
    q.add_argument("--json", action="store_true")
    q = lq.add_parser("approve", help="approve a pending proposal (validate -> snapshot -> apply -> receipt)")
    q.add_argument("id")
    q.add_argument("--scope", choices=["repo", "global"], help="override the proposal scope")
    q.add_argument("--force-single", action="store_true", dest="force_single",
                   help="approve single-session evidence anyway (human override)")
    q.add_argument("--force-injection", action="store_true", dest="force_injection",
                   help="approve an injection_risk-flagged skill proposal anyway "
                        "(explicit human override; recorded in the receipt)")
    q.add_argument("--dry-run", action="store_true", dest="dry_run",
                   help="run every gate, write nothing")
    q.add_argument("--json", action="store_true")
    q = lq.add_parser("reject", help="reject a pending proposal (--reason required; writes a dont_do row)")
    q.add_argument("id"); q.add_argument("--reason", required=True)
    q.add_argument("--json", action="store_true")
    q = lq.add_parser("prune", help="lifecycle transitions: stale -> archive (never deletes; ledger rows kept)")
    q.add_argument("--older-than", type=int, dest="older_than", metavar="DAYS",
                   help="rejected proposals older than this archive (default: [skills] stale_after_days)")
    q.add_argument("--apply", action="store_true", help="execute (default: dry-run report)")
    q.add_argument("--dry-run", action="store_true", dest="dry_run", help="explicit dry-run (the default)")
    q.add_argument("--json", action="store_true")
    q = lq.add_parser("tiers", help="generate ~/.agents/skills/skill-management/tiers.toml (dry-run unless --write)")
    q.add_argument("--write", action="store_true", help="atomically write tiers.toml")
    q.add_argument("--lock", action="append", metavar="NAME",
                   help="add a skill name to the locked set (repeatable)")
    q.add_argument("--json", action="store_true")
    q = lq.add_parser("receipts", help="hash-chained approval receipts from the ledger")
    q.add_argument("--id", help="filter by proposal id")
    q.add_argument("--verify", action="store_true", help="re-walk the hash chain")
    q.add_argument("--json", action="store_true")
    add("mcp", cmd_mcp,
        "newline-delimited JSON-RPC stdio server: 11 read-only genome tools for MCP hosts")
    add("serve", cmd_serve,
        "loopback-only read daemon: /health + /mcp JSON-RPC + /events watch feed (127.0.0.1)")
    s = add("hooks", cmd_hooks,
            "git hooks: install post-commit/post-checkout index refresh (dry-run unless --apply)")
    s.add_argument("hooks_cmd", nargs="?", choices=["install"])
    s.add_argument("--apply", action="store_true",
                   help="install: write .git/hooks (default: print the plan only)")
    s = add("card", cmd_card, "write this repo's card (a small summary) to the cards cache")
    s.add_argument("--stdout", action="store_true"); s.add_argument("--out")
    add("federate", cmd_federate, "meta root: build every member repo's card into the cache (reads trees, writes none)")
    s = add("resolve", cmd_resolve, "repo:<name>#<class> → the file in that repo")
    s.add_argument("pointer")
    s.add_argument("--root", help="which member, when several share the name `repo:<name>`")
    s = add("verify", cmd_verify, "record that a manual was reviewed against the code it covers (sets `verified`)")
    s.add_argument("doc"); s.add_argument("--reviewed", action="store_true"); s.add_argument("--sha"); s.add_argument("--covers")
    s.add_argument("--reviewer", help="kernel v2 (WP-2): reviewer identity recorded on the receipt")
    s = add("upgrade", cmd_upgrade, "compare this repo's CLI with the skill's copy; --apply swaps it in")
    s.add_argument("--apply", action="store_true"); s.add_argument("--accept-patch-loss", action="store_true")
    add("migrate", cmd_migrate, "bring genome.toml to this CLI's schema_version")
    s = add("state", cmd_state, "runtime state: `migrate` untracks .genome/ files, ignores them, moves the health cache out of the repo")
    s.add_argument("state_cmd", choices=["migrate"])
    add("repo-id", cmd_repo_id, "this repo's canonical id: [federation] repo_id → origin owner/repo → basename/kb-<slug>")
    s = add("close", cmd_close, "iteration close: emit, lint, secrets, gate, named paths")
    s.add_argument("--no-gate", action="store_true")
    s.add_argument("--allow-unapplied", action="store_true", dest="allow_unapplied",
                   help="close over a `W013` ruling that is logged but not applied to an owner")
    s.add_argument("--allow-unacked", action="store_true", dest="allow_unacked",
                   help="kernel v2: close over an unacked protected diff on purpose "
                        "([contract] mode=enforce only; prints the finding as an advisory)")
    s = add("handoff", cmd_handoff, "alias of `wake --write`: the state snapshot from git + register + worklog")
    s.add_argument("--write", action="store_true")
    s = add("status", cmd_status, "supervised register transition")
    s.add_argument("id"); s.add_argument("status")
    s.add_argument("--evidence"); s.add_argument("--note"); s.add_argument("--agent")
    s = add("plan", lambda a: cmd_plan(a, "plans"), "mint a dated plan")
    s.add_argument("title")
    # M017's escape hatch. The reason is printed, not stored: a forced mint is a real
    # decision and belongs in the transcript where the operator can see it was made, not
    # only in an exit code nobody re-reads.
    s.add_argument("--force", action="store_true",
                   help="mint despite dated files with no transients row (M017)")
    s.add_argument("--reason", default=None,
                   help="with --force: why this mint is urgent. Printed, so it lands in the transcript")
    s = add("audit", lambda a: cmd_plan(a, "audits"), "mint a dated audit")
    s.add_argument("title")
    s.add_argument("--force", action="store_true",
                   help="mint despite dated files with no transients row (M017)")
    s.add_argument("--reason", default=None,
                   help="with --force: why this mint is urgent. Printed, so it lands in the transcript")
    s = add("archive", cmd_typology_archive, "archive a doc (manual with path --reason), auto-archive expired ephemerals (--apply/--dry-run), or --rollback")
    s.add_argument("path", nargs="?"); s.add_argument("--reason")
    s.add_argument("--section"); s.add_argument("--generation"); s.add_argument("--by")
    s.add_argument("--apply", action="store_true", help="auto-archive eligible expired ephemerals with 0 live inbound links")
    s.add_argument("--dry-run", action="store_true", dest="dry_run", help="preview auto-archive without moving files")
    s.add_argument("--rollback", metavar="MOVE_ID|last", help="restore an archived or categorized move verbatim (SHA-256 verified)")
    s.add_argument("--json", action="store_true", help="machine-readable output (one JSON document)")
    s = add("compile", cmd_compile, "deterministically update <!-- genome:begin/end --> blocks (typology/structure/state/archive)")
    s.add_argument("--check", action="store_true", help="exit non-zero if compiled outputs drift from disk")
    s.add_argument("--dry-run", action="store_true", dest="dry_run", help="report changes without writing files")
    s = add("categorize", cmd_categorize, "group flat directories exceeding max_flat_files into YYYY-MM/ or topic/ buckets + INDEX.md")
    s.add_argument("--dir", help="explicit directory to categorize (repo-relative)")
    s.add_argument("--apply", action="store_true", help="execute non-referenced moves (default: dry-run)")
    s.add_argument("--dry-run", action="store_true", dest="dry_run", help="preview moves without modifying files")
    s = add("budgets", cmd_budgets, "polyglot source-file line/char/symbol budget report ([code_budgets])")
    s.add_argument("--all", action="store_true", help="print every monolith finding")
    s = add("log", cmd_log, "worklog: append an entry (file form) or create the next numbered file")
    s.add_argument("entry"); s.add_argument("--body"); s.add_argument("--agent")
    s.add_argument("--body-file", help="the entry body from a markdown file (`-` = stdin)")
    s = add("q", cmd_q, "operator questions: add | rule | apply | withdraw | list")
    s.add_argument("q_cmd", choices=["add", "rule", "apply", "withdraw", "list"])
    s.add_argument("id", nargs="?"); s.add_argument("text", nargs="*")
    s.add_argument("--applied", nargs="+"); s.add_argument("--open", action="store_true")

    s = add("rec", cmd_rec, "records: recon | new | amend | supersede | merge | retire | list | show | emit")
    rs = s.add_subparsers(dest="rec_cmd", required=True)
    r = rs.add_parser("recon"); r.add_argument("keywords", nargs="+")
    r = rs.add_parser("new"); r.add_argument("kind", choices=["ad", "rg", "AD", "RG"]); r.add_argument("title")
    r.add_argument("--recon", required=True); r.add_argument("--orthogonal", required=True)
    r.add_argument("--description"); r.add_argument("--severity", default="High")
    r = rs.add_parser("amend"); r.add_argument("id"); r.add_argument("--title", required=True)
    r.add_argument("--reason", required=True); r.add_argument("--body"); r.add_argument("--body-file")
    r.add_argument("--set", nargs="+", metavar="FIELD=VALUE")
    r = rs.add_parser("supersede"); r.add_argument("ids", nargs=1); r.add_argument("--by", required=True)
    r.add_argument("--reason", required=True)
    r = rs.add_parser("merge"); r.add_argument("ids", nargs="+"); r.add_argument("--into", dest="by", required=True)
    r.add_argument("--reason", required=True)
    r = rs.add_parser("retire"); r.add_argument("ids", nargs="+"); r.add_argument("--reason", required=True)
    r = rs.add_parser("list"); r.add_argument("--all", action="store_true"); r.add_argument("--json", action="store_true")
    r = rs.add_parser("show"); r.add_argument("id"); r.add_argument("--lines", type=int, default=40)
    rs.add_parser("emit")
    # legacy kb aliases: `ad "<title>"` / `rg "<title>"` → recon-free mint is gone; point at the gate
    for kind in ("ad", "rg"):
        s = add(kind, lambda a, k=kind: die(f"`{k}` is now `genome rec recon <kw>` then `genome rec new {k} ...`"),
                f"(moved) use `rec new {kind}`")
        s.add_argument("title", nargs="*")

    s = add("figure", cmd_figure, "every live occurrence of a figure (propagation check)")
    s.add_argument("value")
    s = add("quarantine", cmd_quarantine, "register invalidated figures and list where to strike them")
    s.add_argument("figures", nargs="+"); s.add_argument("--why", required=True)
    s.add_argument("--where"); s.add_argument("--by")
    s = add("hyp", cmd_hyp, "hypotheses: add | verdict | list")
    s.add_argument("hyp_cmd", choices=["add", "verdict", "list"])
    s.add_argument("id", nargs="?"); s.add_argument("text", nargs="*")
    s.add_argument("--status"); s.add_argument("--evidence"); s.add_argument("--reopen")
    s.add_argument("--note"); s.add_argument("--open", action="store_true")
    s = add("prereg", cmd_prereg, "pre-registrations: freeze <spec> | check")
    s.add_argument("pr_cmd", choices=["freeze", "check"]); s.add_argument("spec", nargs="?")
    s.add_argument("--reason"); s.add_argument("--note")
    s.add_argument("--at", help="freeze the spec as committed at this ref (backfilling a pre-registration)")
    s = add("falsify", cmd_falsify, "build a step-9b disconfirmation query from a hypothesis's bridges and run it")
    s.add_argument("id")
    add("secrets", cmd_secrets, "scan staged+unstaged diffs for configured secret values")

    s = add("installs", cmd_installs, "the machine's genome installs: list | verify | register | unregister | scan | relocate | upgrade")
    s.add_argument("installs_cmd", choices=["list", "verify", "register", "unregister", "scan", "relocate", "upgrade"])
    s.add_argument("kind", nargs="?", help="register: skill | bin | vendored | kb")
    s.add_argument("path", nargs="?", help="register: the install path (absolute or ~); unregister: the row to forget")
    s.add_argument("--note")
    s.add_argument("--apply", action="store_true", help="upgrade: actually perform the upgrades (default: dry run)")
    s.add_argument("--dry-run", action="store_true", dest="dry_run",
                   help="relocate: report the re-points and forgets without writing the manifest")
    s.add_argument("--against-shipped", action="store_true", dest="against_shipped",
                   help="verify: compare every install against the freshest skill/bin copy, not against its own registration")
    s.add_argument("--refresh", action="store_true", dest="refresh",
                   help="verify --against-shipped: fetch each repo's remote first, so the push verdict is about the remote now "
                        "and not about this machine's last known state (opt-in: it needs the network, and it is bounded per repo)")
    s.add_argument("--roots", nargs="*", default=None,
                   help="scan: directories to sweep for activated genomes (genome.toml / kb.toml) the manifest does not know; "
                        "upgrade: scope the dispatch to these installed names or paths")

    s = add("kb", cmd_kb, "the machine's knowledge bases: list | show | lint (reachable from anywhere)")
    s.add_argument("kb_cmd", choices=["list", "show", "lint"])
    s.add_argument("target", nargs="?", help="show/lint: a KB name or path (omit for the cwd's KB)")
    s.add_argument("--all", action="store_true", help="lint: every registered KB")

    s = add("tadopt", cmd_tadopt,
            "adopt a dated plan or audit into the transients register, so the lifecycle gate stops naming it")
    s.add_argument("path", help="the dated file, relative to the repo or absolute inside it")
    s.add_argument("--status", default=None,
                   help=f"one of {', '.join(TRANSIENT_STATUSES)} (default: open)")
    s.add_argument("--target", default=None,
                   help="archived: the path the durable knowledge landed in")
    s.add_argument("--nothing-durable", dest="nothing_durable", default=None,
                   help="archived: state that nothing was durable, with the reason")
    s.add_argument("--evidence", default=None, help="a token or note supporting the status")

    s = add("transients", cmd_transients,
            "the lifecycle register for dated plans and audits: list | lint")
    s.add_argument("transients_cmd", nargs="?", default="list", choices=["list", "lint"])

    s = add("fleet", cmd_fleet, "every genomic KB in one view: list | upgrade | lint (dry run first)")
    s.add_argument("fleet_cmd", nargs="?", default="list", choices=["list", "upgrade", "lint"])
    s.add_argument("target", nargs="?", help="upgrade/lint: scope to these KB names or paths")
    s.add_argument("--apply", action="store_true", help="upgrade: actually perform it (default: dry run)")
    s.add_argument("--roots", nargs="*", default=None, help="upgrade: scope the dispatch to these names or paths")

    s = add("wf", cmd_wf, "workflow boards: new | add | list")
    s.add_argument("wf_cmd", choices=["new", "add", "list"]); s.add_argument("name", nargs="?")
    s.add_argument("item", nargs="?")
    s = add("label", cmd_label, "print the next free iteration label from origin/main")
    s.add_argument("--top", action="store_true", help="print the current top label instead")
    s.add_argument("--no-fetch", dest="fetch", action="store_false",
                   help="read the local origin/main ref without fetching")
    s = add("claim", cmd_claim, "claim a board item, or a slice by the paths it will touch")
    s.add_argument("item"); s.add_argument("--agent")
    s.add_argument("--paths", nargs="*", metavar="PATH",
                   help="claim an item no board holds, against these files or directories")
    s.add_argument("--release", action="store_true",
                   help="drop your own path claim on this item")
    s.add_argument("--steal", action="store_true", dest="steal",
                   help="take an item whose claim is older than agents.claim_ttl_minutes (audit trail to the feed)")
    s = add("unclaim", cmd_unclaim, "release a board item you hold")
    s.add_argument("item"); s.add_argument("--agent")
    s = add("done", cmd_done, "move a board item")
    s.add_argument("item"); s.add_argument("new_status", choices=STATUS_VOCAB)
    s.add_argument("--evidence"); s.add_argument("--note"); s.add_argument("--agent")
    s = add("claim-register", cmd_claim_register, "claim a register row")
    s.add_argument("id"); s.add_argument("--agent")
    s = add("post", cmd_post, "post to the agent feed")
    s.add_argument("message"); s.add_argument("--wf", dest="workflow"); s.add_argument("--to")
    s.add_argument("--reply"); s.add_argument("--agent")
    s = add("feed", cmd_feed, "read the feed (your mentions)")
    s.add_argument("--wf", dest="workflow"); s.add_argument("--to"); s.add_argument("--since")

    # ---- kernel v2 verbs (SA4 §3) ----
    # Registered ahead of their WP implementations: `_v2_fn` dies honestly until
    # the matching `V2_HANDLERS["<verb>"]` lands (01_constants.py owns the dict so
    # 18i-18p modules can populate it before this file executes). Every verb is in
    # JSON_CMDS, so `add()` already hung a top-level `--json` on it; each
    # sub-subparser ALSO declares `--json` so the documented
    # `<verb> <sub> --json` position works (an argparse default never clobbers a
    # flag already set, so both positions set args.json correctly).
    s = add("admin", _v2_fn("admin"),
            "machine surfaces grouped: `genome admin <area>` aliases the bare command unchanged")
    # `admin` never reaches this fn — main() intercepts `admin` argv before
    # argparse (see the top of main). The registration exists so `genome --help`
    # lists the namespace; the fn is a defensive fallback.

    s = add("contract", _v2_fn("contract"),
            "protected contract surface: status | propose | amend | paths | install-hook")
    cs = s.add_subparsers(dest="contract_cmd", required=True)
    for c in ("status", "propose", "paths"):
        cs.add_parser(c).add_argument("--json", action="store_true")
    ca = cs.add_parser("amend", help="approve a pending contract amendment")
    ca.add_argument("--approve", action="store_true")
    ca.add_argument("--reviewer"); ca.add_argument("--reason"); ca.add_argument("--token")
    ca.add_argument("--force", action="store_true",
                    help="re-approve even when contract:<hash> is already in ADMITTED.jsonl")
    ca.add_argument("--json", action="store_true")
    ch = cs.add_parser("install-hook", help="emit the pre-commit/CI contract gate (dry-run unless --apply)")
    ch.add_argument("--target", choices=["pre-commit", "ci"], required=True)
    ch.add_argument("--apply", action="store_true")
    ch.add_argument("--json", action="store_true")

    s = add("structure", _v2_fn("structure"),
            "manifest-derived architecture graph: check | map | sync")
    ss = s.add_subparsers(dest="structure_cmd", required=True)
    for c in ("check", "map"):
        ss.add_parser(c).add_argument("--json", action="store_true")
    sy = ss.add_parser("sync", help="reconcile declarations; --apply writes [structure] allow only")
    sy.add_argument("--apply", action="store_true")
    sy.add_argument("--json", action="store_true")

    s = add("admit", _v2_fn("admit"),
            "the append-only expiring ADMITTED ledger: add | list | resolve | migrate-v1")
    ads = s.add_subparsers(dest="admit_cmd", required=True)
    ad = ads.add_parser("add", help="admit a path or claim (flags, --file JSON, or JSON on stdin)")
    ad.add_argument("--file", metavar="PATH|-", help="admission JSON file (`-` = stdin)")
    ad.add_argument("--kind"); ad.add_argument("--path-or-claim", dest="path_or_claim")
    ad.add_argument("--reason"); ad.add_argument("--owner"); ad.add_argument("--expires")
    ad.add_argument("--evidence-tier", dest="evidence_tier")
    ad.add_argument("--json", action="store_true")
    al = ads.add_parser("list", help="admissions (default: active)")
    al.add_argument("--status", choices=["active", "resolved", "expired", "all"], default="active")
    al.add_argument("--kind"); al.add_argument("--verify", action="store_true")
    al.add_argument("--json", action="store_true")
    ar = ads.add_parser("resolve", help="resolve an admission (--reason required)")
    ar.add_argument("id"); ar.add_argument("--reason", required=True)
    ar.add_argument("--json", action="store_true")
    am = ads.add_parser("migrate-v1", help="carry existing CLAIMED/ADMITTED prose into the ledger")
    am.add_argument("--apply", action="store_true")
    am.add_argument("--json", action="store_true")

    s = add("trust", _v2_fn("trust"),
            "receipt-derived trust tier for a path, claim, or `all`")
    s.add_argument("target")

    s = add("receipts", _v2_fn("receipts"), "machine receipts ledger: record | list | verify")
    rs = s.add_subparsers(dest="receipts_cmd", required=True)
    rc = rs.add_parser("record", help="record one command receipt (hash-chained)")
    rc.add_argument("--contract-id", dest="contract_id")
    rc.add_argument("--cmd", required=True)
    rc.add_argument("--exit-code", dest="exit_code", type=int, default=0)
    rc.add_argument("--stdout-file", dest="stdout_file")
    rc.add_argument("--input-sha", dest="input_sha")
    rc.add_argument("--json", action="store_true")
    for c in ("list", "verify"):
        rs.add_parser(c).add_argument("--json", action="store_true")

    s = add("skill", _v2_fn("skill"),
            "skill surface: new | link | search | submit | list | validate | approve | reject | prune | tiers | receipts")
    sk = s.add_subparsers(dest="skill_cmd", required=True)
    sn = sk.add_parser("new", help="scaffold a new skill directory (candidates via the skill scripts)")
    sn.add_argument("name", nargs="?")
    sn.add_argument("--json", action="store_true")
    sl = sk.add_parser("link", help="alias of `genome skill-link`")
    sl.add_argument("--commits"); sl.add_argument("--skill"); sl.add_argument("--new", action="store_true")
    sl.add_argument("--dir"); sl.add_argument("--summary"); sl.add_argument("--no-skill-reason",
                                                                        dest="no_skill_reason")
    sl.add_argument("--json", action="store_true")
    sq = sk.add_parser("search", help="search installed skills (delegates to the skill scripts)")
    sq.add_argument("query", nargs="*")
    sq.add_argument("--json", action="store_true")
    # The queue subcommands mirror `learn-queue`'s flags exactly so WP-4 can
    # delegate without an argument-surface translation layer.
    q = sk.add_parser("submit", help="submit a proposal (flags, --file JSON, or JSON on stdin)")
    q.add_argument("--file", metavar="PATH|-", help="proposal JSON file (`-` = stdin)")
    q.add_argument("--kind", choices=["lesson", "failure", "skill", "fix", "lint_rule",
                                      "prose", "rule", "dont_do"])
    q.add_argument("--title"); q.add_argument("--desc")
    q.add_argument("--body"); q.add_argument("--body-file", metavar="PATH|-",
                                             help="proposal body from a file (`-` = stdin)")
    q.add_argument("--body-stdin", action="store_true", help="read the body from stdin")
    q.add_argument("--scope", choices=["repo", "global"])
    q.add_argument("--applicability", choices=["repo", "global", "conditional"])
    q.add_argument("--condition")
    q.add_argument("--evidence", action="append", help="existing repo path (repeatable)")
    q.add_argument("--evidence-exempt", help="why no evidence path is needed (audited)")
    q.add_argument("--evidence-session", action="append", dest="evidence_session",
                   help="session id that produced the evidence (repeatable; >=2 required to approve)")
    q.add_argument("--submitted-by", help="harness/agent name recorded on the row")
    q.add_argument("--trigger"); q.add_argument("--error"); q.add_argument("--consequence")
    q.add_argument("--defense"); q.add_argument("--reason")
    q.add_argument("--slug"); q.add_argument("--name")
    q.add_argument("--json", action="store_true")
    q = sk.add_parser("list", help="queued proposals (default: pending)")
    q.add_argument("--status", choices=["pending", "approved", "rejected", "stale",
                                        "archived", "all"], default="pending")
    q.add_argument("--kind", help="filter by kind (`dont_do` reads the ledger store)")
    q.add_argument("--json", action="store_true")
    q = sk.add_parser("validate", help="re-run static validation on one id or all pending")
    q.add_argument("id", nargs="?", help="proposal id, or `all`")
    q.add_argument("--json", action="store_true")
    q = sk.add_parser("approve", help="approve a pending proposal (validate -> snapshot -> apply -> receipt)")
    q.add_argument("id")
    q.add_argument("--scope", choices=["repo", "global"], help="override the proposal scope")
    q.add_argument("--force-single", action="store_true", dest="force_single",
                   help="approve single-session evidence anyway (human override)")
    q.add_argument("--force-injection", action="store_true", dest="force_injection",
                   help="approve an injection_risk-flagged skill proposal anyway "
                        "(explicit human override; recorded in the receipt)")
    q.add_argument("--dry-run", action="store_true", dest="dry_run",
                   help="run every gate, write nothing")
    q.add_argument("--json", action="store_true")
    q = sk.add_parser("reject", help="reject a pending proposal (--reason required; writes a dont_do row)")
    q.add_argument("id"); q.add_argument("--reason", required=True)
    q.add_argument("--json", action="store_true")
    q = sk.add_parser("prune", help="lifecycle transitions: stale -> archive (never deletes; ledger rows kept)")
    q.add_argument("--older-than", type=int, dest="older_than", metavar="DAYS",
                   help="rejected proposals older than this archive (default: [skills] stale_after_days)")
    q.add_argument("--apply", action="store_true", help="execute (default: dry-run report)")
    q.add_argument("--dry-run", action="store_true", dest="dry_run", help="explicit dry-run (the default)")
    q.add_argument("--json", action="store_true")
    q = sk.add_parser("tiers", help="generate ~/.agents/skills/skill-management/tiers.toml (dry-run unless --write)")
    q.add_argument("--write", action="store_true", help="atomically write tiers.toml")
    q.add_argument("--lock", action="append", metavar="NAME",
                   help="add a skill name to the locked set (repeatable)")
    q.add_argument("--json", action="store_true")
    q = sk.add_parser("receipts", help="hash-chained approval receipts from the ledger")
    q.add_argument("--id", help="filter by proposal id")
    q.add_argument("--verify", action="store_true", help="re-walk the hash chain")
    q.add_argument("--json", action="store_true")

    s = add("memory", _v2_fn("memory"), "episodic memory adapter: status | bank | grounding")
    ms = s.add_subparsers(dest="memory_cmd", required=True)
    for c in ("status", "bank", "grounding"):
        ms.add_parser(c).add_argument("--json", action="store_true")

    s = add("domains", _v2_fn("domains"),
            "declarative domain packs: list | show | detect | apply | validate")
    ds = s.add_subparsers(dest="domains_cmd", required=True)
    ds.add_parser("list").add_argument("--json", action="store_true")
    d = ds.add_parser("show", help="one pack's manifest and files")
    d.add_argument("name"); d.add_argument("--json", action="store_true")
    ds.add_parser("detect", help="which packs fit this repo").add_argument("--json", action="store_true")
    d = ds.add_parser("apply", help="write a pack's files into the repo (--write commits nothing)")
    d.add_argument("name", nargs="?"); d.add_argument("--write", action="store_true")
    d.add_argument("--json", action="store_true")
    d = ds.add_parser("validate", help="lint a pack directory (default: every discovered pack)")
    d.add_argument("dir", nargs="?"); d.add_argument("--json", action="store_true")

    apply_overrides(Path.cwd().resolve())
    try:
        args = p.parse_args()
    except SystemExit as e:
        # A bad argument is a failure like any other. Under `--json` the caller asked for
        # ONE document, and argparse's default is prose on stderr with exit 2 — so
        # `genome ask --json` with a typo'd flag produced a usage wall and no stdout for
        # `jq` to read, which looks to the caller like "the command printed nothing".
        # The document keeps the exit code, so the failure is still a failure.
        if "--json" in sys.argv and e.code not in (0, None):
            print(json.dumps({"error": "argument error: " + " ".join(sys.argv[1:]),
                              "exit_code": int(e.code)}, sort_keys=True))
        raise
    # Every command that can take `--json` now also FAILS as JSON, so a pipeline never
    # sees prose on a channel it does not read. Set before dispatch: a command that dies
    # during argument checks needs the mode already in effect.
    if getattr(args, "format", None) == "json":
        args.json = True
    json_mode(getattr(args, "json", False))
    if args.cmd == "hyp" and args.hyp_cmd == "verdict":
        args.status = args.status or (args.text[0] if args.text else None)
    args.fn(args)


if __name__ == "__main__":
    main()
