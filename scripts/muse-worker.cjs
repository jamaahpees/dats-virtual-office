'use strict';
/**
 * muse-worker.cjs
 * Worker yang berjalan di CT105.
 * Dipanggil via cron/systemd setiap ~60 detik.
 *
 * Tugas: git pull jobs/ dir → proses JOB.json yang status=queued →
 *        jalankan skill Hermes sesuai params.skill → push HASIL.json → git push.
 *
 * Kredensial: hanya ada di CT105, tidak pernah masuk Git.
 * Env yang dibutuhkan (dari .env.local CT105, BUKAN dari repo):
 *   GITHUB_TOKEN    — PAT dengan scope repo (contents + workflows)
 *   WORKER_NAME     — identifier worker (default: ct105)
 */

const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..'); // /opt/dats-command-center
const JOBS_DIR = path.join(ROOT, 'jobs');     // /opt/dats-command-center/jobs
const GITHUB_TOKEN = process.env.GITHUB_TOKEN;
const WORKER_NAME  = process.env.WORKER_NAME || 'ct105';
const POLL_INTERVAL_MS = 60_000;
const LOCK_AGE_MAX_MS  = 15 * 60 * 1000;    // 15 menit — jika LOCK lebih tua, dianggap stale

if (!GITHUB_TOKEN) {
  console.error('[worker] GITHUB_TOKEN env var harus diset. Worker berhenti.');
  process.exit(1);
}
fs.mkdirSync(JOBS_DIR, { recursive: true });

// ── helper: git dengan token ────────────────────────────────────────────────

function git(args, cwd = ROOT) {
  return new Promise((resolve, reject) => {
    const child = spawn('git', ['-c', `credential.helper=!echo password=${GITHUB_TOKEN}`].concat(args), {
      cwd, windowsHide: true, timeout: 90_000,
    });
    let out = '', err = '';
    child.stdout.on('data', d => out += d);
    child.stderr.on('data', d => err += d);
    child.on('close', code => (code ? reject(new Error(`git ${args.join(' ')} exit ${code}: ${err}`)) : resolve(out.trim())));
  });
}

// ── helper: job file path ───────────────────────────────────────────────────

function jobPath(id, file) { return path.join(JOBS_DIR, id, file); }

// ── helper: claim lock (atomic) ─────────────────────────────────────────────

function claimJob(id) {
  const lockPath = jobPath(id, 'LOCK');
  const mine = `${WORKER_NAME}:${Date.now()}\n`;
  try {
    fs.writeFileSync(lockPath, mine, { flag: 'wx' }); // fail if exists
    return true;
  } catch {
    return false;
  }
}

function lockOwner(id) {
  try { return fs.readFileSync(jobPath(id, 'LOCK'), 'utf8').trim(); } catch { return null; }
}

function lockStale(id) {
  const lock = lockOwner(id);
  if (!lock) return false;
  const ts = parseInt(lock.split(':')[1], 10);
  return Date.now() - ts > LOCK_AGE_MAX_MS;
}

// ── helper: load & save JSON ─────────────────────────────────────────────────

function loadJson(id, file) {
  try { return JSON.parse(fs.readFileSync(jobPath(id, file), 'utf8')); }
  catch { return null; }
}

function saveJson(id, file, data) {
  const dir = path.dirname(jobPath(id, file));
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(jobPath(id, file), JSON.stringify(data, null, 2) + '\n');
}

// ── helper: timestamp ISO ────────────────────────────────────────────────────

function now() { return new Date().toISOString(); }

// ── helper: invoke skill (panggil Hermes orchestrator) ──────────────────────

function invokeHermesSkill(skill, params) {
  return new Promise((resolve, reject) => {
    const orchestrator = require(path.join(ROOT, 'scripts', 'office-orchestrator.cjs'));
    const tasks = [{ id: `muse-${Date.now()}`, skill, params, depends: [] }];
    // office-orchestrator sync belum selesai, pakai invokeWorker langsung via hermes-worker-ssh
    // sementara pakai spawn python
    const py = spawn('python3', [
      '-X', 'utf8',
      path.join(ROOT, 'scripts', 'hermes-worker-ssh.py'),
    ], { cwd: ROOT, windowsHide: true, timeout: 300_000, stdio: ['pipe', 'pipe', 'pipe'] });

    const payload = JSON.stringify({ mode: 'run', agentId: 'noc', kind: 'analysis', target: 'noc', combo: 'dashboard-medium', objective: `[Muse] ${skill}: ${JSON.stringify(params)}`, evidence: [] });
    let out = '', err = '';
    py.stdout.on('data', d => out += d);
    py.stderr.on('data', d => err += d);
    py.stdin.write(payload); py.stdin.end();
    py.on('close', code => {
      if (code || err.includes('Error')) return reject(new Error(`Hermes worker error: ${err}`));
      try { resolve(JSON.parse(out)); } catch { reject(new Error('Invalid JSON from Hermes')); }
    });
  });
}

// ── main: polling loop ───────────────────────────────────────────────────────

async function main() {
  console.log(`[${now()}] Worker ${WORKER_NAME} polling...`);

  try {
    // pull terbaru
    await git(['pull', 'origin', 'main', '--no-rebase', '--ff-only'], ROOT);
  } catch (e) {
    console.warn('[worker] git pull gagal (mungkin tidak ada perubahan):', e.message);
  }

  // scan semua job dirs
  let dirs;
  try {
    dirs = fs.readdirSync(JOBS_DIR).filter(f =>
      fs.statSync(path.join(JOBS_DIR, f)).isDirectory()
    );
  } catch { dirs = []; }

  for (const id of dirs) {
    const job = loadJson(id, 'JOB.json');
    if (!job || job.status !== 'queued') continue;

    // claim
    const claimed = claimJob(id);
    if (!claimed) {
      const owner = lockOwner(id);
      if (lockStale(id)) {
        console.warn(`[worker] Lock stale untuk ${id} oleh ${owner}, overwrite.`);
        claimJob(id); // overwrite
      } else {
        console.log(`[worker] Job ${id} sudah diklaim ${owner}, skip.`);
        continue;
      }
    }

    console.log(`[worker] Memproses job ${id}: ${job.objective}`);

    // update status
    job.status = 'running';
    job.worker = WORKER_NAME;
    job.startedAt = now();
    saveJson(id, 'JOB.json', job);

    let hasil;
    try {
      // invoke skill
      const skills = Array.isArray(job.skills) ? job.skills : [job.skills || 'analysis'];
      const evidence = [];
      for (const skill of skills) {
        const skillResult = await invokeHermesSkill(skill, job.params || {});
        if (skillResult?.evidence) evidence.push(...(Array.isArray(skillResult.evidence) ? skillResult.evidence : [skillResult.evidence]));
      }

      hasil = {
        jobId: id,
        status: 'done',
        finishedAt: now(),
        worker: WORKER_NAME,
        summary: skills.map(s => `Skill ${s} selesai.`).join(' ') || 'Eksekusi selesai.',
        evidence: evidence.filter(Boolean),
        artifacts: [],
        nextAction: null,
      };
    } catch (e) {
      hasil = {
        jobId: id,
        status: 'failed',
        finishedAt: now(),
        worker: WORKER_NAME,
        summary: `Gagal: ${e.message}`.slice(0, 4000),
        evidence: [],
        artifacts: [],
        nextAction: null,
      };
      job.status = 'failed';
      saveJson(id, 'JOB.json', job);
    }

    saveJson(id, 'HASIL.json', hasil);
    fs.unlinkSync(jobPath(id, 'LOCK'));

    // commit + push
    try {
      await git(['add', `jobs/${id}/`], ROOT);
      await git(['commit', '-m', `job(${id}): ${hasil.status} by ${WORKER_NAME}`], ROOT);
      await git(['push', 'origin', 'main'], ROOT);
      console.log(`[worker] Job ${id} selesai (${hasil.status}), di-push.`);
    } catch (e) {
      console.error(`[worker] Push gagal untuk ${id}:`, e.message);
    }
  }
}

// ── loop ────────────────────────────────────────────────────────────────────

main().catch(console.error);
setInterval(() => main().catch(console.error), POLL_INTERVAL_MS);
