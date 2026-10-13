(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.DatsOfficeAnimation = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const ZONE = 'Asia/Makassar';
  const DEFAULTS = Object.freeze({ maxQueued: 80, maxConcurrent: 4,
    maxAgeMs: 15000, dedupLimit: 2000, frameBudgetMs: 2,
    durations: { working: 900, reporting: 1800, meeting: 1600, idle: 600, attention: 1000 } });
  const TYPES = Object.freeze({ 'task.started': 'working', 'task.completed': 'reporting',
    'task.failed': 'attention', 'task.blocked': 'attention', 'task.escalated': 'reporting',
    'meeting.started': 'meeting', 'agent.idle': 'idle' });
  const monotonic = () => typeof performance !== 'undefined' ? performance.now() : Date.now();

  function makassarTime(epochMs = Date.now()) {
    if (!Number.isFinite(epochMs)) throw new Error('invalid-clock');
    const date = new Date(epochMs);
    const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {
      timeZone: ZONE, year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'
    }).formatToParts(date).map(p => [p.type, p.value]));
    const hour = Number(parts.hour), minute = Number(parts.minute);
    return { timezone: ZONE, label: 'WITA · GMT+8', date: `${parts.year}-${parts.month}-${parts.day}`,
      time: `${parts.hour}:${parts.minute}:${parts.second}`, hour, minute,
      phase: hour < 5 || hour >= 19 ? 'night' : hour < 8 ? 'dawn' : hour < 17 ? 'day' : 'dusk',
      dayFraction: (hour * 3600 + minute * 60 + Number(parts.second)) / 86400 };
  }

  class OfficeClock {
    constructor(wallNow = () => Date.now()) { this.wallNow = wallNow; this.offsetMs = 0; this.source = 'device'; }
    // Server timestamp must be response-generation time from a trusted backend.
    sync(serverTime, sentAtMs, receivedAtMs) {
      const serverMs = typeof serverTime === 'number' ? serverTime : Date.parse(serverTime);
      if (!Number.isFinite(serverMs) || !Number.isFinite(sentAtMs) || !Number.isFinite(receivedAtMs) ||
          receivedAtMs < sentAtMs || receivedAtMs - sentAtMs > 10000) return false;
      this.offsetMs = serverMs + (receivedAtMs - sentAtMs) / 2 - receivedAtMs;
      this.source = 'server-estimate'; return true;
    }
    now() { return this.wallNow() + this.offsetMs; }
    read() { return { ...makassarTime(this.now()), source: this.source }; }
  }

  class AnimationQueue {
    constructor(options = {}) {
      this.config = { ...DEFAULTS, ...options, durations: { ...DEFAULTS.durations, ...options.durations } };
      for (const k of ['maxQueued', 'maxConcurrent', 'maxAgeMs', 'dedupLimit', 'frameBudgetMs']) {
        if (!Number.isFinite(this.config[k]) || this.config[k] <= 0) throw new Error('invalid-animation-config');
      }
      if (!Number.isInteger(this.config.maxQueued) || !Number.isInteger(this.config.maxConcurrent) ||
          !Number.isInteger(this.config.dedupLimit)) throw new Error('invalid-animation-config');
      for (const value of Object.values(this.config.durations)) if (!Number.isFinite(value) || value <= 0) throw new Error('invalid-duration');
      this.wallNow = options.wallNow || (() => Date.now());
      this.onFrame = options.onFrame || (() => {});
      this.pending = []; this.active = new Map(); this.seen = new Set(); this.states = new Map();
      this.visible = true; this.reducedMotion = Boolean(options.reducedMotion);
      this.metrics = { dropped: 0, coalesced: 0, errors: 0, finished: 0 };
    }
    // State is a normalized projection from canonical backend state, never derived from animations.
    syncStates(rows) {
      const next = new Map();
      for (const row of rows) if (typeof row.agentId === 'string')
        next.set(row.agentId, { status: row.status, taskId: row.taskId || null });
      this.states = next;
    }
    stateOf(agentId) { return { ...(this.states.get(agentId) || { status: 'unknown', taskId: null }) }; }
    setVisible(value) {
      this.visible = Boolean(value);
      if (!this.visible) { this.metrics.dropped += this.pending.length + this.active.size; this.pending = []; this.active.clear(); }
    }
    setReducedMotion(value) { this.reducedMotion = Boolean(value); if (value) this.active.clear(); }
    enqueue(event) {
      const kind = TYPES[event?.type], at = typeof event?.at === 'number' ? event.at : Date.parse(event?.at);
      if (!kind || typeof event.id !== 'string' || !event.id || event.id.length > 200 ||
          typeof event.agentId !== 'string' || !event.agentId || event.agentId.length > 100 ||
          !Number.isFinite(at) || at > this.wallNow() + 30000 || this.wallNow() - at > this.config.maxAgeMs) {
        this.metrics.dropped++; return false;
      }
      if (this.seen.has(event.id)) return false;
      this.seen.add(event.id);
      if (this.seen.size > this.config.dedupLimit) this.seen.delete(this.seen.values().next().value);
      if (!this.visible) { this.metrics.dropped++; return false; }
      // Copy only display metadata. No commands, raw logs or user messages enter the animation queue.
      const item = { id: event.id, agentId: event.agentId, taskId: event.taskId || null, kind, at };
      const oldLength = this.pending.length;
      this.pending = this.pending.filter(p => !(p.agentId === item.agentId &&
        (p.kind === kind || (item.taskId && p.taskId === item.taskId))));
      this.metrics.coalesced += oldLength - this.pending.length;
      if (this.pending.length >= this.config.maxQueued) { this.pending.shift(); this.metrics.dropped++; }
      this.pending.push(item); return true;
    }
    validForCurrentState(item) {
      const state = this.states.get(item.agentId);
      if (item.kind === 'working') return state?.status === 'running' && state.taskId === item.taskId;
      if (item.kind === 'idle') return state?.status === 'idle';
      return true;
    }
    emit(frame) {
      try { this.onFrame(frame); } catch (_) { this.metrics.errors++; }
    }
    // Call from the existing render loop with monotonic RAF time. Never await this from task execution.
    tick(frameTime = monotonic()) {
      if (!this.visible || !Number.isFinite(frameTime)) return;
      const wallTime = this.wallNow(), started = monotonic();
      this.pending = this.pending.filter(item => {
        const keep = wallTime - item.at <= this.config.maxAgeMs && this.validForCurrentState(item);
        if (!keep) this.metrics.dropped++;
        return keep;
      });
      for (const [agentId, active] of this.active) {
        if (!this.validForCurrentState(active.item)) { this.active.delete(agentId); continue; }
        const progress = Math.max(0, Math.min(1, (frameTime - active.startedAt) / active.duration));
        this.emit({ ...active.item, progress, finished: progress === 1, canonicalState: this.stateOf(agentId) });
        if (progress === 1) { this.active.delete(agentId); this.metrics.finished++; }
        if (monotonic() - started >= this.config.frameBudgetMs) return;
      }
      while (this.active.size < this.config.maxConcurrent && this.pending.length) {
        const index = this.pending.findIndex(item => !this.active.has(item.agentId));
        if (index < 0) break;
        const item = this.pending.splice(index, 1)[0];
        const duration = this.reducedMotion ? 0 : this.config.durations[item.kind];
        if (duration) this.active.set(item.agentId, { item, startedAt: frameTime, duration });
        else this.metrics.finished++;
        this.emit({ ...item, progress: duration ? 0 : 1, finished: !duration, canonicalState: this.stateOf(item.agentId) });
        if (monotonic() - started >= this.config.frameBudgetMs) return;
      }
    }
    stats() { return { pending: this.pending.length, active: this.active.size, ...this.metrics }; }
  }
  return { AnimationQueue, OfficeClock, makassarTime, DEFAULTS };
});
