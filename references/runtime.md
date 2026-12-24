# runtime.md — the wave-3 runtime surface: guard, MCP, serve, hooks, graph

Contents: when · `genome guard` · host adapters · `genome mcp` · `genome serve` · `genome hooks` · `genome graph` · configuration · caches

## When

Three opt-in modules (`guard`, `daemon`) and one cache-local graph wrapper turn the
CLI from a lint-time tool into something a host can call *while an agent works*:

- **`guard`** answers "may this tool call write here?" before the write happens —
  a stateless PreToolUse pipeline that always exits 0 and prints one JSON decision.
- **`daemon`** exposes the same read-only checks over MCP stdio (`genome mcp`), a
  loopback HTTP port (`genome serve`), and git hooks that keep the index fresh
  (`genome hooks install`).
- **`graph`** wraps Graphify 0.9.x so its output lands strictly under the XDG
  cache — never in the repo, never in a host skill dir — and adds deterministic,
  zero-LLM extractors for the file types Graphify's AST pass does not reach.

All three are **opt-in**: add `"guard"` / `"daemon"` to `[genome] modules` in
`genome.toml`. `guard` and `daemon` are deliberately absent from every init
profile — a repo opts in when it wants the runtime surface.

## `genome guard`

```
genome guard --json        # read one tool-call JSON on stdin, print one decision
genome guard --enforce     # same decision document; exit 2 only on SEAL or
                           # DENY E318/E034/E031/E032/E033 (the CI/hook gate)
genome guard install --host claude-code|codex|cursor|opencode|pi [--apply]
```

The stdin payload is the host's tool-call shape — `{"tool_name", "tool_input",
"cwd"}` — and the stdout is exactly one JSON document:

```json
{"decision": "ALLOW|WARN|REDIRECT|DENY|SEAL", "reason": "...",
 "redirect_to": "...", "code": "E3xx|W6xx|null", "path": "...", "tool": "..."}
```

**The never-fail contract:** every input — garbage stdin, a non-genome cwd, a
read-only tool — produces a decision and exit 0. A guard that can crash is a
guard that blocks the session it protects.

The pipeline, first match wins:

1. `find_cfg()` upward walk (honors `[workspace] boundary_only`) — no
   `genome.toml` → `ALLOW`, this is not a genome repo.
2. **Secret seal** — the target matches the same `SENSITIVE_*` constants as
   `E310`/`E315` → `SEAL` with `redirect_to: "{{vault:<ref>}}"`. A raw secret
   is never written; the vault reference is.
3. **Runtime state** — `.genome/**`, `index.db`, `*.genome-lock` → `DENY`
   (`E318`): the tool owns its cache, agents never write it.
4. **Agent-tool residue** — the exact `E316` path list (`.claude/`, `.codex/`
   settings and the like, single source of truth in `09_lint_checks.py`) →
   `REDIRECT` to `[guard] residue_dir` when declared, else `WARN` in warn mode
   / `DENY` in enforce mode.
5. **Managed-skill tier** — the absolute target resolves under a
   `tier = "locked"` skill in `~/.agents/skills/skill-management/tiers.toml` →
   unconditional `DENY` (`E034`), evaluated before repo binding: a locked skill
   is written through its own workflow, never by an agent tool call.
6. **Typology zone** — a `.md` whose class (read from the *incoming* content,
   falling back to disk for partial edits) lands outside its `allowed_dirs` →
   `REDIRECT` when the canonical home is unambiguous, else `DENY` (enforce) or
   `WARN` (warn). Same gate `lint_typology` uses, so guard and lint agree.
7. **Layout topology** — the `[layout]` verdict (`layout_verdict`, the same
   predicate `genome layout check` runs) on the repo-relative target → `DENY`
   under `mode = "deny"`, `WARN`/`REDIRECT` under `mode = "warn"`. No `[layout]`
   table → the step does not exist.
8. **Budget pre-check** — a write that would exceed `[code_budgets]` → `WARN`
   (`W030`). Advisory only; the lint still owns the verdict.
9. Default → `ALLOW`.

`[guard] mode = "warn"` is the **default**; `"enforce"` turns the advisory
decisions into `DENY`. `--enforce` is a different, narrower thing: the decision
document on stdout is identical either way, and the flag only changes the exit
code — 2 iff the decision is `SEAL`, or `DENY` carrying `E318`, `E034`, or a
`[layout] mode="deny"` code (`E031`/`E032`/`E033`). Residue DENY, WARN,
REDIRECT and silent-ALLOW internal errors still exit 0, so a hook installer
must not assume `--enforce` parity with `mode = "enforce"`. Every non-ALLOW
decision is appended to an offline
JSONL queue at `$XDG_CACHE_HOME/genome/guard-queue/<repo-id>/decisions.jsonl`
(24 h TTL, dedup on decision+reason+path, capped). The queue is a review
surface — nothing reads it back into the repo, and X-class findings are
recorded, never auto-applied.

**Scope limit — shell write extraction is deliberately conservative.** Path
keys (`file_path`, `path`, …) are checked directly, and `command` payloads
contribute only the obvious write targets: `>`, `>>`, `>|`, `&>`, `&>>`
redirections and `tee [-a]` operands — quoted or bare, `~/` expanded, `/dev/*`
and anything not statically resolvable (variables, globs, substitutions, fd
duplication, here-doc bodies) skipped. Writes a command performs *indirectly* —
`cp`/`mv` destinations, writes inside a script, `eval`, computed redirects —
are **out of scope** of this static pre-tool inspection; the lint codes and
review remain the backstop.

### `genome guard install`

Prints the host adapter plan by default — **dry-run, zero writes**. `--apply`
merges a minimal stdlib hook snippet into the host's settings file that pipes
the tool-call JSON to `genome guard --json`. The snippet is generated per host
(claude-code, codex, cursor, opencode, pi); without `--apply` only the plan and
the snippet text are printed, so reviewing the adapter never mutates a live
host config.

## `genome mcp`

Newline-delimited JSON-RPC 2.0 over stdio — the transport MCP hosts already
speak. Eleven read-only/plan-only tools:

| tool | returns |
|---|---|
| `genome_status` | repo id, modules, typology profile, guard mode |
| `genome_lint` | enabled-module findings (`only`, `fast`, `limit`) |
| `genome_typology_check` | profile checks + E601–E603/W603–W606 |
| `genome_remediate_plan` | findings joined to remediation classes — plan only, never acts |
| `genome_card` | the repo's federation card |
| `genome_index_status` | `.genome/index.db` presence, size, row counts (sqlite `mode=ro`) |
| `genome_guard_decide` | the guard verdict for one tool-call payload (`{tool_call: {...}}`, a bare payload is accepted too) |
| `genome_wake` | the orientation document (`wake --json` fields + worklog tail), 16 KB cap |
| `genome_ask` | a question → pointer hits `{score, path, start, end, heading}` — no bodies, 32 KB cap |
| `genome_context` | a question or path → budget-packed section text, 24 KB text cap |
| `genome_place` | text or a file name → candidate kinds/entities/edges, or a directory placement |

Errors are data — `{"error": {"code", "message"}}` inside the tool result, or a
JSON-RPC error object — never a traceback on the wire.

## `genome serve`

Loopback-only `ThreadingHTTPServer` on `127.0.0.1` — never binds a public
interface. Endpoints:

- `GET /health` — liveness + repo id + uptime.
- `POST /mcp` — the same JSON-RPC surface as `genome mcp`, one request per POST.
- `GET /events` — the watch feed: `.genome` index-refresh events, polled every
  `[daemon] watch_interval` seconds (default 30) with `.genome/watch-ignore`
  as the exclusion list. `[daemon] inotify = true` switches to ctypes inotify
  where available; polling remains the fallback.

`[daemon] port` defaults to **47613**; `[daemon] bind` may only narrow to
loopback. If `~/.config/genome/daemon.token` exists it is required as a bearer
token on `/mcp` and `/events`. **The daemon never writes repo files** — the
index opens sqlite `mode=ro` and every tool is read-only or plan-only.

## `genome hooks install`

```
genome hooks install [--apply]
```

Installs `post-commit` and `post-checkout` git hooks that run
`genome index --incremental` (and the graph update when `[graph] enabled`),
both `|| true` so a hook can never block a commit. **Dry-run by default** —
`--apply` is the explicit opt-in that writes `.git/hooks/`.

## `genome graph`

Wraps Graphify 0.9.x (`graphify` on PATH, currently pinned at 0.9.132) with the
invariants the fleet needs:

```
genome graph install        # locate binary, make the cache dir, gap-fill + first update
genome graph update         # gap-fill extractors, then `graphify update <root>`
genome graph check-update   # `graphify check-update`
genome graph status         # graph.json + graph-patch.json presence/shape
--json                      # one document
genome graph rollup         # merge every cached per-repo graph -> global-graph.json
```

**Cache-strict:** every graphify invocation runs with `GRAPHIFY_OUT=$XDG_CACHE_HOME/
genome/graphs/<repo-id>/` and `GRAPHIFY_NO_AUTO_REFRESH=1`, so `graph.json`,
`graph.html`, `GRAPH_REPORT.md` and the AST cache all land under the XDG cache —
verified: zero files appear in the repo. `<repo-id>` is the same P1-2 id every
other genome cache uses (`kb-` prefix for non-git knowledge bases).

`genome graph install` deliberately does **not** run `graphify install` — that
subcommand copies skill files into host config dirs, which is exactly what this
wrapper exists to avoid.

### The gap-fill extractors (zero LLM, zero network)

Graphify's AST pass does not reach several file types the portfolio actually
has. `run_gap_fill` emits `graph-patch.json` — the same NetworkX node-link
shape as `graph.json` (`{directed, multigraph, graph, nodes, links,
hyperedges}`) — with deterministic `gap:<kind>:<slug>` node ids:

| extractor | emits |
|---|---|
| `.mq4`/`.mq5` | functions, `input` params, classes, `#include`s |
| `.ipynb` | code-cell imports/defs/classes + markdown headings |
| `.tex` | sections, `\label`s, `\ref`/`\cite`/`\input` edges |
| `Dockerfile` | `FROM`/`COPY`/`RUN`/`EXPOSE`/`ENV` |
| `.csv` | a `has_schema` node carrying the header columns |
| `.md` | `[[wikilinks]]` (resolved to repo files when they exist) + YAML frontmatter edges (`cites`, `references`, `links`, `depends_on`, `see_also`, `related`) |

One bad file never sinks the pass; nodes cap at 50 000 per run.

`rollup` uses `graphify merge-graphs` (verified against `graphify --help` on
0.9.132) into `$XDG_CACHE_HOME/genome/graphs/global-graph.json`; a single
cached graph is copied instead of merged. `graphify global add` is deliberately
unused — it writes `~/.graphify/`, outside the cache boundary.

## Configuration

```toml
[genome]
modules = ["core", "guard", "daemon"]   # opt-in; absent from every profile

[guard]
mode = "warn"                # default; "enforce" turns WARN/REDIRECT-zone into DENY
residue_dir = ".scratch"    # where E316 residue redirects

[daemon]
port = 47613                 # loopback only
bind = "127.0.0.1"
token_file = "~/.config/genome/daemon.token"   # optional bearer token
watch_interval = 30          # /events poll seconds
inotify = false              # ctypes inotify where available; polling fallback

[graph]
enabled = false              # let `genome hooks install` hooks also refresh the graph
```

## Caches

| path | written by |
|---|---|
| `$XDG_CACHE_HOME/genome/guard-queue/<repo-id>/decisions.jsonl` | `genome guard` (non-ALLOW verdicts) |
| `$XDG_CACHE_HOME/genome/graphs/<repo-id>/` | `genome graph` (graph.json, graph-patch.json, state) |
| `$XDG_CACHE_HOME/genome/graphs/global-graph.json` | `genome graph rollup` |
| `~/.config/genome/daemon.token` | operator-created bearer token for `genome serve` |

None of these live in a repo. The daemon opens `.genome/index.db` read-only;
the guard and the graph wrapper write only under the XDG cache.
