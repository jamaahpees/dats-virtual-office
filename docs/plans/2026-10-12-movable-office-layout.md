# DATS Movable Office Layout Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use godmode:task-runner to implement this plan task-by-task.

**Goal:** Add "Mode Tata Letak" (Interactive Layout Mode) to DATS Virtual Office, allowing all 3D desks, furniture, and assets to be displaced (X/Z), elevated/lowered (move up/down Y), rotated (yaw Y), removed/hidden, restored, and saved/exported/imported with full persistence.

**Architecture:** A modular `OfficeLayoutManager` within `dist/assets/office-layout.js` (and wired into `dist/assets/office.js`, `dist/viewer.js`, and `dist/app.js`). It registers every scene object into a movable catalog with default coordinates, tracks custom overrides, updates agent home anchors and navigation obstacles when desks/furniture move, and persists transforms in `localStorage` (`dats-3d-layout-v1`) with JSON export/import and default reset. A HUD floating panel provides dedicated transform buttons (Geser X/Z, Naik +Y, Turun -Y, Putar Rotasi Y, Hapus/Sembunyikan Aset, Simpan, Reset) and ground-plane drag selection.

**Tech Stack:** Three.js r128, buildless ES modules, Node.js `node:test`, HTML5/CSS3 HUD overlay.

---

### Task 1: Add Layout Manager Unit & Integration Tests

**Files:**
- Create: `tests/office-layout.test.cjs`
- Reference: `tests/exterior-office.test.cjs`, `dist/assets/office.js`

**Step 1: Write failing tests**
- Verify registry tracks all desks (CEO + 9 staff) and key furniture (`mission-terminal`, `approval-terminal`, `archive`, `scheduler`, `briefing`, `server`, `coffee`, `incubator`, `lockers`, `planters`).
- Verify displacement: moving object by `(dx, dy, dz)` changes `object.position`.
- Verify vertical adjustment: "move up increase" (`dy > 0`) and "move down decrease" (`dy < 0`).
- Verify rotation: rotate modifies `object.rotation.y`.
- Verify remove/hide asset: sets `object.visible = false` and removes collision from obstacles.
- Verify restore asset: restores `object.visible = true`.
- Verify persistence & schema validation: serializes transforms to valid JSON, saves/restores from storage, and resets to defaults.
- Verify agent home repositioning: moving a desk updates `agent.home` so return routes target the new location.

**Step 2: Run test to verify failure**
Run: `node --test tests/office-layout.test.cjs`
Expected: FAIL (module `office-layout.js` does not exist yet).

---

### Task 2: Implement `dist/assets/office-layout.js` Core Engine

**Files:**
- Create: `dist/assets/office-layout.js`

**Step 1: Implement `OfficeLayoutManager`**
- `register(id, name, group, category, options)`: stores initial `(x, y, z, rotY, visible)`.
- `move(id, dx, dy, dz)`: updates local position, clamps bounds to court limits `[-30..30, -2..15, -15..30]`.
- `elevate(id, deltaY)`: moves object up (`+deltaY`) or down (`-deltaY`).
- `rotate(id, deltaRad)`: rotates around Y axis (e.g. `±15°` or `±Math.PI/12`).
- `remove(id)`: hides object (`visible = false`), flags override, notifies obstacle update.
- `restore(id)`: unhides object (`visible = true`).
- `getOverrides()` / `applyOverrides(data)`: loads transforms onto 3D objects.
- `saveToStorage()` / `loadFromStorage()`: uses `dats-3d-layout-v1`.
- `resetDefaults()`: restores all objects to initial procedural coordinates.
- `exportJSON()` / `importJSON(jsonString)`: validates schema and returns exportable payload.

**Step 2: Run test to verify passes**
Run: `node --test tests/office-layout.test.cjs`
Expected: PASS.

---

### Task 3: Wire Layout Engine into `dist/assets/office.js` and `dist/viewer.js`

**Files:**
- Modify: `dist/assets/office.js`
- Modify: `dist/viewer.js`

**Step 1: Connect `office.js`**
- Import `OfficeLayoutManager`.
- Register all stations, briefing table, server rack, coffee bar, incubator, lockers, pots, and agent desks during initialization.
- Connect layout overrides on initial load so desks and furniture render at configured positions.
- When an agent desk is displaced, update `agent.home` and recalculate `obstacles`.
- Expose `office.layoutManager` on returned office API.

**Step 2: Connect `viewer.js`**
- Expose layout API through `createViewer()`:
  - `setLayoutMode(enabled)`
  - `selectMovable(id)`
  - `moveSelected(dx, dy, dz)`
  - `elevateSelected(deltaY)`
  - `rotateSelected(deltaRad)`
  - `removeSelected()`
  - `restoreObject(id)`
  - `resetLayout()`
  - `saveLayout()`
  - `getMovableList()`
- Add selection visual indicator (`THREE.BoxHelper` or highlight ring) around the currently selected movable object.
- When layout mode is active, clicking any movable mesh selects it in the layout editor instead of executing normal action clicks.
- Add pointer ground-plane drag in layout mode for direct displacement move.

**Step 3: Run existing office and layout tests**
Run: `node --test tests/office-layout.test.cjs tests/exterior-office.test.cjs tests/office-core.test.cjs`
Expected: PASS.

---

### Task 4: Add HUD UI & Keyboard Controls in `dist/index.html`, `dist/app.js`, `dist/style.css`

**Files:**
- Modify: `dist/index.html`
- Modify: `dist/app.js`
- Modify: `dist/style.css`

**Step 1: HTML markup in `dist/index.html`**
- Add "Mode Tata Letak" toggle button inside `.viewer-tools-menu` and as a shortcut button in `#base-toolbar`.
- Add `#layout-panel` floating controls:
  - Object selector `<select id="layout-object-select">`.
  - Movement directional pad: Geser (Maju ↑, Mundur ↓, Kiri ←, Kanan →).
  - Vertical controls: **Naik (+Y)** and **Turun (-Y)** buttons.
  - Rotation controls: **Putar ↶** and **Putar ↷** buttons (15° increments).
  - Action buttons: **Hapus Aset** (Remove), **Pulihkan Semua** (Restore), **Simpan Tata Letak** (Save), **Reset Default**, **Ekspor JSON**, **Impor JSON**.
  - Status display: coordinates indicator `X, Y, Z, Rot`.

**Step 2: Interactivity in `dist/app.js`**
- Toggle Layout Mode: updates viewer mode, shows/hides `#layout-panel`, disables conflicting camera orbit clicks during drag.
- Keyboard shortcuts when Layout Mode is active:
  - Arrow keys: move X/Z.
  - `PageUp` / `KeyE`: move up (increase Y).
  - `PageDown` / `KeyQ`: move down (decrease Y).
  - `KeyR`: rotate Y.
  - `Delete` / `Backspace`: remove/hide selected asset.
- Wire Save, Reset, Export (download `dats-office-layout.json`), and Import (file picker).

**Step 3: Styling in `dist/style.css`**
- Style `#layout-panel` with DATS cyber-industrial theme (glassmorphic dark background, cyan borders, gold highlights).
- Responsive positioning for desktop and mobile viewports.

---

### Task 5: Register in `scripts/test.cjs` & Run Full Suite Verification

**Files:**
- Modify: `scripts/test.cjs`
- Reference: `docs/plans/2026-10-12-movable-office-layout.md`

**Step 1: Add `tests/office-layout.test.cjs` to `scripts/test.cjs`**
- Ensure both Node test runner and overall validation run cleanly.

**Step 2: Run verification**
Run: `node scripts/test.cjs`
Expected: PASS all tests (0 failures).

---

### Task 6: Commit and Record Delivery

**Step 1: Review git diff**
Run: `git status --porcelain`

**Step 2: Commit**
```bash
git add dist/assets/office-layout.js dist/assets/office.js dist/viewer.js dist/index.html dist/app.js dist/style.css dist/assets/mosque/materials/ tests/office-layout.test.cjs scripts/test.cjs docs/plans/2026-10-12-movable-office-layout.md
git commit -m "feat(office): mode tata letak interaktif, movable objects, rotasi, elevasi, dan sinkronisasi material masjid"
```
