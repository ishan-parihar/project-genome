# Runbook — exact commands, environment traps

| task | command | traps |
|---|---|---|
| refresh the generated zones (counts, indexes, views) | `genome emit` | stale until re-run: a generated zone shows old counts after entity writes, and hand-editing one is E006 |
| decide whether a tool call may write a path (PreToolUse) | `genome guard --json` < tool-call.json | always exits 0 and prints exactly one decision document; enable the `guard` module first; decisions queue under `$XDG_CACHE_HOME/genome/guard-queue/` |
| install the guard hook into a host | `genome guard install --host claude-code` (add `--apply` to write) | dry-run by default — review the printed snippet before `--apply` touches a live host config |
| serve genome over MCP stdio | `genome mcp` | newline-delimited JSON-RPC; needs the `daemon` module; read-only tools only |
| serve genome over loopback HTTP | `genome serve` | binds 127.0.0.1 only, `[daemon] port` default 47613; bearer token from `~/.config/genome/daemon.token` when present; never writes repo files |
| keep the index fresh on ref moves | `genome hooks install --apply` | dry-run by default; writes `.git/hooks/post-commit` + `post-checkout` running `genome index --incremental` (`|| true`, never blocks a commit) |
| build/refresh the repo's knowledge graph | `genome graph update` (or `install` for first run) | requires `graphify` on PATH; all output lands under `$XDG_CACHE_HOME/genome/graphs/<repo-id>/` — never in the repo; `graph-patch.json` is the zero-LLM gap-fill for types the AST pass misses |
| merge every cached repo graph | `genome graph rollup` | writes `$XDG_CACHE_HOME/genome/graphs/global-graph.json`; single-graph case is a copy, not a merge |
