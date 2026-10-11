"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { publishDraftPr, assertSafePath } = require("../scripts/github-pr.cjs");

function workspace(t, edits, files) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "dats-pr-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  fs.mkdirSync(path.join(root, "source"), { recursive: true });
  for (const file of files) {
    const full = path.join(root, "source", ...file.path.split("/"));
    fs.mkdirSync(path.dirname(full), { recursive: true });
    fs.writeFileSync(full, file.content, "utf8");
  }
  fs.writeFileSync(path.join(root, "edits.json"), JSON.stringify(edits), "utf8");
  return root;
}

test("path guard rejects AGENTS.md, env files, traversal and node_modules", () => {
  assert.throws(() => assertSafePath("AGENTS.md"), /terlarang/);
  assert.throws(() => assertSafePath(".env.local"), /terlarang/);
  assert.throws(() => assertSafePath("../escape.js"), /tidak valid|terlarang/);
  assert.throws(() => assertSafePath("node_modules/x/index.js"), /terlarang/);
  assert.throws(() => assertSafePath("config/secrets.json"), /terlarang/);
  assert.doesNotThrow(() => assertSafePath("src/app.js"));
});

test("publisher refuses when edits.json is missing", async (t) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "dats-pr-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  await assert.rejects(publishDraftPr({ id: "task1", params: { target: "preskal" } }, { workspaceDir: root }), /edits\.json/);
});

test("publisher rejects credential patterns inside edits.json", async (t) => {
  const root = workspace(t, { summary: "ok", edits: [{ path: "src/a.js", content: "const k='ghp_abcdefghijklmnopqrstuvwx';" }] }, [{ path: "src/a.js", content: "const k='ghp_abcdefghijklmnopqrstuvwx';" }]);
  await assert.rejects(publishDraftPr({ id: "task1", params: { target: "preskal" } }, { workspaceDir: root }), /credential/);
});

test("publisher dry run reports branch and file count without touching git", async (t) => {
  const root = workspace(t, { summary: "Fix header", edits: [{ path: "src/a.js", content: "export const a=1;\n" }] }, [{ path: "src/a.js", content: "export const a=1;\n" }]);
  const result = await publishDraftPr({ id: "task-42", params: { target: "preskal" } }, { workspaceDir: root, dryRun: true });
  assert.equal(result.status, "dry_run");
  assert.equal(result.branch, "dats/preskal/task-42");
  assert.equal(result.fileCount, 1);
});

test("publisher refuses master base branch and invalid ids", async (t) => {
  const root = workspace(t, { summary: "x", edits: [{ path: "src/a.js", content: "a\n" }] }, [{ path: "src/a.js", content: "a\n" }]);
  await assert.rejects(publishDraftPr({ id: "task1", params: { target: "preskal" } }, { workspaceDir: root, baseBranch: "master" }), /Base branch/);
  await assert.rejects(publishDraftPr({ id: "../bad", params: { target: "preskal" } }, { workspaceDir: root }), /Task id/);
  await assert.rejects(publishDraftPr({ id: "task1", params: { target: "../bad" } }, { workspaceDir: root }), /Target/);
});

test("publisher drives git and gh only with an injected runner and returns the draft URL", async (t) => {
  const root = workspace(t, { summary: "Fix login", edits: [{ path: "src/a.js", content: "export const a=2;\n" }] }, [{ path: "src/a.js", content: "export const a=2;\n" }]);
  const calls = [];
  const runner = (command, args) => {
    calls.push([command, ...args]);
    if (command === "gh") {
      if (args[1] === "list") return { status: 0, stdout: "", stderr: "" };
      if (args[1] === "create") return { status: 0, stdout: "https://github.com/jamaahpees/dats-command-center/pull/7\n", stderr: "" };
    }
    if (command === "git" && args[2] === "rev-parse" && args[3] === "--abbrev-ref") return { status: 0, stdout: "main\n", stderr: "" };
    if (command === "git" && args.includes("--verify")) return { status: 1, stdout: "", stderr: "" };
    return { status: 0, stdout: "", stderr: "" };
  };
  const repoDir = fs.mkdtempSync(path.join(os.tmpdir(), "dats-repo-"));
  t.after(() => fs.rmSync(repoDir, { recursive: true, force: true }));
  fs.mkdirSync(path.join(repoDir, "src"), { recursive: true });
  fs.writeFileSync(path.join(repoDir, "src", "a.js"), "export const a=1;\n", "utf8");
  const result = await publishDraftPr({ id: "task-99", params: { target: "preskal" }, title: "Fix login" }, { workspaceDir: root, runner, repoDir });
  assert.equal(result.status, "created");
  assert.equal(result.prUrl, "https://github.com/jamaahpees/dats-command-center/pull/7");
  const pushed = calls.find(c => c[0] === "git" && c.includes("push"));
  assert.ok(pushed, "git push harus dipanggil");
  assert.ok(!pushed.join(" ").includes("--force"));
  const prCreate = calls.find(c => c[0] === "gh" && c.includes("create"));
  assert.ok(prCreate.includes("--draft"));
  assert.ok(prCreate.includes("--head"));
  assert.ok(prCreate.includes("dats/preskal/task-99"));
});
