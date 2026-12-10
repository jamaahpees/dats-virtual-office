const fs = require('fs');
const assert = require('node:assert/strict');
const path = require('node:path');
const THREE = require('three');

const noop = () => {};
const gradient = { addColorStop: noop };
const ctx = new Proxy({ measureText: t => ({ width: t.length * 12 }), createLinearGradient: () => gradient, createRadialGradient: () => gradient }, { get: (o, k) => o[k] || noop, set: (o, k, v) => (o[k] = v, true) });
global.document = { createElement: () => ({ width: 0, height: 0, getContext: () => ctx }) };

const importSource = async source => import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));

(async () => {
  const layoutModulePath = path.join(__dirname, '../dist/assets/office-layout.js');
  const layoutSource = fs.readFileSync(layoutModulePath, 'utf8');
  const { OfficeLayoutManager } = await importSource(layoutSource);
  assert.ok(OfficeLayoutManager, 'OfficeLayoutManager must be exported');

  // 1. Mock storage
  const mockStorage = new Map();
  const storageAdapter = {
    getItem: k => (mockStorage.has(k) ? mockStorage.get(k) : null),
    setItem: (k, v) => mockStorage.set(k, String(v)),
    removeItem: k => mockStorage.delete(k)
  };

  const manager = new OfficeLayoutManager({ storage: storageAdapter, storageKey: 'dats-3d-layout-v1' });

  // 2. Test registration
  const deskGroup = new THREE.Group();
  deskGroup.position.set(-12, 0, 5);
  deskGroup.rotation.y = 0;
  deskGroup.visible = true;

  const terminalGroup = new THREE.Group();
  terminalGroup.position.set(-7, 0, -4);
  terminalGroup.rotation.y = Math.PI / 4;
  terminalGroup.visible = true;

  manager.register('desk-vps', {
    name: 'VPS Ops Desk',
    group: deskGroup,
    category: 'desk',
    agentId: 'vps_ops',
    initialBounds: [-14.5, -9.5, 3.75, 6.3]
  });

  manager.register('mission-terminal', {
    name: 'Mission Terminal',
    group: terminalGroup,
    category: 'terminal',
    initialBounds: [-9.3, -4.7, -5, -3]
  });

  assert.equal(manager.getMovableList().length, 2, 'Should register 2 movable items');
  const deskItem = manager.getItem('desk-vps');
  assert.ok(deskItem, 'desk-vps item must be retrievable');
  assert.equal(deskItem.name, 'VPS Ops Desk');

  // 3. Test displacement move (dx, dy, dz)
  manager.move('desk-vps', 2, 0, -1);
  assert.equal(deskGroup.position.x, -10, 'deskGroup.position.x moved by +2');
  assert.equal(deskGroup.position.z, 4, 'deskGroup.position.z moved by -1');

  // 4. Test vertical elevation (move up increase, move down decrease)
  manager.elevate('desk-vps', 0.5);
  assert.equal(deskGroup.position.y, 0.5, 'elevate +0.5 increases Y');
  manager.elevate('desk-vps', -0.2);
  assert.equal(Math.round(deskGroup.position.y * 10) / 10, 0.3, 'elevate -0.2 decreases Y');

  // 5. Test rotation (yaw around Y axis)
  manager.rotate('desk-vps', Math.PI / 6);
  assert.equal(Math.round(deskGroup.rotation.y * 100) / 100, Math.round((Math.PI / 6) * 100) / 100, 'rotate increases rotation.y');
  assert.equal(manager.setUniformScale('desk-vps', 1.5), true, 'uniform scalar scale applies');
  assert.deepEqual([deskGroup.scale.x,deskGroup.scale.y,deskGroup.scale.z],[1.5,1.5,1.5]);
  assert.equal(manager.setScale('desk-vps',0),false,'scale below minimum is rejected');
  assert.equal(manager.setScale('desk-vps',101),false,'scale above maximum is rejected');

  // 6. Test remove / hide asset
  manager.remove('desk-vps');
  assert.equal(deskGroup.visible, false, 'removed object is hidden');
  assert.equal(manager.getItem('desk-vps').visible, false);

  // 7. Test restore asset
  manager.restore('desk-vps');
  assert.equal(deskGroup.visible, true, 'restored object is visible');
  assert.equal(manager.getItem('desk-vps').visible, true);

  // 8. Test persistence: saveToStorage and loadFromStorage
  manager.move('mission-terminal', 1, 0.2, 3);
  manager.rotate('mission-terminal', 0.5);
  manager.setScale('mission-terminal', .5, 1.25, 2);
  manager.remove('desk-vps');
  const saved = manager.saveToStorage();
  assert.ok(saved, 'saveToStorage returns true');
  assert.ok(mockStorage.has('dats-3d-layout-v1'), 'localStorage has layout key');

  // Create new manager instance and load
  const manager2 = new OfficeLayoutManager({ storage: storageAdapter, storageKey: 'dats-3d-layout-v1' });
  const deskGroup2 = new THREE.Group();
  deskGroup2.position.set(-12, 0, 5);
  const terminalGroup2 = new THREE.Group();
  terminalGroup2.position.set(-7, 0, -4);
  terminalGroup2.rotation.y = Math.PI / 4;

  manager2.register('desk-vps', { name: 'VPS Desk', group: deskGroup2, category: 'desk' });
  manager2.register('mission-terminal', { name: 'Terminal', group: terminalGroup2, category: 'terminal' });

  const loaded = manager2.loadFromStorage();
  assert.ok(loaded, 'loadFromStorage returns true');
  assert.equal(deskGroup2.visible, false, 'loaded desk-vps visibility is false');
  assert.equal(terminalGroup2.position.x, -6, 'loaded terminal x is displaced');
  assert.equal(terminalGroup2.position.y, 0.2, 'loaded terminal y elevated');
  assert.equal(terminalGroup2.position.z, -1, 'loaded terminal z displaced');
  assert.deepEqual([terminalGroup2.scale.x,terminalGroup2.scale.y,terminalGroup2.scale.z],[.5,1.25,2],'saved nonuniform scale restores');

  // 9. Test export and import JSON
  const exportedJSON = manager2.exportJSON();
  const parsed = JSON.parse(exportedJSON);
  assert.equal(parsed.version, 1);
  assert.ok(parsed.items['desk-vps']);
  assert.equal(parsed.items['desk-vps'].visible, false);
  assert.deepEqual(parsed.items['mission-terminal'].scale,{x:.5,y:1.25,z:2});

  // Reset manager2 to default
  manager2.resetDefaults();
  assert.equal(deskGroup2.visible, true, 'resetDefaults restores visibility');
  assert.equal(deskGroup2.position.x, -12, 'resetDefaults restores original X');
  assert.equal(deskGroup2.position.y, 0, 'resetDefaults restores original Y');
  assert.equal(deskGroup2.position.z, 5, 'resetDefaults restores original Z');
  assert.deepEqual([deskGroup2.scale.x,deskGroup2.scale.y,deskGroup2.scale.z],[1,1,1],'resetDefaults restores original scale');

  // Import JSON back into manager2
  const imported = manager2.importJSON(exportedJSON);
  assert.ok(imported, 'importJSON succeeds');
  assert.equal(deskGroup2.visible, false, 'imported state reflects removed desk');
  assert.equal(terminalGroup2.position.x, -6, 'imported state reflects displaced terminal');

  // 10. Bounds clamping
  manager2.move('mission-terminal', 500, 500, 500);
  assert.ok(terminalGroup2.position.x <= 35, 'X clamped to maximum boundary');
  assert.ok(terminalGroup2.position.y <= 20, 'Y clamped to maximum height');
  assert.ok(terminalGroup2.position.z <= 35, 'Z clamped to maximum boundary');

  console.log('PASS office-layout tests: registration, displacement, elevation, rotation, hide/restore, storage persistence, json export/import, bounds clamping.');
})().catch(err => {
  console.error(err);
  process.exitCode = 1;
});
