/* Castle Warrior — Combat Feel, Juice & Skill-Expression Module
 * Exposed as window.CastleFeel
 * Zero per-frame allocations in hot loops, pooled Three.js VFX, safe fallbacks.
 */
(function (root) {
  'use strict';

  var HIT_STOP_MIN_MS = 15;
  var HIT_STOP_MAX_MS = 75;
  var HIT_STOP_SCALE = 0.08;

  var OVERDRIVE_DURATION = 8.0;
  var OVERDRIVE_FIRE_RATE = 1.28;
  var CLOSE_DODGE_RADIUS = 4.2;
  var JUMP_SHOCKWAVE_RADIUS = 11.5;

  var MAX_CASINGS = 40;
  var MAX_DUST_RINGS = 18;
  var MAX_DUST_FLECKS = 56;
  var MAX_SHOCKWAVES = 4;
  var MAX_SCORCH_DECALS = 24;
  var MAX_SMOKE_PUFFS = 96;
  var MAX_EMBERS = 64;

  var THREE_REF = null;
  var sceneRef = null;
  var vfxRoot = null;
  var initialized = false;

  // Callbacks registered by integrator
  var callbacks = {
    onCloseDodge: null,
    onOverdriveStart: null,
    onOverdriveEnd: null,
    onFeverChange: null,
    onCrit: null
  };

  // Hit-stop state
  var hitStopRemaining = 0;

  // Battle Fever / Overdrive state
  var fever = 0;
  var overdrive = false;
  var overdriveTimer = 0;
  var timeSinceFeverGain = 0;
  var dodgedProjectiles = typeof WeakSet !== 'undefined' ? new WeakSet() : null;
  var dodgedFallback = [];

  // Reusable scratch vectors (zero GC churn)
  var tmpDir = null;
  var tmpColorA = null;
  var tmpColorB = null;
  var tmpFlashCrit = null;
  var tmpFlashHit = null;
  var tmpQuat = null;
  var tmpUp = null;

  // Enemy flash & recoil state
  var flashCache = typeof WeakMap !== 'undefined' ? new WeakMap() : null;
  var activeFlashes = [];
  var activeRecoils = [];

  // Pooled VFX arrays
  var casings = [];
  var casingCursor = 0;

  var dustRings = [];
  var dustRingCursor = 0;

  var dustFlecks = [];
  var dustFleckCursor = 0;

  var shockwaves = [];
  var shockwaveCursor = 0;

  var scorchDecals = [];
  var scorchCursor = 0;
  var scorchAgeClock = 0;

  var smokePuffs = [];
  var smokeCursor = 0;

  var embers = [];
  var emberCursor = 0;

  // Shared disposable assets
  var sharedGeos = [];
  var sharedMats = [];
  var sharedTexs = [];

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function randRange(lo, hi) {
    return lo + Math.random() * (hi - lo);
  }

  function createRadialTexture(size, stops) {
    if (typeof document === 'undefined') return null;
    var canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    var ctx = canvas.getContext('2d');
    if (!ctx) return null;
    var half = size * 0.5;
    var grad = ctx.createRadialGradient(half, half, 0, half, half, half);
    for (var i = 0; i < stops.length; i++) {
      grad.addColorStop(stops[i][0], stops[i][1]);
    }
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);
    var tex = new THREE_REF.CanvasTexture(canvas);
    tex.needsUpdate = true;
    sharedTexs.push(tex);
    return tex;
  }

  function disposePools() {
    if (vfxRoot && vfxRoot.parent) {
      vfxRoot.parent.remove(vfxRoot);
    }
    for (var i = 0; i < sharedGeos.length; i++) {
      if (sharedGeos[i] && sharedGeos[i].dispose) sharedGeos[i].dispose();
    }
    for (var j = 0; j < sharedMats.length; j++) {
      if (sharedMats[j] && sharedMats[j].dispose) sharedMats[j].dispose();
    }
    for (var k = 0; k < sharedTexs.length; k++) {
      if (sharedTexs[k] && sharedTexs[k].dispose) sharedTexs[k].dispose();
    }
    for (var d = 0; d < scorchDecals.length; d++) {
      if (scorchDecals[d] && scorchDecals[d].mat && scorchDecals[d].mat.dispose) {
        scorchDecals[d].mat.dispose();
      }
    }
    for (var r = 0; r < dustRings.length; r++) {
      if (dustRings[r] && dustRings[r].mat && dustRings[r].mat.dispose) {
        dustRings[r].mat.dispose();
      }
    }
    for (var sw = 0; sw < shockwaves.length; sw++) {
      if (shockwaves[sw].outerMat && shockwaves[sw].outerMat.dispose) shockwaves[sw].outerMat.dispose();
      if (shockwaves[sw].innerMat && shockwaves[sw].innerMat.dispose) shockwaves[sw].innerMat.dispose();
    }
    for (var sm = 0; sm < smokePuffs.length; sm++) {
      if (smokePuffs[sm] && smokePuffs[sm].mat && smokePuffs[sm].mat.dispose) {
        smokePuffs[sm].mat.dispose();
      }
    }
    for (var em = 0; em < embers.length; em++) {
      if (embers[em] && embers[em].mat && embers[em].mat.dispose) {
        embers[em].mat.dispose();
      }
    }
    sharedGeos.length = 0;
    sharedMats.length = 0;
    sharedTexs.length = 0;
    casings.length = 0;
    dustRings.length = 0;
    dustFlecks.length = 0;
    shockwaves.length = 0;
    scorchDecals.length = 0;
    smokePuffs.length = 0;
    embers.length = 0;
    vfxRoot = null;
  }

  function buildPools() {
    var THREE = THREE_REF;
    vfxRoot = new THREE.Group();
    vfxRoot.name = 'CastleFeelVFX';
    sceneRef.add(vfxRoot);

    // Scratch math objects
    tmpDir = new THREE.Vector3();
    tmpColorA = new THREE.Color();
    tmpColorB = new THREE.Color();
    tmpFlashCrit = new THREE.Color(0xffde70);
    tmpFlashHit = new THREE.Color(0xff9d4a);
    tmpQuat = new THREE.Quaternion();
    tmpUp = new THREE.Vector3(0, 1, 0);

    // Procedural radial textures (zero external asset fetches)
    var scorchTex = createRadialTexture(128, [
      [0.0, 'rgba(18,12,8,0.88)'],
      [0.38, 'rgba(34,24,16,0.72)'],
      [0.68, 'rgba(56,42,28,0.32)'],
      [1.0, 'rgba(56,42,28,0.0)']
    ]);

    var dustTex = createRadialTexture(128, [
      [0.0, 'rgba(232,208,172,0.0)'],
      [0.45, 'rgba(218,188,144,0.45)'],
      [0.72, 'rgba(202,170,126,0.72)'],
      [0.88, 'rgba(184,148,104,0.28)'],
      [1.0, 'rgba(184,148,104,0.0)']
    ]);

    var shockOuterTex = createRadialTexture(128, [
      [0.0, 'rgba(255,215,96,0.0)'],
      [0.58, 'rgba(255,204,72,0.0)'],
      [0.76, 'rgba(255,214,88,0.92)'],
      [0.88, 'rgba(255,244,178,0.65)'],
      [1.0, 'rgba(255,214,88,0.0)']
    ]);

    var shockInnerTex = createRadialTexture(128, [
      [0.0, 'rgba(126,242,255,0.0)'],
      [0.52, 'rgba(104,232,255,0.18)'],
      [0.75, 'rgba(126,242,255,0.95)'],
      [0.9, 'rgba(220,252,255,0.55)'],
      [1.0, 'rgba(126,242,255,0.0)']
    ]);

    // 1. Brass Shell Casings pool
    var casingGeo = new THREE.CylinderGeometry(0.055, 0.06, 0.24, 6);
    casingGeo.rotateZ(Math.PI * 0.5);
    var casingMat = new THREE.MeshStandardMaterial({
      color: 0xe6b544,
      emissive: 0x5c3a06,
      emissiveIntensity: 0.35,
      metalness: 0.78,
      roughness: 0.24
    });
    sharedGeos.push(casingGeo);
    sharedMats.push(casingMat);
    for (var i = 0; i < MAX_CASINGS; i++) {
      var cm = new THREE.Mesh(casingGeo, casingMat);
      cm.visible = false;
      cm.castShadow = false;
      cm.receiveShadow = false;
      vfxRoot.add(cm);
      casings.push({
        mesh: cm,
        active: false,
        vx: 0, vy: 0, vz: 0,
        rx: 0, ry: 0, rz: 0,
        life: 0, maxLife: 1.45,
        groundY: 0,
        bounces: 0
      });
    }

    // 2. Footstep Dust Rings pool
    var dustRingGeo = new THREE.PlaneGeometry(1, 1);
    dustRingGeo.rotateX(-Math.PI * 0.5);
    sharedGeos.push(dustRingGeo);
    for (var j = 0; j < MAX_DUST_RINGS; j++) {
      var drMat = new THREE.MeshBasicMaterial({
        map: dustTex || null,
        color: 0xe6cfa8,
        transparent: true,
        opacity: 0,
        depthWrite: false
      });
      var drMesh = new THREE.Mesh(dustRingGeo, drMat);
      drMesh.visible = false;
      vfxRoot.add(drMesh);
      dustRings.push({
        mesh: drMesh,
        mat: drMat,
        active: false,
        life: 0, maxLife: 0.65,
        startScale: 1.6, endScale: 4.8,
        baseOpacity: 0.65
      });
    }

    // 3. Footstep Dirt Flecks pool
    var fleckGeo = new THREE.DodecahedronGeometry(0.11, 0);
    var fleckMat = new THREE.MeshBasicMaterial({ color: 0x9b7952 });
    sharedGeos.push(fleckGeo);
    sharedMats.push(fleckMat);
    for (var f = 0; f < MAX_DUST_FLECKS; f++) {
      var fm = new THREE.Mesh(fleckGeo, fleckMat);
      fm.visible = false;
      vfxRoot.add(fm);
      dustFlecks.push({
        mesh: fm,
        active: false,
        vx: 0, vy: 0, vz: 0,
        life: 0, maxLife: 0.55,
        groundY: 0,
        baseScale: 1
      });
    }

    // 4. Jump Landing Shockwaves pool (golden outer + cyan inner)
    var swGeo = new THREE.PlaneGeometry(1, 1);
    swGeo.rotateX(-Math.PI * 0.5);
    sharedGeos.push(swGeo);
    for (var s = 0; s < MAX_SHOCKWAVES; s++) {
      var oMat = new THREE.MeshBasicMaterial({
        map: shockOuterTex || null,
        color: 0xffd24a,
        transparent: true,
        opacity: 0,
        depthWrite: false,
        blending: THREE.AdditiveBlending
      });
      var iMat = new THREE.MeshBasicMaterial({
        map: shockInnerTex || null,
        color: 0x7ef2ff,
        transparent: true,
        opacity: 0,
        depthWrite: false,
        blending: THREE.AdditiveBlending
      });
      var oMesh = new THREE.Mesh(swGeo, oMat);
      var iMesh = new THREE.Mesh(swGeo, iMat);
      oMesh.visible = false;
      iMesh.visible = false;
      vfxRoot.add(oMesh);
      vfxRoot.add(iMesh);
      shockwaves.push({
        outerMesh: oMesh,
        innerMesh: iMesh,
        outerMat: oMat,
        innerMat: iMat,
        active: false,
        life: 0, maxLife: 0.62,
        targetScale: JUMP_SHOCKWAVE_RADIUS * 2.0
      });
    }

    // 5. Scorch Mark Decals (capped ring buffer of 24)
    var scorchGeo = new THREE.PlaneGeometry(1, 1);
    scorchGeo.rotateX(-Math.PI * 0.5);
    sharedGeos.push(scorchGeo);
    for (var sc = 0; sc < MAX_SCORCH_DECALS; sc++) {
      var scMat = new THREE.MeshBasicMaterial({
        map: scorchTex || null,
        color: 0x261a12,
        transparent: true,
        opacity: 0,
        depthWrite: false,
        polygonOffset: true,
        polygonOffsetFactor: -2,
        polygonOffsetUnits: -2
      });
      var scMesh = new THREE.Mesh(scorchGeo, scMat);
      scMesh.visible = false;
      vfxRoot.add(scMesh);
      scorchDecals.push({
        mesh: scMesh,
        mat: scMat,
        active: false,
        age: 0,
        maxAge: 20.0,
        fadeStart: 12.0,
        baseOpacity: 0.78
      });
    }

    // 6. Volumetric Rocket Smoke Puffs pool
    var smokeGeo = new THREE.IcosahedronGeometry(0.32, 1);
    sharedGeos.push(smokeGeo);
    for (var p = 0; p < MAX_SMOKE_PUFFS; p++) {
      var pMat = new THREE.MeshBasicMaterial({
        color: 0xe6ddd0,
        transparent: true,
        opacity: 0,
        depthWrite: false
      });
      var pMesh = new THREE.Mesh(smokeGeo, pMat);
      pMesh.visible = false;
      vfxRoot.add(pMesh);
      smokePuffs.push({
        mesh: pMesh,
        mat: pMat,
        active: false,
        vx: 0, vy: 0, vz: 0,
        life: 0, maxLife: 0.65,
        startScale: 0.55, endScale: 2.35,
        baseOpacity: 0.58
      });
    }

    // 7. Rocket Ember Sparks pool
    var emberGeo = new THREE.OctahedronGeometry(0.11, 0);
    sharedGeos.push(emberGeo);
    for (var e = 0; e < MAX_EMBERS; e++) {
      var eMat = new THREE.MeshBasicMaterial({
        color: 0xffb347,
        transparent: true,
        opacity: 0,
        depthWrite: false,
        blending: THREE.AdditiveBlending
      });
      var eMesh = new THREE.Mesh(emberGeo, eMat);
      eMesh.visible = false;
      vfxRoot.add(eMesh);
      embers.push({
        mesh: eMesh,
        mat: eMat,
        active: false,
        vx: 0, vy: 0, vz: 0,
        life: 0, maxLife: 0.36,
        startScale: 1.0, endScale: 0.15
      });
    }
  }

  function setCallbacks(cb) {
    if (!cb || typeof cb !== 'object') return;
    if (typeof cb.onCloseDodge === 'function') callbacks.onCloseDodge = cb.onCloseDodge;
    if (typeof cb.onOverdriveStart === 'function') callbacks.onOverdriveStart = cb.onOverdriveStart;
    if (typeof cb.onOverdriveEnd === 'function') callbacks.onOverdriveEnd = cb.onOverdriveEnd;
    if (typeof cb.onFeverChange === 'function') callbacks.onFeverChange = cb.onFeverChange;
    if (typeof cb.onCrit === 'function') callbacks.onCrit = cb.onCrit;
  }

  function init(THREE, scene, cb) {
    if (!THREE || !scene) return false;
    if (cb) setCallbacks(cb);
    if (initialized && THREE_REF === THREE && sceneRef === scene && vfxRoot) {
      return true;
    }
    disposePools();
    THREE_REF = THREE;
    sceneRef = scene;
    buildPools();
    initialized = true;
    return true;
  }

  // ── 1. Hit-Stop (Impact Micro-Freeze) ──────────────────────────────────
  function triggerHitStop(ms) {
    var clamped = clamp(Number(ms) || 0, HIT_STOP_MIN_MS, HIT_STOP_MAX_MS);
    var sec = clamped * 0.001;
    if (sec > hitStopRemaining) hitStopRemaining = sec;
  }

  function consumeDt(rawDt) {
    var dt = Number(rawDt);
    if (!isFinite(dt) || dt <= 0) return 0;
    if (hitStopRemaining > 0) {
      hitStopRemaining -= dt;
      if (hitStopRemaining < 0) hitStopRemaining = 0;
      return dt * HIT_STOP_SCALE;
    }
    return dt;
  }

  function isHitStopped() {
    return hitStopRemaining > 0;
  }

  // ── 2. Enemy Hit-Flash & Physical Recoil ───────────────────────────────
  function getOrBuildFlashEntry(enemy) {
    if (!enemy || !enemy.group || !THREE_REF) return null;
    if (flashCache && flashCache.has(enemy)) {
      return flashCache.get(enemy);
    }
    var items = [];
    enemy.group.traverse(function (node) {
      if (!node || !node.isMesh || !node.material) return;
      if (node.userData && node.userData.__cfSkipFlash) return;
      // Handle single or array materials cleanly
      var mats = Array.isArray(node.material) ? node.material : [node.material];
      var cloned = false;
      var newMats = Array.isArray(node.material) ? mats.slice() : null;
      for (var i = 0; i < mats.length; i++) {
        var mat = mats[i];
        if (!mat || !mat.emissive || typeof mat.emissiveIntensity !== 'number') continue;
        // Skip transparent energy shields / glows so they retain their tint
        if (mat.transparent && mat.opacity < 0.65) continue;
        // Isolate material per enemy so hitting one enemy never flashes another
        if (!mat.userData || mat.userData.__cfIsolatedFor !== enemy) {
          var iso = mat.clone();
          iso.userData = Object.assign({}, mat.userData || {}, { __cfIsolatedFor: enemy });
          if (Array.isArray(node.material)) {
            newMats[i] = iso;
            cloned = true;
          } else {
            node.material = iso;
          }
          mat = iso;
        }
        items.push({
          mat: mat,
          origColor: mat.emissive.clone(),
          origIntensity: mat.emissiveIntensity
        });
      }
      if (cloned && newMats) {
        node.material = newMats;
      }
    });
    var entry = {
      enemy: enemy,
      items: items,
      timer: 0,
      duration: 0.1,
      peakIntensity: 0.72,
      isCrit: false,
      active: false
    };
    if (flashCache) flashCache.set(enemy, entry);
    return entry;
  }

  function restoreFlashEntry(entry) {
    if (!entry) return;
    for (var i = 0; i < entry.items.length; i++) {
      var it = entry.items[i];
      if (!it.mat || !it.mat.emissive) continue;
      it.mat.emissive.copy(it.origColor);
      it.mat.emissiveIntensity = it.origIntensity;
    }
    entry.timer = 0;
    entry.active = false;
  }

  function findRecoilEntry(enemy) {
    for (var i = 0; i < activeRecoils.length; i++) {
      if (activeRecoils[i].enemy === enemy) return activeRecoils[i];
    }
    return null;
  }

  function recoilScaleForEnemy(enemy) {
    if (!enemy) return 0.25;
    if (enemy.kind === 'boss') return 0.12;
    if (enemy.kind === 'checkpost' || enemy.kind === 'shielded') return 0.18;
    if (enemy.kind === 'watchtower' || enemy.kind === 'tower') return 0.28;
    if (enemy.kind === 'sapper') return 0.56;
    return 0.34;
  }

  function onEnemyHit(enemy, isCrit, hitPos) {
    if (!enemy || !enemy.group || enemy.alive === false) return;
    if (enemy.collapse && enemy.collapse > 0) return;

    // Flash
    var fEntry = getOrBuildFlashEntry(enemy);
    if (fEntry && fEntry.items.length > 0) {
      fEntry.isCrit = !!isCrit;
      fEntry.duration = isCrit ? 0.14 : 0.095;
      fEntry.timer = fEntry.duration;
      fEntry.peakIntensity = isCrit ? 1.25 : 0.78;
      if (!fEntry.active) {
        fEntry.active = true;
        activeFlashes.push(fEntry);
      }
      var flashCol = isCrit ? tmpFlashCrit : tmpFlashHit;
      for (var i = 0; i < fEntry.items.length; i++) {
        var it = fEntry.items[i];
        it.mat.emissive.copy(flashCol);
        it.mat.emissiveIntensity = fEntry.peakIntensity;
      }
    }

    // Physical damped recoil (tracks applied offset so moving enemies aren't broken)
    var dx = 0;
    var dz = 0;
    if (hitPos && typeof hitPos.x === 'number' && typeof hitPos.z === 'number') {
      dx = enemy.group.position.x - hitPos.x;
      dz = enemy.group.position.z - hitPos.z;
    }
    var len = Math.sqrt(dx * dx + dz * dz);
    if (len < 0.05) {
      var yaw = typeof enemy.spawnYaw === 'number' ? enemy.spawnYaw : (enemy.group.rotation ? enemy.group.rotation.y : 0);
      dx = -Math.sin(yaw);
      dz = -Math.cos(yaw);
    } else {
      dx /= len;
      dz /= len;
    }

    // Slight lateral punch for organic feel
    var sideKick = randRange(-0.28, 0.28);
    var kickX = dx - dz * sideKick;
    var kickZ = dz + dx * sideKick;
    var kickLen = Math.sqrt(kickX * kickX + kickZ * kickZ) || 1;
    kickX /= kickLen;
    kickZ /= kickLen;

    var strength = recoilScaleForEnemy(enemy) * (isCrit ? 1.55 : 1.0);
    var maxOff = strength * 1.45;
    var rEntry = findRecoilEntry(enemy);
    if (!rEntry) {
      rEntry = {
        enemy: enemy,
        offX: 0,
        offZ: 0,
        velX: 0,
        velZ: 0,
        maxOff: maxOff,
        isStatic: !!(enemy.spawnPos && enemy.kind !== 'sapper' && !enemy.moving)
      };
      activeRecoils.push(rEntry);
    } else {
      rEntry.maxOff = Math.max(rEntry.maxOff, maxOff);
    }
    rEntry.velX += kickX * strength * 14.0;
    rEntry.velZ += kickZ * strength * 14.0;

    if (isCrit && callbacks.onCrit) {
      callbacks.onCrit(enemy, hitPos);
    }
  }

  // ── 3. Weak-Point Critical Hit Evaluator ───────────────────────────────
  function evaluateHit(opts) {
    var enemy = opts && opts.enemy;
    var isAirborne = !!(opts && opts.isAirborne);
    // Shielded enemies shouldn't grant interrupt/airborne crits on absorbed armor
    if (enemy && enemy.shielded) {
      return { isCrit: false, mult: 1.0, reason: '' };
    }
    if (enemy && Array.isArray(enemy.cannons)) {
      for (var i = 0; i < enemy.cannons.length; i++) {
        var cn = enemy.cannons[i];
        if (cn && cn.state === 'charge') {
          return { isCrit: true, mult: 1.55, reason: 'INTERRUPT CRIT!' };
        }
      }
    }
    if (isAirborne) {
      return { isCrit: true, mult: 1.55, reason: 'AIRBORNE CRIT!' };
    }
    if (overdrive && Math.random() < 0.12) {
      return { isCrit: true, mult: 1.55, reason: 'OVERDRIVE CRIT!' };
    }
    return { isCrit: false, mult: 1.0, reason: '' };
  }

  // ── 4. Visceral 3D Combat VFX ──────────────────────────────────────────
  function spawnShellCasing(pos, rightVec, upVec) {
    if (!initialized || !pos || casings.length === 0) return;
    var c = casings[casingCursor];
    casingCursor = (casingCursor + 1) % casings.length;

    var rx = rightVec ? rightVec.x : 1;
    var ry = rightVec ? rightVec.y : 0;
    var rz = rightVec ? rightVec.z : 0;
    var ux = upVec ? upVec.x : 0;
    var uy = upVec ? upVec.y : 1;
    var uz = upVec ? upVec.z : 0;

    c.mesh.position.set(pos.x, pos.y, pos.z);
    c.mesh.rotation.set(randRange(0, 6.28), randRange(0, 6.28), randRange(0, 6.28));
    c.mesh.scale.setScalar(1);
    c.mesh.visible = true;

    var sideSpd = randRange(3.2, 5.4);
    var upSpd = randRange(3.8, 6.2);
    c.vx = rx * sideSpd + ux * upSpd + randRange(-0.9, 0.9);
    c.vy = ry * sideSpd + uy * upSpd + randRange(-0.4, 0.8);
    c.vz = rz * sideSpd + uz * upSpd + randRange(-0.9, 0.9);
    c.rx = randRange(-18, 18);
    c.ry = randRange(-18, 18);
    c.rz = randRange(-18, 18);
    c.life = 0;
    c.maxLife = randRange(1.2, 1.65);
    c.groundY = Math.max(-10, pos.y - 4.8);
    c.bounces = 0;
    c.active = true;
  }

  function spawnFootDust(pos, intensity) {
    if (!initialized || !pos) return;
    var power = clamp(typeof intensity === 'number' ? intensity : 1, 0.4, 2.2);

    // Expanding warm dust ring on the ground
    if (dustRings.length > 0) {
      var dr = dustRings[dustRingCursor];
      dustRingCursor = (dustRingCursor + 1) % dustRings.length;
      dr.mesh.position.set(pos.x, pos.y + 0.08, pos.z);
      dr.mesh.rotation.set(0, randRange(0, Math.PI * 2), 0);
      dr.startScale = 1.4 * power;
      dr.endScale = 4.6 * power;
      dr.mesh.scale.set(dr.startScale, dr.startScale, dr.startScale);
      dr.baseOpacity = clamp(0.48 * power, 0.28, 0.72);
      dr.mat.opacity = dr.baseOpacity;
      dr.mesh.visible = true;
      dr.life = 0;
      dr.maxLife = 0.58 + power * 0.14;
      dr.active = true;
    }

    // Scattered dirt flecks
    var count = Math.min(8, Math.max(3, Math.round(5 * power)));
    for (var i = 0; i < count; i++) {
      if (dustFlecks.length === 0) break;
      var fl = dustFlecks[dustFleckCursor];
      dustFleckCursor = (dustFleckCursor + 1) % dustFlecks.length;
      var ang = randRange(0, Math.PI * 2);
      var spd = randRange(1.6, 4.2) * power;
      fl.mesh.position.set(
        pos.x + Math.cos(ang) * randRange(0.25, 0.9),
        pos.y + 0.16,
        pos.z + Math.sin(ang) * randRange(0.25, 0.9)
      );
      fl.baseScale = randRange(0.65, 1.35) * Math.min(1.3, power);
      fl.mesh.scale.setScalar(fl.baseScale);
      fl.mesh.visible = true;
      fl.vx = Math.cos(ang) * spd;
      fl.vy = randRange(1.6, 3.8) * Math.min(1.4, power);
      fl.vz = Math.sin(ang) * spd;
      fl.groundY = pos.y + 0.04;
      fl.life = 0;
      fl.maxLife = randRange(0.4, 0.65);
      fl.active = true;
    }
  }

  function spawnJumpShockwave(pos) {
    if (!initialized || !pos || shockwaves.length === 0) return JUMP_SHOCKWAVE_RADIUS;
    var sw = shockwaves[shockwaveCursor];
    shockwaveCursor = (shockwaveCursor + 1) % shockwaves.length;

    sw.outerMesh.position.set(pos.x, pos.y + 0.14, pos.z);
    sw.innerMesh.position.set(pos.x, pos.y + 0.19, pos.z);
    sw.outerMesh.scale.setScalar(1.8);
    sw.innerMesh.scale.setScalar(1.1);
    sw.outerMat.opacity = 0.92;
    sw.innerMat.opacity = 0.85;
    sw.outerMesh.visible = true;
    sw.innerMesh.visible = true;
    sw.life = 0;
    sw.maxLife = 0.58;
    sw.targetScale = JUMP_SHOCKWAVE_RADIUS * 2.0;
    sw.active = true;

    // Pair with heavy dust ring
    spawnFootDust(pos, 1.65);
    return JUMP_SHOCKWAVE_RADIUS;
  }

  function spawnScorchMark(pos, radius, normal) {
    if (!initialized || !pos || scorchDecals.length === 0) return;
    var slot = scorchCursor;
    scorchCursor = (scorchCursor + 1) % scorchDecals.length;
    var sc = scorchDecals[slot];
    scorchAgeClock += 1;

    var r = clamp(typeof radius === 'number' ? radius : 4.2, 1.2, 14.0);
    // Tiny per-slot lift avoids z-fighting across overlapping blasts
    sc.mesh.position.set(pos.x, pos.y + 0.06 + (slot % 12) * 0.004, pos.z);
    if (normal && tmpQuat && tmpUp) {
      tmpDir.set(normal.x, normal.y, normal.z).normalize();
      tmpQuat.setFromUnitVectors(tmpUp, tmpDir);
      sc.mesh.quaternion.copy(tmpQuat);
      sc.mesh.rotateY(randRange(0, Math.PI * 2));
    } else {
      sc.mesh.rotation.set(0, randRange(0, Math.PI * 2), 0);
    }
    var diam = r * 2.15;
    sc.mesh.scale.set(diam, diam, diam);
    sc.baseOpacity = 0.78;
    sc.mat.opacity = sc.baseOpacity;
    sc.mesh.visible = true;
    sc.age = 0;
    sc.active = true;
  }

  function spawnRocketTrail(pos, guided) {
    if (!initialized || !pos) return;
    var isGuided = !!guided;

    // Volumetric smoke puff
    if (smokePuffs.length > 0) {
      var sp = smokePuffs[smokeCursor];
      smokeCursor = (smokeCursor + 1) % smokePuffs.length;
      sp.mesh.position.set(
        pos.x + randRange(-0.14, 0.14),
        pos.y + randRange(-0.14, 0.14),
        pos.z + randRange(-0.14, 0.14)
      );
      sp.mat.color.setHex(isGuided ? 0xd9f2ef : (Math.random() < 0.4 ? 0x6e6259 : 0xe0d2be));
      sp.baseOpacity = isGuided ? 0.56 : 0.62;
      sp.mat.opacity = sp.baseOpacity;
      sp.startScale = isGuided ? 0.48 : 0.58;
      sp.endScale = isGuided ? 2.1 : 2.55;
      sp.mesh.scale.setScalar(sp.startScale);
      sp.mesh.visible = true;
      sp.vx = randRange(-0.6, 0.6);
      sp.vy = randRange(0.45, 1.35);
      sp.vz = randRange(-0.6, 0.6);
      sp.life = 0;
      sp.maxLife = isGuided ? randRange(0.42, 0.6) : randRange(0.52, 0.78);
      sp.active = true;
    }

    // Glowing ember spark
    if (embers.length > 0) {
      var em = embers[emberCursor];
      emberCursor = (emberCursor + 1) % embers.length;
      em.mesh.position.set(
        pos.x + randRange(-0.1, 0.1),
        pos.y + randRange(-0.1, 0.1),
        pos.z + randRange(-0.1, 0.1)
      );
      em.mat.color.setHex(isGuided ? (Math.random() < 0.5 ? 0x7ef2ff : 0x2ad4a8) : (Math.random() < 0.45 ? 0xffe066 : 0xff7b29));
      em.mat.opacity = 0.95;
      em.startScale = randRange(0.8, 1.45);
      em.endScale = 0.12;
      em.mesh.scale.setScalar(em.startScale);
      em.mesh.visible = true;
      em.vx = randRange(-1.8, 1.8);
      em.vy = randRange(-0.8, 1.9);
      em.vz = randRange(-1.8, 1.8);
      em.life = 0;
      em.maxLife = randRange(0.22, 0.38);
      em.active = true;
    }
  }

  // ── 5. Close-Dodge Detection & Overdrive (Battle Fever) ────────────────
  function notifyFeverChange(reason) {
    if (callbacks.onFeverChange) {
      callbacks.onFeverChange({
        fever: getFever(),
        overdrive: overdrive,
        timeLeft: overdriveTimer,
        reason: reason || ''
      });
    }
  }

  function addFever(amount, reason) {
    var amt = Number(amount);
    if (!isFinite(amt) || amt <= 0) return false;
    timeSinceFeverGain = 0;

    if (overdrive) {
      // Modest extension rewards aggressive overdrive streaks without staying infinite
      overdriveTimer = Math.min(OVERDRIVE_DURATION, overdriveTimer + amt * 0.035);
      notifyFeverChange(reason);
      return false;
    }

    fever = clamp(fever + amt, 0, 100);
    if (fever >= 100) {
      overdrive = true;
      overdriveTimer = OVERDRIVE_DURATION;
      notifyFeverChange(reason || 'OVERDRIVE!');
      if (callbacks.onOverdriveStart) {
        callbacks.onOverdriveStart({ duration: OVERDRIVE_DURATION, fireRateMult: OVERDRIVE_FIRE_RATE });
      }
      return true;
    }
    notifyFeverChange(reason);
    return false;
  }

  function getFever() {
    if (overdrive) {
      return clamp((overdriveTimer / OVERDRIVE_DURATION) * 100, 0, 100);
    }
    return fever;
  }

  function isOverdrive() {
    return overdrive;
  }

  function getFireRateMult() {
    return overdrive ? OVERDRIVE_FIRE_RATE : 1.0;
  }

  function getOverdriveTimeLeft() {
    return overdrive ? overdriveTimer : 0;
  }

  function hasDodgedProjectile(pr) {
    if (dodgedProjectiles) return dodgedProjectiles.has(pr);
    return dodgedFallback.indexOf(pr) !== -1;
  }

  function markDodgedProjectile(pr) {
    if (dodgedProjectiles) {
      dodgedProjectiles.add(pr);
    } else {
      dodgedFallback.push(pr);
      if (dodgedFallback.length > 64) dodgedFallback.shift();
    }
  }

  function checkCloseDodge(castlePos, isAirborne, enemyProjectiles) {
    if (!castlePos || !Array.isArray(enemyProjectiles) || enemyProjectiles.length === 0) return 0;
    var triggered = 0;
    var cx = castlePos.x;
    var cy = castlePos.y + 2.4;
    var cz = castlePos.z;
    var rSq = CLOSE_DODGE_RADIUS * CLOSE_DODGE_RADIUS;

    for (var i = 0; i < enemyProjectiles.length; i++) {
      var pr = enemyProjectiles[i];
      if (!pr || pr.life <= 0) continue;
      // Ignore player-owned shots when the whole shared projectiles array is passed
      if (pr.kind === 'gun' || pr.kind === 'rocket' || pr.kind === 'player') continue;
      // Ignore freshly spawned shots so point-blank cannons don't spam false dodges
      if (typeof pr.age === 'number' && pr.age < 0.08) continue;
      if (hasDodgedProjectile(pr)) continue;

      var pos = pr.mesh && pr.mesh.position ? pr.mesh.position : pr.pos;
      if (!pos) continue;
      var dx = pos.x - cx;
      var dy = pos.y - cy;
      var dz = pos.z - cz;
      var horizSq = dx * dx + dz * dz;
      // Reward airborne jump dodges generously across height, ground strafes tightly
      var dyLimit = isAirborne ? 5.2 : 3.2;
      if (horizSq <= rSq && Math.abs(dy) <= dyLimit) {
        markDodgedProjectile(pr);
        var dist = Math.sqrt(horizSq + dy * dy);
        triggered += 1;
        addFever(isAirborne ? 20 : 15, 'CLOSE DODGE!');
        if (callbacks.onCloseDodge) {
          callbacks.onCloseDodge({
            projectile: pr,
            dist: dist,
            isAirborne: !!isAirborne,
            reason: 'CLOSE DODGE!',
            pos: pos
          });
        }
      }
    }
    return triggered;
  }

  // ── 6. Per-Frame Update & Stage Reset ──────────────────────────────────
  function update(dt, ctx) {
    if (!isFinite(dt) || dt <= 0) return;
    if (ctx && ctx.paused) return;

    var getGroundY = ctx && typeof ctx.getGroundY === 'function' ? ctx.getGroundY : null;

    // Overdrive countdown / gentle out-of-combat fever decay
    if (overdrive) {
      overdriveTimer -= dt;
      if (overdriveTimer <= 0) {
        overdriveTimer = 0;
        overdrive = false;
        fever = 0;
        notifyFeverChange('');
        if (callbacks.onOverdriveEnd) callbacks.onOverdriveEnd();
      }
    } else if (fever > 0) {
      timeSinceFeverGain += dt;
      if (timeSinceFeverGain > 5.5 && !(ctx && ctx.inCombat)) {
        fever = Math.max(0, fever - dt * 2.4);
      }
    }

    // Active enemy hit-flashes
    for (var fi = activeFlashes.length - 1; fi >= 0; fi--) {
      var fEntry = activeFlashes[fi];
      if (!fEntry.enemy || fEntry.enemy.alive === false) {
        restoreFlashEntry(fEntry);
        activeFlashes.splice(fi, 1);
        continue;
      }
      fEntry.timer -= dt;
      if (fEntry.timer <= 0) {
        restoreFlashEntry(fEntry);
        activeFlashes.splice(fi, 1);
      } else {
        var frac = fEntry.timer / fEntry.duration;
        var flashCol = fEntry.isCrit ? tmpFlashCrit : tmpFlashHit;
        for (var m = 0; m < fEntry.items.length; m++) {
          var it = fEntry.items[m];
          tmpColorA.copy(it.origColor).lerp(flashCol, frac);
          it.mat.emissive.copy(tmpColorA);
          it.mat.emissiveIntensity = it.origIntensity + (fEntry.peakIntensity - it.origIntensity) * frac;
        }
      }
    }

    // Active enemy damped recoils (returns cleanly to spawnPos / baseline)
    for (var ri = activeRecoils.length - 1; ri >= 0; ri--) {
      var rEntry = activeRecoils[ri];
      var e = rEntry.enemy;
      if (!e || !e.group || e.alive === false || (e.collapse && e.collapse > 0)) {
        activeRecoils.splice(ri, 1);
        continue;
      }
      // Subtract previously applied offset so dynamic movement stays intact
      var baseX = rEntry.isStatic && e.spawnPos ? e.spawnPos.x : (e.group.position.x - rEntry.offX);
      var baseZ = rEntry.isStatic && e.spawnPos ? e.spawnPos.z : (e.group.position.z - rEntry.offZ);

      // Critically-damped spring back toward 0
      var stiffness = 120.0;
      var damping = 18.0;
      rEntry.velX += (-stiffness * rEntry.offX - damping * rEntry.velX) * dt;
      rEntry.velZ += (-stiffness * rEntry.offZ - damping * rEntry.velZ) * dt;
      rEntry.offX += rEntry.velX * dt;
      rEntry.offZ += rEntry.velZ * dt;

      var offLen = Math.sqrt(rEntry.offX * rEntry.offX + rEntry.offZ * rEntry.offZ);
      if (offLen > rEntry.maxOff) {
        var clampS = rEntry.maxOff / offLen;
        rEntry.offX *= clampS;
        rEntry.offZ *= clampS;
      }

      if (offLen < 0.002 && Math.abs(rEntry.velX) < 0.01 && Math.abs(rEntry.velZ) < 0.01) {
        e.group.position.x = baseX;
        e.group.position.z = baseZ;
        activeRecoils.splice(ri, 1);
      } else {
        e.group.position.x = baseX + rEntry.offX;
        e.group.position.z = baseZ + rEntry.offZ;
      }
    }

    if (!initialized) return;

    // 1. Shell Casings
    for (var ci = 0; ci < casings.length; ci++) {
      var c = casings[ci];
      if (!c.active) continue;
      c.life += dt;
      if (c.life >= c.maxLife) {
        c.active = false;
        c.mesh.visible = false;
        continue;
      }
      c.vy -= 21.0 * dt;
      c.mesh.position.x += c.vx * dt;
      c.mesh.position.y += c.vy * dt;
      c.mesh.position.z += c.vz * dt;
      c.mesh.rotation.x += c.rx * dt;
      c.mesh.rotation.y += c.ry * dt;
      c.mesh.rotation.z += c.rz * dt;

      var floorY = getGroundY ? getGroundY(c.mesh.position.x, c.mesh.position.z) + 0.06 : c.groundY;
      if (c.mesh.position.y < floorY) {
        c.mesh.position.y = floorY;
        if (c.bounces < 2 && Math.abs(c.vy) > 1.2) {
          c.vy = -c.vy * 0.44;
          c.vx *= 0.62;
          c.vz *= 0.62;
          c.rx *= 0.55;
          c.ry *= 0.55;
          c.rz *= 0.55;
          c.bounces += 1;
        } else {
          c.vy = 0;
          c.vx *= 0.85;
          c.vz *= 0.85;
          c.rx *= 0.7;
          c.ry *= 0.7;
          c.rz *= 0.7;
        }
      }
      var fadeStart = c.maxLife * 0.7;
      if (c.life > fadeStart) {
        var cScale = 1 - (c.life - fadeStart) / (c.maxLife - fadeStart);
        c.mesh.scale.setScalar(Math.max(0.01, cScale));
      }
    }

    // 2. Footstep Dust Rings
    for (var di = 0; di < dustRings.length; di++) {
      var dr = dustRings[di];
      if (!dr.active) continue;
      dr.life += dt;
      if (dr.life >= dr.maxLife) {
        dr.active = false;
        dr.mesh.visible = false;
        continue;
      }
      var dp = dr.life / dr.maxLife;
      var easeOut = 1 - (1 - dp) * (1 - dp);
      var dScale = dr.startScale + (dr.endScale - dr.startScale) * easeOut;
      dr.mesh.scale.set(dScale, dScale, dScale);
      dr.mat.opacity = dr.baseOpacity * (1 - dp);
    }

    // 3. Dirt Flecks
    for (var fli = 0; fli < dustFlecks.length; fli++) {
      var fl = dustFlecks[fli];
      if (!fl.active) continue;
      fl.life += dt;
      if (fl.life >= fl.maxLife) {
        fl.active = false;
        fl.mesh.visible = false;
        continue;
      }
      fl.vy -= 14.5 * dt;
      fl.mesh.position.x += fl.vx * dt;
      fl.mesh.position.y += fl.vy * dt;
      fl.mesh.position.z += fl.vz * dt;
      fl.mesh.rotation.x += 5.5 * dt;
      fl.mesh.rotation.y += 4.2 * dt;
      if (fl.mesh.position.y < fl.groundY) {
        fl.mesh.position.y = fl.groundY;
        fl.vy = Math.abs(fl.vy) * 0.25;
        fl.vx *= 0.65;
        fl.vz *= 0.65;
      }
      var fFrac = 1 - fl.life / fl.maxLife;
      fl.mesh.scale.setScalar(Math.max(0.01, fl.baseScale * fFrac));
    }

    // 4. Jump Shockwaves
    for (var swi = 0; swi < shockwaves.length; swi++) {
      var sw = shockwaves[swi];
      if (!sw.active) continue;
      sw.life += dt;
      if (sw.life >= sw.maxLife) {
        sw.active = false;
        sw.outerMesh.visible = false;
        sw.innerMesh.visible = false;
        continue;
      }
      var sp = sw.life / sw.maxLife;
      var ease = 1 - Math.pow(1 - sp, 3);
      var oScale = 1.8 + (sw.targetScale - 1.8) * ease;
      var iScale = 1.1 + (sw.targetScale * 0.82 - 1.1) * ease;
      sw.outerMesh.scale.set(oScale, oScale, oScale);
      sw.innerMesh.scale.set(iScale, iScale, iScale);
      sw.outerMat.opacity = 0.92 * (1 - sp);
      sw.innerMat.opacity = 0.82 * Math.max(0, 1 - sp * 1.15);
    }

    // 5. Scorch Mark Decals (auto-fade old ones)
    for (var sci = 0; sci < scorchDecals.length; sci++) {
      var sc = scorchDecals[sci];
      if (!sc.active) continue;
      sc.age += dt;
      if (sc.age >= sc.maxAge) {
        sc.active = false;
        sc.mesh.visible = false;
        continue;
      }
      if (sc.age > sc.fadeStart) {
        var scFrac = 1 - (sc.age - sc.fadeStart) / (sc.maxAge - sc.fadeStart);
        sc.mat.opacity = sc.baseOpacity * Math.max(0, scFrac);
      }
    }

    // 6. Rocket Smoke Puffs
    for (var smi = 0; smi < smokePuffs.length; smi++) {
      var sm = smokePuffs[smi];
      if (!sm.active) continue;
      sm.life += dt;
      if (sm.life >= sm.maxLife) {
        sm.active = false;
        sm.mesh.visible = false;
        continue;
      }
      var smp = sm.life / sm.maxLife;
      sm.mesh.position.x += sm.vx * dt;
      sm.mesh.position.y += sm.vy * dt;
      sm.mesh.position.z += sm.vz * dt;
      var smScale = sm.startScale + (sm.endScale - sm.startScale) * smp;
      sm.mesh.scale.setScalar(smScale);
      sm.mat.opacity = sm.baseOpacity * (1 - smp);
    }

    // 7. Rocket Ember Sparks
    for (var emi = 0; emi < embers.length; emi++) {
      var em = embers[emi];
      if (!em.active) continue;
      em.life += dt;
      if (em.life >= em.maxLife) {
        em.active = false;
        em.mesh.visible = false;
        continue;
      }
      var emp = em.life / em.maxLife;
      em.mesh.position.x += em.vx * dt;
      em.mesh.position.y += em.vy * dt;
      em.mesh.position.z += em.vz * dt;
      em.mesh.rotation.x += 8 * dt;
      em.mesh.rotation.y += 10 * dt;
      var emScale = em.startScale + (em.endScale - em.startScale) * emp;
      em.mesh.scale.setScalar(Math.max(0.01, emScale));
      em.mat.opacity = 1 - emp;
    }

    // Optional passive close-dodge check if passed via ctx
    if (ctx && ctx.castlePos && Array.isArray(ctx.enemyProjectiles)) {
      checkCloseDodge(ctx.castlePos, !!ctx.isAirborne, ctx.enemyProjectiles);
    }
  }

  function resetStage(opts) {
    hitStopRemaining = 0;

    // Clear enemy hit-flashes cleanly
    for (var fi = 0; fi < activeFlashes.length; fi++) {
      restoreFlashEntry(activeFlashes[fi]);
    }
    activeFlashes.length = 0;

    // Restore any active enemy recoil offsets
    for (var ri = 0; ri < activeRecoils.length; ri++) {
      var r = activeRecoils[ri];
      if (r.enemy && r.enemy.group) {
        if (r.isStatic && r.enemy.spawnPos) {
          r.enemy.group.position.x = r.enemy.spawnPos.x;
          r.enemy.group.position.z = r.enemy.spawnPos.z;
        } else {
          r.enemy.group.position.x -= r.offX;
          r.enemy.group.position.z -= r.offZ;
        }
      }
    }
    activeRecoils.length = 0;

    // Clear pools
    for (var ci = 0; ci < casings.length; ci++) {
      casings[ci].active = false;
      casings[ci].mesh.visible = false;
    }
    for (var di = 0; di < dustRings.length; di++) {
      dustRings[di].active = false;
      dustRings[di].mesh.visible = false;
    }
    for (var fli = 0; fli < dustFlecks.length; fli++) {
      dustFlecks[fli].active = false;
      dustFlecks[fli].mesh.visible = false;
    }
    for (var swi = 0; swi < shockwaves.length; swi++) {
      shockwaves[swi].active = false;
      shockwaves[swi].outerMesh.visible = false;
      shockwaves[swi].innerMesh.visible = false;
    }
    for (var sci = 0; sci < scorchDecals.length; sci++) {
      scorchDecals[sci].active = false;
      scorchDecals[sci].mesh.visible = false;
      scorchDecals[sci].age = 0;
    }
    for (var smi = 0; smi < smokePuffs.length; smi++) {
      smokePuffs[smi].active = false;
      smokePuffs[smi].mesh.visible = false;
    }
    for (var emi = 0; emi < embers.length; emi++) {
      embers[emi].active = false;
      embers[emi].mesh.visible = false;
    }
    casingCursor = 0;
    dustRingCursor = 0;
    dustFleckCursor = 0;
    shockwaveCursor = 0;
    scorchCursor = 0;
    smokeCursor = 0;
    emberCursor = 0;

    if (dodgedFallback.length > 0) dodgedFallback.length = 0;

    if (!(opts && opts.keepFever)) {
      fever = 0;
      overdrive = false;
      overdriveTimer = 0;
      timeSinceFeverGain = 0;
      notifyFeverChange('');
    }
  }

  function dispose() {
    resetStage();
    disposePools();
    initialized = false;
    THREE_REF = null;
    sceneRef = null;
  }

  root.CastleFeel = {
    init: init,
    setCallbacks: setCallbacks,
    triggerHitStop: triggerHitStop,
    consumeDt: consumeDt,
    isHitStopped: isHitStopped,
    onEnemyHit: onEnemyHit,
    evaluateHit: evaluateHit,
    spawnShellCasing: spawnShellCasing,
    spawnFootDust: spawnFootDust,
    spawnJumpShockwave: spawnJumpShockwave,
    spawnScorchMark: spawnScorchMark,
    spawnRocketTrail: spawnRocketTrail,
    addFever: addFever,
    getFever: getFever,
    isOverdrive: isOverdrive,
    getFireRateMult: getFireRateMult,
    getOverdriveTimeLeft: getOverdriveTimeLeft,
    checkCloseDodge: checkCloseDodge,
    update: update,
    resetStage: resetStage,
    dispose: dispose,
    OVERDRIVE_DURATION: OVERDRIVE_DURATION,
    OVERDRIVE_FIRE_RATE: OVERDRIVE_FIRE_RATE,
    JUMP_SHOCKWAVE_RADIUS: JUMP_SHOCKWAVE_RADIUS
  };
})(typeof window !== 'undefined' ? window : globalThis);
