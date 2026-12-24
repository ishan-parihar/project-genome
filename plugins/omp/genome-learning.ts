// genome-learning — omp extension (~/.omp/agent/extensions/genome-learning.ts).
// omp loads flat *.ts files from that directory. pi uses the same file at
// ~/.pi/agent/extensions/genome-learning/index.ts (pi auto-discovers
// <dir>/index.ts). Zero dependencies, no type syntax, JS ∩ TS; every failure
// is a no-op — a learning hook must never break the agent.
//
// Turn end (`agent_end`): if a genome.toml exists at or above the session cwd,
// the prompt+answer digest is staged via `genome learn-queue submit`
// (kind=lesson, applicability=conditional — human-gated, never auto-applied).
// Otherwise the turn is ignored: non-genome repos keep their own ledgers.
//
// Turn start (`before_agent_start`): when a genome.toml ancestor exists, a
// one-line recall hint is appended to the system prompt so the agent knows
// learn-queue is available. No memory-wire recall is duplicated here.

var fs = require("fs");
var path = require("path");
var cp = require("child_process");

function genomeBin() {
  var home = process.env.HOME || "";
  var cand = path.join(home, ".local", "bin", "genome");
  try { if (fs.existsSync(cand)) return cand; } catch (_e) {}
  return "genome";
}

function genomeRoot(dir) {
  var d = path.resolve(dir || process.cwd());
  for (;;) {
    try { if (fs.existsSync(path.join(d, "genome.toml"))) return d; } catch (_e) {}
    var p = path.dirname(d);
    if (p === d) return null;
    d = p;
  }
}

function clamp(text, max) {
  text = String(text || "").replace(/\s+/g, " ").trim();
  return text.length > max ? text.slice(0, max) : text;
}

function submitLesson(root, prompt, answer) {
  var body = JSON.stringify({
    asked: clamp(prompt, 1500),
    answered: clamp(answer, 1500),
    source: "omp-genome-learning",
  });
  try {
    var child = cp.spawn(genomeBin(), [
      "learn-queue", "submit",
      "--kind", "lesson",
      "--title", "omp session digest " + new Date().toISOString().slice(0, 10),
      "--desc", "Auto-staged turn digest from an omp session; review before approving.",
      "--body-stdin",
      "--scope", "repo",
      "--applicability", "conditional",
      "--condition", "applies only if the session surfaced a reusable lesson",
      "--evidence-exempt", "omp session digest; no single file is the evidence",
      "--json",
    ], { cwd: root, stdio: ["pipe", "ignore", "ignore"], detached: true });
    child.on("error", function () {});
    child.stdin.on("error", function () {});
    child.stdin.end(body);
    child.unref();
  } catch (_e) {}
}

function lastAssistantText(messages) {
  var msgs = Array.isArray(messages) ? messages : [];
  for (var i = msgs.length - 1; i >= 0; i--) {
    var m = msgs[i];
    if (!m || m.role !== "assistant") continue;
    var c = m.content;
    if (typeof c === "string") return c;
    if (Array.isArray(c)) {
      var parts = [];
      for (var j = 0; j < c.length; j++) {
        var b = c[j];
        if (b && typeof b.text === "string") parts.push(b.text);
      }
      if (parts.length) return parts.join("\n");
    }
  }
  return "";
}

export default function genomeLearningExtension(pi) {
  var lastPrompt = "";
  var lastAnswer = "";

  pi.on("before_agent_start", async function (event) {
    var prompt = event && typeof event.prompt === "string" ? event.prompt : "";
    if (prompt) lastPrompt = prompt;
    var cwd = (event && event.cwd) || process.cwd();
    if (!genomeRoot(cwd)) return undefined;
    var own = event && event.systemPrompt;
    if (Array.isArray(own)) own = own.join("\n\n");
    var hint = "genome: this repo carries genome.toml — `genome learn-queue submit` stages lessons for human review; `genome ask` answers from the KB.";
    return { systemPrompt: [own, hint].filter(Boolean).join("\n\n") };
  });

  pi.on("agent_end", async function (event) {
    var prompt = lastPrompt;
    lastPrompt = "";
    var answer = lastAssistantText(event && event.messages);
    lastAnswer = answer;
    if (!prompt || !answer || answer.length < 32) return undefined;
    var cwd = (event && event.cwd) || process.cwd();
    var root = genomeRoot(cwd);
    if (root) submitLesson(root, prompt, answer);
    return undefined;
  });
}
