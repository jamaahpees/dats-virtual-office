// Draft PR publisher for verified fixer workspaces.
// Scoped: never pushes to main, never force pushes, rejects sensitive paths/content.
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const NAME_RE = /^[a-zA-Z0-9_-]{1,100}$/;
const SENSITIVE_RE = /-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|\b(?:sk-[a-zA-Z0-9_-]{16,}|gh[pousr]_[a-zA-Z0-9]{20,})\b|(?:https?|postgres(?:ql)?|mysql):\/\/[^\s/:]+:[^\s/@]+@/i;
const FORBIDDEN_FILE = /^(?:AGENTS\.md|\.env(?:\..*)?|.*(?:credential|secret|private[_-]?key|access[_-]?key|token|password).*)$/i;

function defaultRunner(command, args, options = {}) {
  const result = spawnSync(command, args, { encoding: "utf8", windowsHide: true, timeout: 60000, ...options });
  return { status: result.status, stdout: result.stdout || "", stderr: result.stderr || "", error: result.error };
}

function assertSafePath(rel) {
  if (typeof rel !== "string" || !rel || rel.length > 240 || rel.includes("\\") || rel.includes(":") || rel.includes("\0") || path.posix.isAbsolute(rel)) throw Error("Path relatif tidak valid: " + rel);
  const parts = rel.split("/");
  if (parts.some(p => !p || p === "." || p === ".." || FORBIDDEN_FILE.test(p) || /node_modules/i.test(p))) throw Error("Path terlarang disentuh oleh patch: " + rel);
}

async function publishDraftPr(task, options = {}) {
  if (!task || typeof task !== "object") throw Error("Objek task diperlukan.");
  const taskId = String(task.id || "").trim();
  if (!NAME_RE.test(taskId)) throw Error("Task id tidak valid.");
  const target = String(task.params?.target || task.target || "").trim();
  if (!NAME_RE.test(target)) throw Error("Target tidak valid.");

  const workspaceDir = path.resolve(options.workspaceDir || path.join(__dirname, "..", "logs", "development-workspaces", taskId));
  const editsPath = path.join(workspaceDir, "edits.json");
  if (!fs.existsSync(editsPath)) throw Error("edits.json tidak ditemukan; patch belum siap.");
  const editsRaw = fs.readFileSync(editsPath, "utf8");
  if (SENSITIVE_RE.test(editsRaw)) throw Error("edits.json memuat pola credential; push dibatalkan.");

  let edits;
  try { edits = JSON.parse(editsRaw); } catch { throw Error("edits.json rusak."); }
  if (!Array.isArray(edits.edits) || !edits.edits.length) throw Error("Tidak ada file yang diedit.");

  for (const item of edits.edits) {
    assertSafePath(item.path);
    const full = path.join(workspaceDir, "source", ...item.path.split("/"));
    if (!fs.existsSync(full)) throw Error("Source file tidak ditemukan di workspace: " + item.path);
    if (SENSITIVE_RE.test(fs.readFileSync(full, "utf8"))) throw Error("Konten file memuat credential: " + item.path);
  }

  const runner = options.runner || defaultRunner;
  const baseBranch = options.baseBranch || "main";
  if (!/^[a-zA-Z0-9._\/-]{1,80}$/.test(baseBranch) || baseBranch === "master") throw Error("Base branch tidak diizinkan.");
  const branch = "dats/" + target + "/" + taskId;
  const repo = options.repo || "jamaahpees/dats-command-center";
  const summary = String(edits.summary || task.title || ("Fix " + target)).slice(0, 100).replace(/[\r\n]+/g, " ");

  const existing = runner("gh", ["pr", "list", "--repo", repo, "--head", branch, "--state", "open", "--json", "number,url,isDraft"]);
  if (existing.status === 0 && existing.stdout.trim()) {
    try {
      const parsed = JSON.parse(existing.stdout.trim());
      if (Array.isArray(parsed) && parsed[0]?.url) return { status: "already_exists", branch, prUrl: parsed[0].url, number: parsed[0].number, draft: parsed[0].isDraft, repo };
    } catch {}
  }

  if (options.dryRun) return { status: "dry_run", branch, repo, fileCount: edits.edits.length, summary };

  const repoDir = path.resolve(options.repoDir || path.join(__dirname, ".."));
  const current = runner("git", ["-C", repoDir, "rev-parse", "--abbrev-ref", "HEAD"]);
  if (current.stdout.trim() === branch) throw Error("Branch kerja sama dengan branch patch.");

  const exists = runner("git", ["-C", repoDir, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch]);
  if (exists.status !== 0) {
    const created = runner("git", ["-C", repoDir, "branch", branch, baseBranch]);
    if (created.status !== 0) throw Error("Gagal membuat branch: " + created.stderr);
  }
  const checkout = runner("git", ["-C", repoDir, "checkout", branch]);
  if (checkout.status !== 0) throw Error("Gagal checkout branch: " + checkout.stderr);

  try {
    for (const item of edits.edits) {
      const src = path.join(workspaceDir, "source", ...item.path.split("/"));
      const dst = path.join(repoDir, ...item.path.split("/"));
      fs.mkdirSync(path.dirname(dst), { recursive: true });
      fs.copyFileSync(src, dst);
      const added = runner("git", ["-C", repoDir, "add", "--", item.path]);
      if (added.status !== 0) throw Error("Git add gagal: " + added.stderr);
    }
    const message = "fix(" + target + "): " + summary + "\n\nTask-ID: " + taskId + "\nDraft otomatis dari development fixer.";
    const commit = runner("git", ["-C", repoDir, "commit", "-m", message]);
    if (commit.status !== 0 && !/nothing to commit/i.test(commit.stdout + commit.stderr)) throw Error("Git commit gagal: " + commit.stderr);
    const push = runner("git", ["-C", repoDir, "push", "--set-upstream", "origin", branch]);
    if (push.status !== 0) throw Error("Git push gagal: " + push.stderr);
    const title = "fix(" + target + "): " + summary;
    const body = "## Development Fixer Draft\n\n- **Target:** `" + target + "`\n- **Task ID:** `" + taskId + "`\n- **Files:** " + edits.edits.length + "\n- **Summary:** " + summary + "\n\n> PR dibuat otomatis sebagai **draft**. Review Commander diperlukan sebelum merge.\n";
    const pr = runner("gh", ["pr", "create", "--repo", repo, "--head", branch, "--base", baseBranch, "--title", title, "--body", body, "--draft"]);
    if (pr.status !== 0) throw Error("gh pr create gagal: " + pr.stderr);
    const prUrl = pr.stdout.trim().split("\n").pop().trim();
    return { status: "created", branch, prUrl, repo, fileCount: edits.edits.length };
  } finally {
    runner("git", ["-C", repoDir, "checkout", "-"]);
  }
}

module.exports = { publishDraftPr, assertSafePath, SENSITIVE_RE, FORBIDDEN_FILE };
