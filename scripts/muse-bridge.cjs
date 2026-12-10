'use strict';
/**
 * muse-bridge.cjs
 * Sisi VM Muse (otak). Dipanggil dari Hermes (kanban/cron/gateway) via:
 *   node scripts/muse-bridge.cjs dispatch  '<objective>' '[skill1,skill2]'
 *   node scripts/muse-bridge.cjs poll
 *
 * - dispatch : buat JOB.json (status queued) → git add/commit/push ke repo broker.
 * - poll     : git pull → tampilkan status semua job (queued/running/done/failed).
 *
 * Env (dari ~/.hermes/.env atau env shell VM Muse, BUKAN di repo):
 *   GITHUB_TOKEN  — PAT scope repo
 *   MUSEBOT_REPO  — workspace git local tempat repo broker di-clone
 */

const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const WORKDIR = process.env.MUSEBOT_REPO || path.join(require('os').homedir(), 'dats-virtual-office-muse');
const GITHUB_TOKEN = process.env.GITHUB_TOKEN;
if (!GITHUB_TOKEN) { console.error('[muse] GITHUB_TOKEN wajib diset'); process.exit(1); }

const git = (args, cwd = WORKDIR) => new Promise((resolve, reject) => {
  const child = spawn('git', ['-c', `credential.helper=!echo password=${GITHUB_TOKEN}`].concat(args), { cwd, timeout: 60000 });
  let out = '', err = '';
  child.stdout.on('data', d => out += d); child.stderr.on('data', d => err += d);
  child.on('close', code => code ? reject(new Error(`git ${args[0]} exit ${code}: ${err}`)) : resolve(out.trim()));
});

const now = () => new Date().toISOString();

function makeJob(objective, skills = ['analysis'], params = {}) {
  return {
    id: `job-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    createdAt: now(),
    createdBy: 'muse-vm',
    objective,
    skills: Array.isArray(skills) ? skills : [skills],
    params,
    timeoutSeconds: 900,
    budget: { maxCostMicros: 500000, maxTokens: 200000 },
    status: 'queued',
  };
}

async function dispatch(objective, skills, params) {
  await git(['pull', 'origin', 'main', '--no-rebase', '--ff-only']).catch(() => {});
  const job = makeJob(objective, skills, params);
  const dir = path.join(WORKDIR, 'jobs', job.id);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, 'JOB.json'), JSON.stringify(job, null, 2) + '\n');
  await git(['add', `jobs/${job.id}/`]);
  await git(['commit', '-m', `job(${job.id}): ${objective}`]);
  await git(['push', 'origin', 'main']);
  console.log(JSON.stringify({ ok: true, jobId: job.id, status: 'queued' }));
}

async function poll() {
  await git(['pull', 'origin', 'main', '--no-rebase', '--ff-only']).catch(() => {});
  const jobsDir = path.join(WORKDIR, 'jobs');
  let dirs = [];
  try { dirs = fs.readdirSync(jobsDir).filter(f => fs.statSync(path.join(jobsDir, f)).isDirectory()); } catch {}
  const summary = [];
  for (const id of dirs) {
    let job = null, hasil = null;
    try { job = JSON.parse(fs.readFileSync(path.join(jobsDir, id, 'JOB.json'), 'utf8')); } catch {}
    try { hasil = JSON.parse(fs.readFileSync(path.join(jobsDir, id, 'HASIL.json'), 'utf8')); } catch {}
    if (!job) continue;
    summary.push({
      id,
      status: hasil ? hasil.status : job.status,
      objective: job.objective,
      summary: hasil ? (hasil.summary || '').slice(0, 200) : null,
      evidenceTotal: hasil ? (hasil.evidence || []).length : null,
    });
  }
  console.log(JSON.stringify({ ok: true, jobs: summary }, null, 2));
}

const cmd = process.argv[2] || 'poll';
(async () => {
  try {
    if (cmd === 'dispatch') {
      const objective = process.argv[3];
      if (!objective) throw new Error('objective wajib');
      const skills = process.argv[4] ? process.argv[4].split(',') : ['analysis'];
      let params = {};
      if (process.argv[5]) { try { params = JSON.parse(process.argv[5]); } catch {} }
      await dispatch(objective, skills, params);
    } else if (cmd === 'poll') {
      await poll();
    } else {
      throw new Error('unknown command: ' + cmd);
    }
  } catch (e) { console.error('[muse]', e.message); process.exit(1); }
})();
