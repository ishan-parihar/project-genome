# OpenViking vs Graphify — deep internals verification

**Status:** DONE (with flagged gaps)
**Date:** 2026-12-22 · **Researcher pass for:** project-genome Build-vs-Adopt-vs-Integrate decision
**Method:** primary sources only — repo files, LICENSING.md, docs sites, issue tracker, release feeds.

---

## Executive Summary

**Corrections to preliminary facts:**

1. **OpenViking hook plugin is Apache-2.0, not AGPL.** `examples/agent-hook-plugin/` falls under the `examples/` Apache-2.0 carve-out in LICENSING.md — the entire agent-integration surface (uri-guard, seal mod, mcp-proxy, host modules for 14+ harnesses) can be reused or forked without AGPL contagion. Only the server core (`openviking/`, `openviking_gateway/`, `openviking_cli/`, `bot/`) is AGPL-3.0.
2. **OpenViking does NOT lint or guard the real filesystem.** `viking://` is a separate RAGFS store; ingestion is copy/snapshot (HTTP API rejects host paths outright — local files must be staged via `temp_upload`). `uri-guard.mjs` does the *opposite* of a repo linter: it stops agents from passing `viking://` URIs to local file/shell tools. There is no orphan detection, doc-schema enforcement, or stray-write prevention on the host FS.
3. **Graphify inotify overflow is FIXED** — issue #5033 closed 2026-11-08, fix shipped in **0.9.104** (event_filter on the watchdog mask) plus ignored-dir pruning commits Nov 9. Current PyPI is **0.9.132**.
4. **Graphify watch still does NOT re-extract non-code.** #483 closed as "fixed" but the fix is notification-only (`graphify check-update`, cron-safe); semantic re-extraction remains a manual/`--update` step. The gap persists by design.
5. **Local cross-repo graph IS possible in OSS Graphify** — `graphify global add` + `merge-graphs` build `~/.graphify/global-graph.json`. It's opt-in/manual, not the hosted "Cross-Repository" feature.
6. **OpenViking Rules are explicitly-invoked, not injected.** No auto-compile on session commit, no forced injection; recall is a separate `rules/search` call the agent must make.
7. **OpenViking has real AST skeleton extraction for code** (tags.scm → tree-sitter-language-pack → LLM fallback) but **no call-graph resolution** — it's structural summarization, not Graphify-style symbol graphs.

**Sharpest verdicts:**
- **OpenViking** is a *context/memory database with agent-session plumbing*, not a repo-governance linter. Its unique value for project-genome is episodic memory + Rules + compile workflows; it cannot see or enforce the physical repo tree.
- **Graphify** is a *code/doc knowledge graph* with genuinely strong AST extraction and clean Apache-2.0 licensing, but it is a scanner/graph builder, not a governance system — no memory, no rules enforcement, no host-FS writes at all (it only reads).

---

## Part A — volcengine/OpenViking

Repo: `github.com/volcengine/OpenViking` — ~44k★, 602 open issues, 1.4k PRs, ~3.9k commits. Latest server release **v0.5.10** (2026-12-21). Extremely high churn.

### A1. Licensing (LICENSING.md, verified)

| License | Paths |
|---|---|
| **AGPL-3.0** | `openviking/` (server), `openviking_gateway/`, `openviking_cli/`, `bot/` (VikingBot), all unlisted dirs |
| **Apache-2.0** | `sdk/` (py/ts/go), `crates/ov_cli/`, `npm/cli/`, `crates/ragfs/` + `ragfs-python/`, **`agent-plugins/`**, **`examples/`** (incl. `agent-hook-plugin/`), `integrations/frameworks/langchain/` |
| **MIT** | `examples/hermes-plugin/` (except `node/` → Apache), `integrations/frameworks/microsoft-agent-framework/` |

Constraints: wholesale rewrite/re-open-sourcing prohibited; wholesale translation to another language requires Volcano Engine written authorization.

**Implication for project-genome:** self-hosted local use of the AGPL server is fine; *integrating* server internals into own repos triggers AGPL. But the agent-hook-plugin and SDKs are Apache-2.0 — patterns (uri-guard, seal, mcp-proxy, host adapters) can be lifted cleanly.

### A2. Physical FS vs `viking://` boundary — COPY, not sync/mount

- `POST /api/v1/resources` "Raw HTTP calls **never accept host filesystem paths** — stage local files first via `temp_upload`" (Resources & Watches API). `ov add-resource ./dir` CLI stages then parses.
- Pipeline: Parser → `TreeBuilder` → temp artifact dir → path locks → **RAGFS write** → `SemanticQueue` → `EmbeddingQueue`. Content lands in `storage.workspace` (default `./data`), a separate store.
- **Watch** is server-side periodic re-check of *remote* sources only (`git` URL, web URL; `watch_interval` minutes). No host-FS watch in the server.
- **Local-dir auto re-sync exists only in OpenViking Desktop** (closed-source-ish Electron app, v1.0.47): "watch local directories for automatic re-sync." Server/CLI path = manual re-`add-resource`.
- **No** orphan/quarantine detection, repo doc-schema linting, or write-guard on the real FS. `viking://` ACLs (`access: denied/container/read/write/manage`) govern the virtual store only.
- `uri-guard.mjs` verified (`lib/uri-guard.mjs`, `lib/flow/tool.mjs`): on tool-call events it **denies** file tools (read/write/edit) whose path args contain a `viking://` URI — redirecting skill writes to `add_skill` — and emits a **notice** (not deny) for shell commands containing one, with sophisticated `ov`-CLI exemption parsing (wrappers, argv arrays, `{{ov_privacy:...}}` refs blanked). It protects the *virtual* namespace from being mistaken for disk paths.

### A3. Rules (Beta) & memory consolidation

- **Rules** (`docs.openviking.ai/en/features/rules` + `/en/reference/api/rules`): durable constraints compiled from source policies into Scenario-grouped records under `viking://user/<id>/memories/rules/`. Record schema: `content`, `applies_when`, `exception`, source/exact evidence, `atomic_id`, `revision`, `status` (`active`/`paused`/`archived`, 30-day retention).
- Flow: `POST /api/v1/compile` (`to=viking://~/memories/rules`, no `skill`) → Compiler extracts constraints → validate evidence → async index. Recall: `POST /api/v1/rules/search` with task goal/actions → semantic scenario recall → "Jev" judge filters → structured rules + rendered block. **Applicability threshold 0.65**; exception veto only when it scores ≥ threshold AND strictly exceeds applicability. Jev fallback = pass-through `probability=1.0` + warning.
- **Explicitly invoked only** — no auto-compile on session commit, no forced per-message injection. Agent must call search and self-check compliance.
- **Memory consolidation** (`ov compile memory`): in-process, no VikingBot. Dedup/merge/split/compact in place under `--to` memories root; strict write boundary (out-of-bounds batch rejected); conservative, never fabricates, alias merges only via `--instruction`; partial success reported in `errors[]` even on `completed`.
- Neither mechanism auto-deletes "garbage" docs — consolidation is opt-in, conservative, memories-scoped only (not `resources/`).

### A4. Runtime & hardware

- `openviking-server` (Python; Pydantic config `ov.conf` with JSON schema) + optional **Rust RAGFS** (`crates/ragfs`, Apache-2.0). Roles: `api`, `queue_worker`, `scheduler` (`--roles`, `--workers`). Default `127.0.0.1:1933`.
- **Vector backends** (`/en/operate/storage/vector-backends`): `local` (default, embedded, single-host lock), `volcengine`/`vikingdb` (hybrid BM25+dense, multi-replica), `pgvector` (needs `openviking[pgvector]`, pgvector 0.8+), `cuvs` (single-host GPU), `http`, `qdrant`, `opengauss` (seen in PR #3858). Switching backends does NOT migrate vectors — reindex or OVPack.
- **Models**: `embedding.dense` providers incl. `volcengine, vikingdb, openai, azure, gemini, ollama, jina, voyage, local` (dense+sparse/hybrid only on first two). `vlm` block required for semantic summarization; `query_planner` falls back to `vlm`; `rerank` auto-enabled with valid creds. **Ollama confirmed for embeddings; VLM-via-Ollama plausible but not explicitly verified** (gap).
- **VikingBot required for skill-based compile** (`llm-wiki`, `knowledge-graph`, `daily-report`, `knowledge-distillation`): server started with `--with-bot` / `openviking[bot]`; compile runs as `cmp_` tasks with map/reduce worker pipeline, optional sandbox exec (`bot.sandbox.allow_compile_exec`). **Memory consolidation needs no bot.**
- Deploy: pip/uv, systemd unit, official Docker `ghcr.io/volcengine/openviking` (starts server+Studio+VikingBot; `OPENVIKING_WITH_BOT=0` for server-only), open-source Helm chart. **RAM/disk baseline not documented** (gap); disk = sources + vectors + snapshots.
- Code parsing: `CodeRepositoryParser` → `tags.scm` query → `tree-sitter-language-pack` → LLM `semantic.code_summary` fallback. Extracts imports/classes/inheritance/method signatures/docstrings — **skeleton, not call graph**. Maintainer (issue #927): AST skeleton "usually gives a stronger architectural signal than generic text"; README files optional.

### A5. Agent hook plugin & MCP bridge (verified from source)

- `examples/agent-hook-plugin/` — **Apache-2.0**. Hosts: Claude Code, Codex, Cursor, TRAE/TRAE-CN, Antigravity, ZCode, Kimi Code, CodeBuddy, Qoder, GitHub Copilot, MiniMax Code, OpenCode, DeepSeek Harness, pi. One shared flow in `lib/flow/`: recall per prompt, profile+skill catalog at session start, capture at turn end, commit at compaction/session end; offline queue `~/.openviking/pending` retries network errors/408/429/5xx/non-JSON 2xx.
- Entries: `hook.mjs <event> <host>`, `uri-guard.mjs <host>` (tool-call guard), `servers/mcp-proxy.mjs` (stdio→streamable-HTTP proxy to server `/mcp`).
- `mods/` = Claude Code TS mods: `seal/` (privacy: seals secrets into `{{ov_privacy:…}}` refs via server calls on prompt.submit/tool.call/attachment — **fail-closed** when sealing is on: hook failures drop/deny rather than leak) and `usage/`.
- `lib/server-features.json` gates capabilities by server version (e.g., auto-commit needs server ≥0.4.14; idle commit needs `memory.session_auto_commit.enabled`).

### A6. Known limits / active issues

- **#1595 OPEN** — `add-resource` recursively uses VLM for large text assets; one repo import burned ~36M tokens on `resource_summarize` + thousands of overview calls. No default guardrails on huge raw text.
- **#931 (closed)** — large code files exceeded embedding context (no truncation); code parser preserves files whole.
- **#927** — maintainer confirms AST skeleton extraction; README optional.
- **Discussion #134** — import perf: embedding was serial, directory moves recursive-copy (20+min); DAG concurrency improved throughput (PR #121).
- **PR #3858** — local vector backends queued full file content → memory spikes on large repos; fix gates `content` field by `USE_CONTENT_FIELD` (status: closed/draft — verify merge state).
- Scale risk for project-genome: multi-repo ingest = per-repo `add-resource`/Assets manifest; cost is VLM-token-bound, not AST-bound. `openviking-assets/1` manifests (experimental) give declarative multi-repo sync with `connector: git` only.

---

## Part B — Graphify-Labs/graphify

Repo: `github.com/Graphify-Labs/graphify` (v8 branch), PyPI `graphifyy` latest **0.9.132**. Apache-2.0. 955 open issues, 1.1k PRs — extremely high churn, releases roughly daily.

### B1. OSS CLI vs hosted boundary (docs.graphify.com explicit)

Docs state plainly: "**Graphify is the hosted product** … Graphify CLI … is for an offline or on-machine graph only."

| Capability | OSS CLI (`graphifyy`) | Hosted (`api.graphify.com/mcp`) |
|---|---|---|
| Build | `extract`/`update`/`watch` on machine | Indexes default branch on push (GitHub/GitLab) |
| Cross-repo | `graphify global add` + `merge-graphs` → `~/.graphify/global-graph.json` (manual) | "Cross-Repository" in Graphs (native) |
| Memory | `reflections/LESSONS.md` via `save-result`/`reflect` | Workspace Memory per repo |
| Wiki | `export wiki`/`obsidian` (static export) | Hosted Wiki w/ search+Q&A |
| PR review | `prs`, `get_pr_impact`, `triage_prs` via `gh` (local data) | Automatic reviews on open/reopen/ready + `@graphify review` |
| Formal verification | — | Yes (changed functions vs prior impl) |
| MCP | `graphify-mcp` stdio, path to `graph.json` | Streamable HTTP + OAuth |
| Agent hooks | Claude Code grep-interception hooks, strict mode | None (rules-file instruction instead) |

**Local OSS MCP confirmed**: `graphify-mcp` over stdio serving `graphify-out/graph.json`; tools = `query_graph` (BFS/DFS, token_budget), `get_node`, `get_neighbors`, `get_community`, `god_nodes`, `graph_stats`, `shortest_path`, `affected`, `get_section`, `import_cycles`, plus PR tools (`list_prs`, `get_pr_impact`, `triage_prs`) via `gh`. Every tool accepts optional `project_path`.

### B2. Non-code & research-KB fidelity

Extension table (`detect.py`, v0.9.123 docs):
- **Code**: ~40 langs via tree-sitter — `.py .ts .tsx .js .jsx .mjs .cjs .go .rs .java .kt .kts .scala .groovy .c .h .cpp .hpp .cu .cs .razor .swift .m .mm .rb .rake .php .lua .zig .ex .erl .hrl .ml .mli .jl .r .dart .vue .svelte .astro .sol .sql .sh .ps1 .tf .tfvars .hcl .json .yaml .yml` + extras: Pascal/Delphi, COBOL, Verilog, Fortran, Liquid, Robot Framework, Erlang, Solidity, VB.NET, Apex (regex), BYOND DM, R, OCaml/Lisp, PowerShell.
- **Docs**: `.md .mdx .qmd .txt .rst .html .skill .j2 .jinja` — need a semantic backend (LLM) for concept extraction.
- **Papers**: `.pdf` (`pdf` extra). **Office**: `.docx .xlsx` (`office` extra). **Media**: images, A/V (`video` extra + Whisper).
- **Config-as-graph**: Helm/K8s/CI/**Compose** YAML → nodes per key, multi-doc files kept separate. `package.json`/`pyproject.toml`/`go.mod`/`pom.xml` → dependency edges. `--postgres DSN` ingests live PG schema; `--cargo` adds crate deps.
- **NOT supported (verified absent from table)**: `.ipynb` (Jupyter), `.tex`/LaTeX, `Dockerfile` (no extension → unclassified unless shebang), **`.mq4`/`.mq5` (MQL4/MQL5 — NOT supported)**, `.csv`/data schemas (unclassified → skipped). `.pyi` skipped unless `.graphifyrc` maps it.
- **Wikilinks / YAML frontmatter**: not documented anywhere — likely consumed incidentally by the semantic backend for `.md`, but no verified wikilink-edge extraction. **Gap.**
- **Cost profile**: code = local AST, zero LLM (`--code-only` needs no API key). Non-code = LLM semantic pass (`--token-budget` 60k/chunk, `--max-concurrency` 4, `--backend` auto/ollama/etc.).
- **Incremental caching**: `manifest.json` fingerprints changed files; AST cache per file (docs example: 78/107 served from cache); semantic results cached chunk-wise (`GRAPHIFY_NO_INCREMENTAL_CACHE` disables); `--force` = full rescan. Exact hash algorithm (SHA-256 claim) **not verified in docs — gap**; fingerprints confirmed.

### B3. Operational issues — current status

- **(a) inotify overflow >~4k dirs — FIXED.** #5033 (opened 2026-11-05, watchdog 7.x `IN_Q_OVERFLOW` self-sustaining loop, ~100% CPU, lost events) → PR #5046 → **fixed in 0.9.104** (2026-11-08) via change-only `event_filter`; ignored-directory watch pruning followed (#5074/#5075 commits 2026-11-09). Residual caveat at fix time: `.graphifyignore`d dirs still received watches until pruning landed.
- **(b) watch non-code re-extraction — STILL A GAP by design.** #483 closed 2026-04-22: `--watch` sets `graphify-out/needs_update` for non-code changes but does not auto re-extract (LLM cost); resolution = `graphify check-update <path>` (notification only, cron-safe). Docs confirm: "`update` re-extracts code without an LLM. For document, paper and image changes, run `/graphify --update`."
- **(c) git hooks — reliable, background.** `hook install` writes post-commit/post-checkout/post-merge/post-rewrite + a `graph.json` merge driver (`.gitattributes` + `merge.graphify.*`). Rebuilds run in background (`GRAPHIFY_REBUILD_TIMEOUT` 600s) → brief stale-graph window after commit/pull. `GRAPHIFY_SKIP_HOOK=1` escape hatch; `GRAPHIFY_HOOK_STRICT` can block raw file reads until a graph query (TTL 1800s, nudge cap 5).
- **(d) Output dir — configurable.** `GRAPHIFY_OUT` env (absolute paths OK, per-worktree), `--out DIR` writes `<DIR>/graphify-out/`. `GRAPHIFY_MAX_GRAPH_BYTES` 512MiB load cap; `GRAPHIFY_VIZ_NODE_LIMIT` 5000 default for `graph.html`.

### B4. Export / interoperability

- `graph.json` = **NetworkX node-link** format; `links[]` edges carry relation + confidence (`EXTRACTED`/`INFERRED`/`AMBIGUOUS`); nodes carry `source_file`, `file_type`; `graph.schema_version` + `graph.graphify_version` embedded. `GRAPH_REPORT.md` (Leiden communities), `graph.html`, `manifest.json`, `cache/`, `converted/`, `cost.json`.
- Exports (no LLM): `html`, `callflow-html` (Mermaid), **`wiki`** (markdown, `index.md` agent entry point), **`obsidian`** (vault + `graph.canvas`, preserves existing notes), `svg`, `graphml` (Gephi/yEd), **`neo4j`/`falkordb`** (Cypher + optional `--push`, password via env), `tree` (`GRAPH_TREE.html`), `benchmark` (token savings).
- Query CLI: `query` (token budget flag `--budget`), `explain`, `path`, `affected`, `cycles`/`import-cycles`, `god-nodes`, `prs` — exit codes 0/3/4 scriptable.
- **Overlap vs `ov compile knowledge-graph`**: Graphify's graph is structural (AST symbols + doc concepts + INFERRED edges), exportable to Neo4j/FalkorDB/wiki — mechanically compatible with ingesting into OpenViking as resources, but there is no native integration; it's a file-drop handoff.

---

## C. 10-Dimension Capability Matrix

| # | Capability | OpenViking | Graphify (OSS CLI) | Winner |
|---|---|---|---|---|
| 1 | Physical FS typology enforcement | None — `viking://` virtual store only; HTTP API rejects host paths | None — read-only scanner, never writes source tree | Tie (both absent) |
| 2 | Orphan/GC detection | No (assets manifests report *declared* orphans only; no FS GC) | No (graph reflects scanned files; deletions handled via update/--force guard) | Tie |
| 3 | Cross-repo indexing | `openviking-assets/1` manifests (experimental, git connector only) + shared `viking://resources/` namespace | `global add`/`merge-graphs` → single `global-graph.json`; hosted Cross-Repository is paid | Graphify (simpler, working today) |
| 4 | Code AST call graph | Skeleton only (imports/classes/methods via tags.scm/tree-sitter); **no call edges** | Full tree-sitter extraction: calls, inheritance, imports, framework wiring; Leiden communities | **Graphify, decisively** |
| 5 | Doc/KB semantic graph | L0/L1/L2 progressive summaries + vector search; `ov compile` → wiki/KG/daily-report (needs VikingBot+LLM) | Semantic backend for .md/.pdf/etc.; wiki/obsidian export; no episodic memory | OpenViking (runtime KB) / Graphify (static export) |
| 6 | Episodic/session memory | **Core feature** — sessions, commit, memory types (profile/entities/events/cases/trajectories/experiences), peer memory, consolidation | `LESSONS.md` reflections only (local); real Memory is hosted-only | **OpenViking, decisively** |
| 7 | Progressive L0/L1/L2 loading | **Native** (`.abstract.md`/`.overview.md`/L2, `ov abstract/overview/read`) | `get_section` reads Markdown sections; no tiered summary model | **OpenViking** |
| 8 | Local zero-cloud mode | Yes — `local` vector backend, Ollama embedding; but VLM needed for full pipeline (local VLM unverified) | Yes — `--code-only` fully offline/no key; semantic pass needs *some* LLM (Ollama supported) | Graphify (code-only truly free) |
| 9 | Agent write-guard hooks | uri-guard (viking:// misuse) + seal (secret privacy, fail-closed); 14 host adapters; Apache-2.0 | Claude Code grep-interception hooks + strict mode (query-before-read); no write guard | OpenViking (richer, reusable Apache code) |
| 10 | License cleanliness | AGPL-3.0 core (server, gateway, bot); Apache-2.0 SDKs/plugins/examples | **Apache-2.0, whole repo** | **Graphify** |

---

## Verification Evidence

All accessed 2026-12-22:

**OpenViking**
- `github.com/volcengine/OpenViking` repo page (stars/issues/PRs/commits)
- `raw.githubusercontent.com/volcengine/OpenViking/main/LICENSING.md`
- `docs.openviking.ai/en/concepts/architecture`, `/en/concepts/extraction`, `/en/features/{resources,rules,filesystem,memory-consolidation,context-compilation}`, `/en/reference/api/resources`, `/en/reference/config/server`, `/en/operate/storage/vector-backends`, `/en/operate/deployment/self-hosted`, `/en/agents/openviking-desktop`, `/en/getting-started/*` (via llms.txt index)
- `raw.githubusercontent.com/volcengine/OpenViking/main/examples/agent-hook-plugin/{README.md,DESIGN.md,scripts/uri-guard.mjs,lib/uri-guard.mjs,lib/flow/tool.mjs,mods/seal/register.ts}` + mods/ tree
- Issues: #931 (closed, embedding truncation), #1595 (OPEN, VLM token explosion), #927 (AST skeleton), Discussion #134 (import perf), PR #3858 (local vector memory spike)
- `github.com/volcengine/OpenViking/releases.atom` → latest **v0.5.10** (2026-12-21)

**Graphify**
- `github.com/Graphify-Labs/graphify` repo page; PyPI `graphifyy` → **0.9.132**
- `docs.graphify.com/llms.txt` (full index), `/platform/graphify-vs-local.md`, `/concepts/outputs.md`, `/open-source/configuration/{environment-variables,cli,graphifyrc}.md`, `/open-source/features/{languages,incremental-updates,exports,mcp-tools}.md`
- Issues: #5033 (CLOSED, inotify — fixed 0.9.104 via #5046; pruning #5074/#5075), #483 (CLOSED, watch non-code → check-update only), #874 (CLOSED, MCP hot-reload)

## Unverified Gaps & Vendor Caveats

1. **OpenViking VLM via Ollama** — embedding providers list includes `ollama`; VLM provider list not fully enumerated in fetched config docs. A fully-local (no-cloud) OpenViking is plausible but unproven.
2. **OpenViking RAM baseline** — not documented anywhere fetched; only disk guidance ("sources + vectors + snapshots").
3. **OpenViking PR #3858 merge state** — closed; treated as addressed but draft-status unclear.
4. **Graphify semantic cache hash** — "fingerprints" confirmed; SHA-256 specifically unverified.
5. **Graphify `.ipynb`, `.tex`, `Dockerfile`, `.mq4/.mq5`, `.csv`** — absent from extension table → treated as unsupported/skipped. MQL4/5 relevant to MetaTrader use-case: **confirmed unsupported**.
6. **Graphify wikilinks/YAML-frontmatter** — no documented handling; likely incidental via semantic backend.
7. **Vendor benchmarks self-reported** — DolphinBench 475/600 (OpenViking), 71%-bug-catch (Graphify) are vendor-published, pending/independent verification.
8. **Churn risk** — both repos are hyperactive (OpenViking ~3.9k commits & Rules still Beta; Graphify ~daily releases, 955 open issues). API surfaces (Rules Beta, openviking-assets/1 "experimental", graphify CLI flags) will break.
9. **OpenViking Desktop** is a separate distributed app (v1.0.47) — its local-folder watch/sync is not in the OSS server; license of Desktop itself unverified.
10. **AGPL boundary nuance** — `agent-hook-plugin` sits under `examples/` (Apache-2.0) but a LICENSE file inside the directory was not individually verified; confirm before vendoring.
