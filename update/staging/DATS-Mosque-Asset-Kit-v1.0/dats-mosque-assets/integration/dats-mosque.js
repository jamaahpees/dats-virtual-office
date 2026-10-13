/* Three.js r128 compatible. No backend calls or scheduling side effects. */
(function (global) {
  'use strict';
  async function mount(options) {
    const { THREE, scene, floor2Y } = options;
    const Loader = options.GLTFLoader || THREE.GLTFLoader;
    if (!THREE || !scene || !Loader) throw new Error('THREE, scene and GLTFLoader are required');
    if (!Number.isFinite(floor2Y)) throw new Error('Set floor2Y from the actual second-floor platform');
    const base = (options.assetRoot || './').replace(/\/?$/, '/');
    const quality = options.quality === 'low' ? 'low' : 'standard';
    const loader = new Loader();
    const [gltf, navigation] = await Promise.all([
      new Promise((resolve, reject) => loader.load(base + 'models/mosque-' + quality + '.glb', resolve, undefined, reject)),
      fetch(base + 'config/navigation.json').then(r => { if (!r.ok) throw new Error('Cannot load navigation'); return r.json(); })
    ]);
    const root = new THREE.Group(); root.name = 'DATS_MOSQUE_RIGHT_FLOOR_2';
    root.position.set(options.centerX === undefined ? 24 : options.centerX, floor2Y, options.centerZ || 0);
    root.rotation.y = options.yaw || 0; root.add(gltf.scene); root.updateMatrixWorld(true);
    // Optional integration gate: the host decides whether the real polygon permits this footprint.
    const corners = [[-9,0,-7.25],[9,0,-7.25],[9,0,7.25],[-9,0,7.25]].map(p => root.localToWorld(new THREE.Vector3(...p)));
    if (options.validateFootprint && options.validateFootprint(corners) !== true) {
      disposeTree(root); throw new Error('Mosque footprint rejected by actual platform polygon');
    }
    const meshes = [], baseline = new Map();
    gltf.scene.traverse(o => {
      if (!o.isMesh) return;
      o.castShadow = true; o.receiveShadow = true;
      meshes.push(o); baseline.set(o, o.material);
    });
    const privateMaterials = [];
    scene.add(root);
    function setMode(mode) {
      if (!['exterior','transparent','interior'].includes(mode)) throw new Error('Unknown mosque mode');
      privateMaterials.splice(0).forEach(m => m.dispose());
      meshes.forEach(o => {
        o.material = baseline.get(o); o.visible = true;
        const layer = o.name.split('__')[0];
        if (mode === 'interior' && ['roof','front-shell','doors','minarets'].includes(layer)) o.visible = false;
        if (mode === 'transparent' && ['roof','front-shell','side-shell','rear-shell','doors','minarets'].includes(layer)) {
          o.material = o.material.clone(); privateMaterials.push(o.material);
          o.material.transparent = true; o.material.opacity = .16; o.material.depthWrite = false;
          o.castShadow = false;
        } else o.castShadow = true;
      });
    }
    function worldPoint(p) { root.updateMatrixWorld(true); return root.localToWorld(new THREE.Vector3(...p)); }
    function getPrayerSlots() {
      return navigation.prayerSlots.map(s => ({ ...s, position: worldPoint(s.position), forward: new THREE.Vector3(...s.forward).transformDirection(root.matrixWorld) }));
    }
    // This is an overlay clock texture; the caller may update it once/second. It is not a prayer-time calculator.
    const clockCanvas = document.createElement('canvas'); clockCanvas.width = 768; clockCanvas.height = 192;
    const ctx = clockCanvas.getContext('2d'); const clockTexture = new THREE.CanvasTexture(clockCanvas);
    clockTexture.encoding = THREE.sRGBEncoding;
    const clockMaterial = new THREE.MeshBasicMaterial({ map: clockTexture, toneMapped: false });
    const clock = new THREE.Mesh(new THREE.PlaneGeometry(1.49,.49), clockMaterial);
    clock.position.set(-3.3,3.0,-5.175); root.add(clock);
    const formatter = new Intl.DateTimeFormat('id-ID', { timeZone:'Asia/Makassar', hour:'2-digit', minute:'2-digit', second:'2-digit', hour12:false });
    function updateClock(date = new Date()) {
      ctx.fillStyle='#062e25'; ctx.fillRect(0,0,768,192);
      ctx.fillStyle='#efd38c'; ctx.textAlign='center'; ctx.font='bold 86px monospace';
      ctx.fillText(formatter.format(date).replaceAll('.',':'),384,112);
      ctx.font='24px sans-serif'; ctx.fillText('MAKASSAR  /  WITA  UTC+8',384,164); clockTexture.needsUpdate=true;
    }
    updateClock();
    let disposed = false;
    function dispose() {
      if (disposed) return; disposed=true;
      meshes.forEach(o => { o.material = baseline.get(o); });
      privateMaterials.splice(0).forEach(m => m.dispose());
      scene.remove(root); disposeTree(root);
    }
    function disposeTree(tree) {
      const geometries=new Set(), materials=new Set(), textures=new Set();
      tree.traverse(o => { if(o.geometry) geometries.add(o.geometry); if(o.material) (Array.isArray(o.material)?o.material:[o.material]).forEach(m=>materials.add(m)); });
      materials.forEach(m=>Object.values(m).forEach(v=>{if(v&&v.isTexture)textures.add(v);}));
      geometries.forEach(g=>g.dispose()); materials.forEach(m=>m.dispose()); textures.forEach(t=>t.dispose());
    }
    return { root, navigation, setMode, getPrayerSlots, worldPoint, updateClock, dispose, footprintWorld:corners };
  }
  global.DatsMosqueAssets = { mount };
})(window);
