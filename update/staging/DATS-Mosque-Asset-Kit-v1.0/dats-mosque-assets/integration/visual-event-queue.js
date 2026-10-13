/* Visual-only queue. Never call this from an awaited backend job dependency. */
(function (global) {
  'use strict';
  class VisualEventQueue {
    constructor({ limit = 200, ttlMs = 60000 } = {}) {
      if (!Number.isInteger(limit) || limit < 1 || !Number.isFinite(ttlMs) || ttlMs < 1) throw new Error('Invalid visual queue limits');
      this.limit = limit; this.ttlMs = ttlMs; this.pending = new Map(); this.dropped = 0;
    }
    push(event, receivedAt = Date.now()) {
      if (!event || !event.eventId || !event.type) return false;
      // Per-agent task status collapses to the most recent received state.
      // Prayer start/end share one key so an ended prayer cannot remain queued as active.
      const key = event.type.startsWith('prayer.') ? 'prayer' : (event.agentId || event.eventId);
      this.pending.delete(key);
      this.pending.set(key, { ...event, receivedAt });
      while (this.pending.size > this.limit) { this.pending.delete(this.pending.keys().next().value); this.dropped++; }
      return true;
    }
    drain(maxPerFrame = 4, now = Date.now()) {
      if (!Number.isInteger(maxPerFrame) || maxPerFrame < 0) throw new Error('Invalid drain budget');
      const result = [];
      for (const [key, event] of this.pending) {
        if (now - event.receivedAt > this.ttlMs) { this.pending.delete(key); this.dropped++; continue; }
        if (result.length >= maxPerFrame) break;
        this.pending.delete(key); result.push(event);
      }
      return result;
    }
    clear() { this.pending.clear(); }
  }
  global.DatsVisualEventQueue = VisualEventQueue;
})(window);
