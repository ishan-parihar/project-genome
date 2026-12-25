// genome-learning — OpenCode plugin (dual V1/V2 shape).
//
// V1 (opencode 1.x): default export's `server()` returns the hook map; tool
// hooks receive `(input, output)` and the MUTATED args live on `output.args`
// — NEVER `input.args` (input is the read-only call descriptor). This is the
// Contract D.4 mandate.
//
// V2 (opencode >= 2.x, e.g. the installed 2.6.x): `setup(ctx)` registers
// `ctx.tool.hook("execute.before"|"execute.after")`, `ctx.session.hook(...)`,
// and `ctx.event.subscribe(...)`. The V2 event carries the tool input on
// `event.input`; there is no `output.args` — the mutation channel is
// `event.result` on execute.after. Guard stays advisory either way.
//
// Zero dependencies, no type syntax (JS ∩ TS), every payload field guarded:
// a field the harness stops sending must cost a no-op, never a crash.
// Everything here is best-effort — a memory/learning backend must never
// break the agent.

var PLUGIN_ID = "genome-learning";

function genomeBin() {
  // PATH lookup is the harness's job; we try the two canonical locations.
  var home = process.env.HOME || "";
  var candidates = [
    home + "/.local/bin/genome",
  ];
  for (var i = 0; i < candidates.length; i++) {
    try {
      if (candidates[i] && require("fs").existsSync(candidates[i])) return candidates[i];
    } catch (_e) {}
  }
  return "genome"; // fall through to PATH resolution by the OS
}

// Resolve the canonical fail-open `genome-hook` wrapper — the same search
// order as plugins/claude-code/scripts/guard-adapter.sh: explicit override,
// the two canonical install locations, then bare PATH. NEVER a bare
// `genome guard` call: argparse's exit 2 on an old CLI is indistinguishable
// from a real block without the wrapper's parsed-JSON contract (the
// 2026-12-25 skew outage).
function genomeHookBin() {
  var home = process.env.HOME || "";
  var fs = null;
  try { fs = require("fs"); } catch (_e) {}
  var candidates = [];
  if (process.env.GENOME_HOOK) candidates.push(process.env.GENOME_HOOK);
  candidates.push(home + "/.local/bin/genome-hook");
  candidates.push(home + "/.config/genome/genome-hook");
  candidates.push("genome-hook"); // PATH resolution by the OS
  for (var i = 0; i < candidates.length; i++) {
    var c = candidates[i];
    if (!c) continue;
    if (c === "genome-hook") return c; // bare name: let execFileSync's PATH lookup decide
    try {
      if (fs && fs.existsSync(c)) return c;
    } catch (_e2) {}
  }
  return null;
}

// Run `genome-hook guard` on a tool-call payload. Advisory only: OpenCode
// has no PreToolUse sandbox equivalent, so a DENY/SEAL decision is surfaced
// as a thrown Error (which fails the tool call in V1 semantics) ONLY when
// the operator opts in via GENOME_GUARD_ENFORCE=1; otherwise it is logged to
// the event stream. Never throws for a missing/crashed genome binary:
// genome-hook exits 2 ONLY on a parsed DENY/SEAL decision carrying a code —
// every skew exits 0, so status===2 is the one trustworthy block signal.
function guardCheck(tool, args) {
  if (process.env.GENOME_GUARD_ENFORCE !== "1") return null;
  var hook = genomeHookBin();
  if (!hook) return null; // no fail-open wrapper on this host -> fail open
  try {
    var cp = require("child_process");
    var payload = JSON.stringify({ tool: tool, tool_input: args || {} });
    cp.execFileSync(hook, ["guard"], {
      input: payload,
      encoding: "utf8",
      timeout: 15000, // outer cap; genome-hook's own `timeout 10` fires first and fails open cleanly
      stdio: ["pipe", "pipe", "pipe"],
      env: Object.assign({}, process.env, {
        GENOME_GUARD_ENFORCE: "1",
        GENOME_HOOK_EXIT2: "1", // block form: exit 2 + reason on stderr
      }),
    });
    return null; // exit 0: ALLOW, or an advisory verdict we do not surface here
  } catch (e) {
    if (e && e.status === 2) {
      var msg = "";
      try { msg = String(e.stderr || "").trim(); } catch (_e2) {}
      return msg || "genome guard blocked this tool call (enforce)";
    }
    return null; // missing binary, skew, timeout, crash -> fail open
  }
}

// Stage a learn-queue proposal from a digest. Only inside a repo carrying
// genome.toml (checked by the CLI's own staging rules — we pass cwd through).
function learnSubmit(kind, title, desc, body) {
  try {
    var cp = require("child_process");
    cp.execFileSync(genomeBin(), [
      "learn-queue", "submit",
      "--kind", kind,
      "--title", String(title).slice(0, 120),
      "--desc", String(desc).slice(0, 300),
      "--body-stdin",
      "--scope", "repo",
      "--applicability", "conditional",
      "--condition", "applies only if the session surfaced a reusable lesson",
      "--evidence-exempt", "opencode session digest; no single file is the evidence",
      "--json",
    ], { input: String(body).slice(0, 20000), encoding: "utf8", timeout: 15000, stdio: ["pipe", "ignore", "ignore"] });
  } catch (_e) {
    // Non-genome cwd, missing binary, gate rejection — all fine, never fatal.
  }
}

function digest(parts) {
  // parts: array of {type, text} or strings — collapse to bounded text.
  var out = "";
  for (var i = 0; i < (parts || []).length; i++) {
    var p = parts[i];
    var t = typeof p === "string" ? p : (p && (p.text || p.content || ""));
    if (typeof t === "string") out += (out ? "\n" : "") + t;
  }
  return out.slice(0, 1800);
}

var lastPrompt = "";
var lastAnswer = "";

// ---------------------------------------------------------------- V2 setup
function setup(ctx) {
  var session = ctx && ctx.session;
  var event = ctx && ctx.event;

  if (session && typeof session.hook === "function") {
    session.hook("prompt", function (ev) {
      var parts = ev && Array.isArray(ev.parts) ? ev.parts : [];
      var text = digest(parts);
      if (text) lastPrompt = text;
    });
    session.hook("context", function () {
      // Advisory nudge only: no injection. The genome wake digest is the
      // agent's to fetch; pushing unsolicited context is the memory-wire
      // pattern this plugin deliberately does not copy.
    });
  }

  if (session && typeof session.tool === "object" && session.tool && typeof session.tool.hook === "function") {
    // V2 tool domain is ctx.tool, not ctx.session.tool — guarded below too.
  }
  if (ctx && ctx.tool && typeof ctx.tool.hook === "function") {
    ctx.tool.hook("execute.before", function (ev) {
      var input = ev && ev.input;
      var args = input && typeof input === "object" ? (input.args || input.input || {}) : {};
      var reason = guardCheck(ev && ev.tool, args);
      if (reason && process.env.GENOME_GUARD_ENFORCE === "1") {
        // Surface as a tool error; V2 has no permissionDecision channel.
        throw new Error("[genome guard] " + reason);
      }
    });
    ctx.tool.hook("execute.after", function (ev) {
      // No digest work per tool call — turn-end capture happens on
      // session.execution.succeeded below.
    });
  }

  var controller = null;
  if (event && typeof event.subscribe === "function") {
    controller = new AbortController();
    void (async () => {
      try {
        for await (var ev of event.subscribe({ signal: controller.signal })) {
          if (!(ev && ev.type === "session.execution.succeeded")) continue;
          var prompt = lastPrompt;
          lastPrompt = "";
          if (!prompt) continue;
          var body = "asked: " + prompt.slice(0, 1500);
          learnSubmit("lesson", "opencode session digest " + new Date().toISOString().slice(0, 10),
            "Auto-staged turn digest from an OpenCode session; review before approving.", body);
        }
      } catch (_e) {}
    })();
  }

  return function cleanup() {
    if (controller) controller.abort();
  };
}

// ---------------------------------------------------------------- V1 server
function server() {
  return {
    // Contract D.4 mandate: read MUTATED args from output.args, never
    // input.args. `input` is {sessionID, messageID, tool, callID}.
    "tool.execute.before": async function (input, output) {
      var args = output && output.args ? output.args : {};
      var reason = guardCheck(input && input.tool, args);
      if (reason) {
        if (process.env.GENOME_GUARD_ENFORCE === "1") {
          throw new Error("[genome guard] " + reason);
        }
        if (output && typeof output === "object") {
          output.system = (output.system ? output.system + "\n" : "") +
            "[genome guard advisory] " + reason;
        }
      }
    },
    "tool.execute.after": async function (input, output) {
      // Capture is turn-level; per-tool digests would flood the queue cap.
      void input; void output;
    },
    "chat.message": async function (input, output) {
      var parts = output && Array.isArray(output.parts) ? output.parts : [];
      var text = digest(parts);
      if (text) lastPrompt = text;
    },
    "event": async function (input, output) {
      // V1 session.idle carries {sessionID}; session.end is the fallback.
      var type = input && input.event && input.event.type;
      if (type !== "session.idle" && type !== "session.end") return;
      var prompt = lastPrompt;
      lastPrompt = "";
      if (!prompt) return;
      learnSubmit("lesson", "opencode session digest " + new Date().toISOString().slice(0, 10),
        "Auto-staged turn digest from an OpenCode session; review before approving.",
        "asked: " + prompt.slice(0, 1500));
      void output;
    },
  };
}

export default { id: PLUGIN_ID, setup: setup, server: server };
