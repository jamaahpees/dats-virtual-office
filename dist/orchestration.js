/* Durable Hermes work is separate from the local office simulation. */
(function () {
  'use strict';
  const d = document, dialog = d.getElementById('orchestration-dialog');
  if (!dialog) return;
  const byId = id => d.getElementById(id);
  const status = byId('orchestration-status');
  let snapshot = null, proposal = null, polling = null, refreshPending = null, opener = null;
  const presets = ['dashboard-low', 'dashboard-medium', 'dashboard-high', 'dashboard-ceo-oracle'];
  const terminal = new Set(['done', 'completed', 'failed', 'cancelled', 'canceled']);
  const labels = {planned:'Menunggu konfirmasi',queued:'Mengantre',running:'Bekerja',paused:'Dijeda',peer_queued:'Mengantre analisis tambahan',peer_running:'Analisis tambahan',resuming:'Memulihkan progres',reconciling:'Memeriksa progres terakhir',escalating:'Eskalasi CEO',blocked:'Tertahan',done:'Selesai',completed:'Selesai',failed:'Gagal',cancelled:'Dibatalkan',canceled:'Dibatalkan',awaiting_commander:'Menunggu Commander'};
  const phases = {diagnosis:'Inspeksi kondisi',oracle_decision:'Oracle menilai tindakan',decision_saved:'Keputusan tersimpan',executing:'Tindakan dikirim',verifying:'Memverifikasi',verified:'Terverifikasi',unverified:'Belum terverifikasi'};
  function node(tag, text, className) { const el = d.createElement(tag); if (text !== undefined) el.textContent = String(text); if (className) el.className = className; return el; }
  function message(text, failed = false) { status.textContent = text; status.classList.toggle('orchestration-error', failed); }
  // Shared CSRF token: the public (Cloudflare) origin rejects mutating requests without it.
  async function csrf() {
    if (window.datsCsrf) return window.datsCsrf;
    try {
      const r = await fetch('/api/auth/session', { credentials: 'same-origin', cache: 'no-store' });
      if (r.ok) { const d = await r.json(); if (d && typeof d.csrf === 'string' && d.csrf) window.datsCsrf = d.csrf; }
    } catch {}
    return window.datsCsrf || '';
  }
  async function request(path, method = 'GET', body) {
    const controller = new AbortController(), timer = setTimeout(() => controller.abort(), method === 'POST' && path === '/plan' ? 100000 : 20000);
    try {
      const token = ['GET','HEAD'].includes(method) ? '' : await csrf();
      const headers = {...(body === undefined ? {} : {'Content-Type':'application/json'}), ...(token ? {'X-DATS-CSRF':token} : {})};
      const response = await fetch('/api/office' + path, {method, credentials:'same-origin', headers, ...(body === undefined ? {} : {body:JSON.stringify(body)}), signal:controller.signal});
      let data; try { data = await response.json(); } catch { throw Error('Respons orkestrasi tidak valid.'); }
      if (!response.ok) throw Error(typeof data.error === 'string' ? data.error : 'Orkestrasi belum tersedia (' + response.status + ').');
      return data;
    } catch (error) { if (error.name === 'AbortError') throw Error('Waktu tunggu orkestrasi habis. Muat ulang untuk memeriksa status sebelum mencoba lagi.'); throw error; }
    finally { clearTimeout(timer); }
  }
  function action(text, handler, className = 'secondary') {
    const button = node('button', text, className); button.type = 'button';
    button.addEventListener('click', async () => { if (button.disabled) return; button.disabled = true; try { await handler(); } catch (error) { message(error.message, true); } finally { if (button.isConnected) button.disabled = false; } });
    return button;
  }
  function renderProposal() {
    const mount = byId('orchestration-plan'); mount.replaceChildren();
    const pending = (snapshot && Array.isArray(snapshot.plans) ? snapshot.plans : []).filter(p => !proposal || p.id !== proposal.planId).map(p => ({...p, planId:p.id}));
    const proposals = [...(proposal ? [proposal] : []), ...pending];
    for (const item of proposals) {
      const card = node('section', undefined, 'orchestration-card');
      card.append(node('h3', item.duplicateTaskId ? 'Tugas sudah ada' : 'Usulan CEO'), node('p', item.reply || 'Tinjau rencana sebelum mendelegasikan.'));
      if (item.prompt) card.append(node('p', 'Permintaan: ' + item.prompt));
      if (item.duplicateTaskId) card.append(node('p', 'Progres terkait: ' + item.duplicateTaskId));
      const steps = node('ol');
      for (const step of item.steps || []) { const entry = node('li', step.title || step.skill || step.action || 'Pemeriksaan'); if (step.params) entry.append(node('pre', JSON.stringify(step.params, null, 2))); steps.append(entry); }
      card.append(steps);
      if (item.planId && !item.duplicateTaskId) {
        card.dataset.planId = item.planId;
        card.append(node('p', 'Konfirmasi ini hanya berlaku untuk cakupan rencana di atas. Aksi berisiko tetap membutuhkan persetujuan khusus.'), action('Konfirmasi delegasi', async () => { await confirm(item.planId); }));
      }
      mount.append(card);
    }
  }
  function renderState() {
    const taskMount = byId('orchestration-tasks'), agentMount = byId('orchestration-agents');
    taskMount.replaceChildren(); agentMount.replaceChildren();
    if (!snapshot.tasks.length) taskMount.append(node('p', 'Belum ada tugas backend.'));
    for (const task of snapshot.tasks.slice().reverse()) {
      const card = node('article', undefined, 'orchestration-card');
      card.append(node('h4', task.title || task.id), node('p', (labels[task.status] || task.status) + ' · ' + (task.target || task.agentId || '') + ' · ' + task.id, 'orchestration-meta'));
      if (task.updatedAt) { const time = new Date(task.updatedAt); if (!Number.isNaN(time.valueOf())) card.append(node('small', 'Diperbarui ' + time.toLocaleString('id-ID', {timeZone:'Asia/Makassar'}) + ' WITA')); }
      if (task.escalationRound) card.append(node('p', 'Putaran analisis tambahan: ' + task.escalationRound + '/3'));
      if (task.summary) card.append(node('p', task.summary));
      if (task.checkpoint && task.checkpoint.stage) card.append(node('p', phases[task.checkpoint.stage] || task.checkpoint.stage, 'orchestration-meta'));
      for (const [connector, entry] of Object.entries(task.checkpoint && task.checkpoint.repair || {})) {
        if (entry.decision) card.append(node('p', connector + ' · Oracle: ' + entry.decision.action + ' · ' + entry.decision.reason));
        for (const attempt of entry.attempts || []) card.append(node('p', connector + ' · ' + attempt.action + ' · ' + attempt.state + ' · ' + attempt.operationId, 'orchestration-meta'));
      }
      if (task.checkpoint) { const detail = node('details'); detail.append(node('summary', 'Progres tersimpan'), node('pre', typeof task.checkpoint === 'string' ? task.checkpoint : JSON.stringify(task.checkpoint, null, 2))); card.append(detail); }
      if (task.evidence && (!Array.isArray(task.evidence) || task.evidence.length)) {
        const detail = node('details'); detail.append(node('summary', 'Bukti tugas ' + task.id));
        for (const evidence of Array.isArray(task.evidence) ? task.evidence : [task.evidence]) {
          detail.append(node('pre', typeof evidence === 'string' ? evidence : JSON.stringify(evidence, null, 2)));
          if (evidence && typeof evidence.url === 'string') { try { const url = new URL(evidence.url); if (['http:', 'https:'].includes(url.protocol)) { const link = node('a', 'Buka sumber bukti ↗'); link.href = url.href; link.target = '_blank'; link.rel = 'noopener noreferrer'; detail.append(link); } } catch {} }
        }
        card.append(detail);
      }
      if (task.status === 'paused') card.append(action('Lanjutkan tugas', () => resume(task.id)));
      else if (!terminal.has(task.status) && task.status !== 'awaiting_commander') card.append(action('Jeda tugas', () => pause(task.id)));
      if (!terminal.has(task.status)) card.append(action('Batalkan tugas', () => cancel(task.id)));
      taskMount.append(card);
    }
    for (const agent of snapshot.agents) {
      const card = node('div', undefined, 'orchestration-card'); card.append(node('h4', agent.label || agent.id), node('p', (agent.division || '') + ' · ' + (agent.enabled === false ? 'Standby' : agent.busy ? 'Bekerja' : 'Idle')));
      if (agent.factoryManaged) {
        card.append(node('p', 'Lv ' + (agent.progression?.level || 1) + '/999 · ' + (agent.progression?.xp || 0) + ' XP · ' + agent.preset));
        card.append(action('Kelola profil di Factory', () => { dialog.close(); byId('factory-open')?.click(); })); agentMount.append(card); continue;
      }
      const label = node('label', 'Preset '), select = node('select'); select.setAttribute('aria-label', 'Preset ' + (agent.label || agent.id));
      for (const preset of presets.filter(preset => agent.id === 'ceo' ? preset === 'dashboard-ceo-oracle' : preset !== 'dashboard-ceo-oracle')) { const option = node('option', preset); option.value = preset; select.append(option); }
      if (agent.preset && !presets.includes(agent.preset)) { const option = node('option', agent.preset); option.value = agent.preset; select.append(option); }
      select.value = agent.preset || presets[0]; select.disabled = Boolean(agent.busy); label.append(select);
      const save = action('Simpan preset', () => updateAgent(agent.id, {preset:select.value})); save.disabled = Boolean(agent.busy);
      const activation = action(agent.enabled === false ? 'Aktifkan agent' : 'Jadikan standby', () => updateAgent(agent.id, {enabled:agent.enabled === false})); activation.disabled = Boolean(agent.busy); activation.setAttribute('aria-label', (agent.enabled === false ? 'Aktifkan ' : 'Jadikan standby ') + (agent.label || agent.id));
      const controls = node('div', undefined, 'button-row'); controls.append(save, activation); card.append(label, controls); agentMount.append(card);
    }
    message('Worker aktif ' + snapshot.activeWorkers + '/' + snapshot.maxWorkers + ' · snapshot backend.');
  }
  function refresh() {
    if (refreshPending) return refreshPending;
    refreshPending = request('/state').then(data => {
      if (!data || !Array.isArray(data.agents) || !Array.isArray(data.tasks) || !Number.isInteger(data.activeWorkers) || !Number.isInteger(data.maxWorkers)) throw Error('Snapshot orkestrasi tidak valid.');
      snapshot = data; if (proposal && proposal.planId && Array.isArray(data.plans) && !data.plans.some(p => p.id === proposal.planId)) proposal = null; renderProposal(); renderState(); window.dispatchEvent(new CustomEvent('office-orchestration-state', {detail:data})); return data;
    }).catch(error => { message(error.message + (snapshot ? ' Tampilan mempertahankan snapshot sebelumnya.' : ''), true); throw error; }).finally(() => { refreshPending = null; });
    return refreshPending;
  }
  function open() {
    if (!dialog.open) { opener = d.activeElement; dialog.showModal(); byId('orchestration-close').focus(); }
    refresh().catch(() => {});
    if (!polling) polling = setInterval(() => { if (dialog.open && !d.hidden) refresh().catch(() => {}); }, 4000);
  }
  async function plan(prompt) {
    const data = await request('/plan', 'POST', {prompt});
    if (!data || typeof data.reply !== 'string' || !Array.isArray(data.steps)) throw Error('Rencana CEO tidak valid.');
    proposal = data; renderProposal(); if (data.planId || data.duplicateTaskId) open(); return data;
  }
  async function confirm(planId) { const data = await request('/plans/' + encodeURIComponent(planId) + '/confirm', 'POST', {}); if (proposal && proposal.planId === planId) { proposal = null; renderProposal(); } await refresh(); return data; }
  async function cancel(taskId) { const data = await request('/tasks/' + encodeURIComponent(taskId) + '/cancel', 'POST', {}); await refresh(); return data; }
  async function pause(taskId) { const data = await request('/tasks/' + encodeURIComponent(taskId) + '/pause', 'POST', {}); await refresh(); return data; }
  async function resume(taskId) { const data = await request('/tasks/' + encodeURIComponent(taskId) + '/resume', 'POST', {}); await refresh(); return data; }
  async function updateAgent(id, options) {
    const changes = {};
    if (typeof options.preset === 'string') changes.preset = options.preset;
    if (typeof options.enabled === 'boolean') changes.enabled = options.enabled;
    if (!Object.keys(changes).length) throw Error('Pilih perubahan preset atau standby agent.');
    const data = await request('/agents/' + encodeURIComponent(id), 'PATCH', changes); await refresh(); return data;
  }
  byId('orchestration-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('keydown', event => { if (event.key === 'Escape') event.stopPropagation(); });
  dialog.addEventListener('close', () => { clearInterval(polling); polling = null; if (opener && opener.isConnected) opener.focus(); });
  byId('orchestration-refresh').addEventListener('click', () => refresh().catch(() => {}));
  const launcher = action('Pekerjaan Hermes', open); launcher.id = 'orchestration-open'; launcher.setAttribute('aria-haspopup', 'dialog'); launcher.setAttribute('aria-controls', dialog.id);
  byId('command-panel').querySelector('.command-head').after(launcher);
  window.OfficeOrchestration = Object.freeze({plan, confirm, refresh, cancel, pause, resume, updateAgent, open, get snapshot() { return snapshot; }});
})();
