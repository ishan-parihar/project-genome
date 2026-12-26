# ---------------------------------------------------------------- skill: thin adapter (SA4 §3.7, ADR-006, WP-4)
#
# `genome skill <sub>` is a DELEGATION surface, not a second implementation
# (INV-24, R24 §2.7): the queue verbs alias `learn-queue`'s own `_lq_*`
# helpers — zero duplication — `link` aliases `genome skill-link`, and
# `new`/`search` resolve external skill-management scripts through the same
# `_find_script` ladder 18h_learn uses (env -> skill-management scripts dir ->
# PATH). Genome never parses manifest.yaml and never writes ~/.agents/skills/
# by hand; the R12 boundary is preserved byte-for-byte.

# queue subcommand -> the learn-queue helper that already implements it.
# `list --kind dont_do` is special-cased below exactly like cmd_learn_queue.
_SKILL_QUEUE_VERBS = {
    "submit": "_lq_submit", "list": "_lq_list", "validate": "_lq_validate",
    "approve": "_lq_approve", "reject": "_lq_reject", "prune": "_lq_prune",
    "tiers": "_lq_tiers", "receipts": "_lq_receipts",
}


def _skill_run_external(script: Path, argv: list[str], args, timeout: int = 60) -> None:
    """Run one resolved external script and report honestly: stdout passes
    through, stderr passes through, a non-zero rc propagates. `--json` wraps the
    result in genome's one-document envelope instead of leaking the script's
    own output format."""
    res = _run_script(script, argv, timeout=timeout)
    if getattr(args, "json", False):
        jprint({"ok": res["rc"] == 0, "script": str(script), "argv": argv,
                "stdout": res["out"], "stderr": res["err"]})
    else:
        if res["out"]:
            print(res["out"].rstrip())
        if res["err"]:
            print(res["err"].rstrip(), file=sys.stderr)
    if res["rc"] != 0:
        raise SystemExit(res["rc"] or ERR)


def _skill_new(cfg: Cfg, args) -> None:
    """`skill new` — scaffold via an external script. Candidates per ADR-006:
    `skill-new`, `skill-scaffold` on the _find_script ladder
    (GENOME_SKILL_NEW/GENOME_SKILL_SCAFFOLD -> skill-management scripts -> PATH).
    Neither exists on the canonical store today, so the honest answer is a die
    naming the candidates — fail-open, never a half-scaffold."""
    name = getattr(args, "name", None)
    for env_name, fname in (("GENOME_SKILL_NEW", "skill-new"),
                            ("GENOME_SKILL_SCAFFOLD", "skill-scaffold")):
        script = _find_script(cfg, env_name, fname)
        if script is not None:
            return _skill_run_external(script, [name] if name else [], args)
    die("`genome skill new` found no scaffold script — tried `skill-new` and "
        "`skill-scaffold` (GENOME_SKILL_NEW / GENOME_SKILL_SCAFFOLD env, "
        "~/.agents/skills/skill-management/scripts/, PATH)", ERR)


def _skill_search(cfg: Cfg, args) -> None:
    """`skill search <query...>` — external `skillq` when resolvable
    (GENOME_SKILLQ -> skill-management scripts -> PATH), else a degraded
    `learn-queue list --status all` with the substitution named on stderr.
    The real skillq takes the query POSITIONALLY (`skillq <terms> [--json]` —
    R24 §1); there is no `--search` flag to pass."""
    query = [q for q in (getattr(args, "query", None) or []) if q]
    skillq = _find_script(cfg, "GENOME_SKILLQ", "skillq")
    if skillq is not None:
        argv = list(query)
        if getattr(args, "json", False):
            argv.append("--json")
        return _skill_run_external(skillq, argv, args)
    if not getattr(args, "json", False):
        print("skillq not found — degraded to `learn-queue list --status all` "
              "(queued proposals, not installed skills)", file=sys.stderr)
    return _lq_list(argparse.Namespace(status="all", kind=None,
                                       json=getattr(args, "json", False)))


def cmd_skill(args) -> None:
    cfg = find_cfg()
    sub = getattr(args, "skill_cmd", None)
    if sub == "link":
        # frozen: `skill link` IS `skill-link` — the ledger anchor, not an
        # external script (ADR-006). The parser dests already match.
        return cmd_skill_link(args)
    if sub == "new":
        return _skill_new(cfg, args)
    if sub == "search":
        return _skill_search(cfg, args)
    if sub in _SKILL_QUEUE_VERBS:
        if sub == "list" and getattr(args, "kind", None) == "dont_do":
            return _lq_dont_do(args)
        fn = globals().get(_SKILL_QUEUE_VERBS[sub])
        if fn is None:
            die(f"`genome skill {sub}` delegates to learn-queue but "
                f"{_SKILL_QUEUE_VERBS[sub]} is not in this build", ERR)
        return fn(args)
    die("genome skill needs a subcommand: new | link | search | submit | list | "
        "validate | approve | reject | prune | tiers | receipts", ERR)


# The frozen hook name (SA4 §9) — 19_main dispatches through V2_HANDLERS, this
# alias keeps the spec's vocabulary honest for any globals().get consumer.
skill_delegate = cmd_skill
V2_HANDLERS["skill"] = cmd_skill
