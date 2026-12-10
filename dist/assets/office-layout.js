function defaultStorage() {
  try {
    return typeof localStorage !== 'undefined' ? localStorage : null;
  } catch {
    return null;
  }
}

// DATS Virtual Office - Interactive Office Layout Manager
// Manages movable objects, displacement, rotation, vertical elevation, removal/hiding,
// and localStorage persistence for the 3D court environment.

export class OfficeLayoutManager {
  constructor(options = {}) {
    this.storageKey = options.storageKey || 'dats-3d-layout-v1';
    this.storage = options.storage || defaultStorage();
    this.items = new Map(); // id -> item metadata & 3D reference
    this.bounds = options.bounds || {
      minX: -35,
      maxX: 35,
      minY: -2,
      maxY: 20,
      minZ: -25,
      maxZ: 35
    };
    this.onChangeCallbacks = new Set();
  }

  onChange(fn) {
    if (typeof fn === 'function') {
      this.onChangeCallbacks.add(fn);
      return () => this.onChangeCallbacks.delete(fn);
    }
  }

  notifyChange(id) {
    const item = id ? this.items.get(id) : null;
    for (const fn of this.onChangeCallbacks) {
      try {
        fn(id, item);
      } catch (e) {
        console.error('Error in layout change callback:', e);
      }
    }
  }

  register(id, spec) {
    if (!id || !spec || !spec.group) return;
    const g = spec.group;
    const initial = {
      x: g.position.x,
      y: g.position.y,
      z: g.position.z,
      rotY: g.rotation.y,
      scale: { x: g.scale.x, y: g.scale.y, z: g.scale.z },
      visible: g.visible !== false
    };

    this.items.set(id, {
      id,
      name: spec.name || id,
      category: spec.category || 'furniture',
      space: spec.space || 'office-local',
      bounds: spec.bounds || this.bounds,
      agentId: spec.agentId || null,
      group: g,
      initial,
      current: { ...initial },
      initialBounds: spec.initialBounds ? [...spec.initialBounds] : null
    });
  }

  getItem(id) {
    const item = this.items.get(id);
    if (!item) return null;
    return {
      id: item.id,
      name: item.name,
      category: item.category,
      space: item.space,
      agentId: item.agentId,
      position: {
        x: item.group.position.x,
        y: item.group.position.y,
        z: item.group.position.z
      },
      scale: { x: item.group.scale.x, y: item.group.scale.y, z: item.group.scale.z },
      rotationY: item.group.rotation.y,
      visible: item.group.visible,
      isModified: this.isModified(id)
    };
  }

  getMovableList() {
    return Array.from(this.items.values()).map(item => ({
      id: item.id,
      name: item.name,
      category: item.category,
      space: item.space,
      agentId: item.agentId,
      visible: item.group.visible,
      position: {
        x: item.group.position.x,
        y: item.group.position.y,
        z: item.group.position.z
      },
      scale: { x: item.group.scale.x, y: item.group.scale.y, z: item.group.scale.z },
      rotationY: item.group.rotation.y,
      isModified: this.isModified(item.id)
    }));
  }

  isModified(id) {
    const item = this.items.get(id);
    if (!item) return false;
    const { initial } = item;
    const g = item.group;
    const eps = 0.001;
    return (
      Math.abs(g.position.x - initial.x) > eps ||
      Math.abs(g.position.y - initial.y) > eps ||
      Math.abs(g.position.z - initial.z) > eps ||
      Math.abs(g.rotation.y - initial.rotY) > eps ||
      Math.abs(g.scale.x - initial.scale.x) > eps ||
      Math.abs(g.scale.y - initial.scale.y) > eps ||
      Math.abs(g.scale.z - initial.scale.z) > eps ||
      g.visible !== initial.visible
    );
  }

  clamp(val, min, max) {
    return Math.max(min, Math.min(max, val));
  }

  move(id, dx = 0, dy = 0, dz = 0) {
    if (![dx, dy, dz].every(Number.isFinite)) return false;
    const item = this.items.get(id);
    if (!item) return false;
    const g = item.group;
    g.position.x = this.clamp(g.position.x + dx, item.bounds.minX, item.bounds.maxX);
    g.position.y = this.clamp(g.position.y + dy, item.bounds.minY, item.bounds.maxY);
    g.position.z = this.clamp(g.position.z + dz, item.bounds.minZ, item.bounds.maxZ);
    item.current.x = g.position.x;
    item.current.y = g.position.y;
    item.current.z = g.position.z;
    this.notifyChange(id);
    return true;
  }

  setPosition(id, x, y, z) {
    if (![x, y, z].every(Number.isFinite)) return false;
    const item = this.items.get(id);
    if (!item) return false;
    const g = item.group;
    g.position.x = this.clamp(x, item.bounds.minX, item.bounds.maxX);
    g.position.y = this.clamp(y, item.bounds.minY, item.bounds.maxY);
    g.position.z = this.clamp(z, item.bounds.minZ, item.bounds.maxZ);
    item.current.x = g.position.x;
    item.current.y = g.position.y;
    item.current.z = g.position.z;
    this.notifyChange(id);
    return true;
  }

  elevate(id, deltaY = 0) {
    return this.move(id, 0, deltaY, 0);
  }

  rotate(id, deltaRad = 0) {
    if (!Number.isFinite(deltaRad)) return false;
    const item = this.items.get(id);
    if (!item) return false;
    const g = item.group;
    g.rotation.y = (g.rotation.y + deltaRad) % (Math.PI * 2);
    item.current.rotY = g.rotation.y;
    this.notifyChange(id);
    return true;
  }

  setRotation(id, rotY) {
    if (!Number.isFinite(rotY)) return false;
    const item = this.items.get(id);
    if (!item) return false;
    const g = item.group;
    g.rotation.y = rotY % (Math.PI * 2);
    item.current.rotY = g.rotation.y;
    this.notifyChange(id);
    return true;
  }

  setScale(id, x, y = x, z = x) {
    if (![x, y, z].every(value => Number.isFinite(value) && value >= 0.01 && value <= 100)) return false;
    const item = this.items.get(id);
    if (!item) return false;
    item.group.scale.set(x, y, z);
    item.current.scale = { x, y, z };
    this.notifyChange(id);
    return true;
  }

  setUniformScale(id, scalar) {
    return this.setScale(id, scalar, scalar, scalar);
  }

  remove(id) {
    const item = this.items.get(id);
    if (!item) return false;
    item.group.visible = false;
    item.current.visible = false;
    this.notifyChange(id);
    return true;
  }

  restore(id) {
    const item = this.items.get(id);
    if (!item) return false;
    item.group.visible = true;
    item.current.visible = true;
    this.notifyChange(id);
    return true;
  }

  restoreAll() {
    for (const [id, item] of this.items) {
      item.group.visible = true;
      item.current.visible = true;
    }
    this.notifyChange();
    return true;
  }

  resetItem(id) {
    const item = this.items.get(id);
    if (!item) return false;
    const { initial } = item;
    item.group.position.set(initial.x, initial.y, initial.z);
    item.group.rotation.y = initial.rotY;
    item.group.scale.set(initial.scale.x, initial.scale.y, initial.scale.z);
    item.group.visible = initial.visible;
    item.current = { ...initial };
    this.notifyChange(id);
    return true;
  }

  resetDefaults() {
    for (const [id, item] of this.items) {
      const { initial } = item;
      item.group.position.set(initial.x, initial.y, initial.z);
      item.group.rotation.y = initial.rotY;
      item.group.scale.set(initial.scale.x, initial.scale.y, initial.scale.z);
      item.group.visible = initial.visible;
      item.current = { ...initial };
    }
    try {
      if (this.storage) this.storage.removeItem(this.storageKey);
    } catch {}
    this.notifyChange();
    return true;
  }

  exportPayload() {
    const payload = {
      version: 1,
      timestamp: new Date().toISOString(),
      items: {}
    };

    for (const [id, item] of this.items) {
      const g = item.group;
      payload.items[id] = {
        x: Number(g.position.x.toFixed(3)),
        y: Number(g.position.y.toFixed(3)),
        z: Number(g.position.z.toFixed(3)),
        rotY: Number(g.rotation.y.toFixed(3)),
        scale: { x: Number(g.scale.x.toFixed(4)), y: Number(g.scale.y.toFixed(4)), z: Number(g.scale.z.toFixed(4)) },
        visible: g.visible !== false
      };
    }
    return payload;
  }

  exportJSON() {
    return JSON.stringify(this.exportPayload(), null, 2);
  }

  importPayload(data) {
    if (!data || typeof data !== 'object' || !data.items) return false;
    const items = data.items;
    let count = 0;

    for (const [id, spec] of Object.entries(items)) {
      const item = this.items.get(id);
      if (!item) continue;
      const g = item.group;
      if (Number.isFinite(spec.x)) g.position.x = this.clamp(spec.x, item.bounds.minX, item.bounds.maxX);
      if (Number.isFinite(spec.y)) g.position.y = this.clamp(spec.y, item.bounds.minY, item.bounds.maxY);
      if (Number.isFinite(spec.z)) g.position.z = this.clamp(spec.z, item.bounds.minZ, item.bounds.maxZ);
      if (Number.isFinite(spec.rotY)) g.rotation.y = spec.rotY % (Math.PI * 2);
      if (spec.scale && [spec.scale.x, spec.scale.y, spec.scale.z].every(value => Number.isFinite(value) && value >= 0.01 && value <= 100)) g.scale.set(spec.scale.x, spec.scale.y, spec.scale.z);
      if (typeof spec.visible === 'boolean') g.visible = spec.visible;

      item.current = {
        x: g.position.x,
        y: g.position.y,
        z: g.position.z,
        rotY: g.rotation.y,
        scale: { x: g.scale.x, y: g.scale.y, z: g.scale.z },
        visible: g.visible
      };
      count++;
    }

    this.notifyChange();
    return count > 0;
  }

  importJSON(jsonString) {
    try {
      const data = JSON.parse(jsonString);
      return this.importPayload(data);
    } catch (e) {
      console.error('Invalid layout JSON:', e);
      return false;
    }
  }

  saveToStorage() {
    if (!this.storage) return false;
    try {
      const payload = this.exportPayload();
      this.storage.setItem(this.storageKey, JSON.stringify(payload));
      return true;
    } catch (e) {
      console.error('Failed to save layout to storage:', e);
      return false;
    }
  }

  loadFromStorage() {
    if (!this.storage) return false;
    try {
      const raw = this.storage.getItem(this.storageKey);
      if (!raw) return false;
      return this.importJSON(raw);
    } catch (e) {
      console.error('Failed to load layout from storage:', e);
      return false;
    }
  }

  // Mosque is loaded asynchronously after the initial office layout restore.
  loadItemFromStorage(id) {
    if (!this.storage || !this.items.has(id)) return false;
    try {
      const data = JSON.parse(this.storage.getItem(this.storageKey));
      const spec = data?.items?.[id];
      return spec ? this.importPayload({ version: 1, items: { [id]: spec } }) : false;
    } catch { return false; }
  }
}
