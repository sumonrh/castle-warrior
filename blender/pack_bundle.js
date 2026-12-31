/**
 * Packs all Blender-exported GLB files from assets/models/*.glb into
 * assets/models-bundle.js with a fast, zero-dependency glTF 2.0 / GLB
 * parser for Three.js r186 (works over both HTTP/GitHub Pages and file://).
 */
const fs = require("fs");
const path = require("path");

const MODELS_DIR = path.join(__dirname, "..", "assets", "models");
const OUT_FILE = path.join(__dirname, "..", "assets", "models-bundle.js");

const glbMap = {};
const aoMap = {};
let totalRaw = 0;

// --- Offline multi-primitive geometric Ambient Occlusion baker ---
// Computes smooth, artifact-free voxel-surfel hemisphere occlusion + overhang + ground-contact AO
// for every vertex across all primitives of each GLB mesh (0 runtime GPU cost, 100% WebXR safe).
const COMP_SIZES_NODE = { 5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4 };
const TYPE_COUNTS_NODE = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };
const EMISSIVE_MATS = new Set([
  "mat_window", "mat_lantern", "mat_crystal", "mat_crystal_ring", "mat_seeker", "mat_ember_glow"
]);
const GROUNDED_PACKS = new Set([
  "castle_body", "castle_damage", "enemy_boss", "enemy_checkpost", "enemy_watchtower", "nature_props"
]);

function readAccessorNode(gltf, buf, binOff, accIdx) {
  const acc = gltf.accessors[accIdx];
  const bv = gltf.bufferViews[acc.bufferView];
  const count = acc.count;
  const numComp = TYPE_COUNTS_NODE[acc.type] || 1;
  const compSize = COMP_SIZES_NODE[acc.componentType] || 4;
  const stride = bv.byteStride || (numComp * compSize);
  const base = binOff + (bv.byteOffset || 0) + (acc.byteOffset || 0);
  const out = (acc.type === "SCALAR" && !acc.normalized && acc.componentType !== 5126)
    ? new Uint32Array(count) : new Float32Array(count * numComp);
  const normDiv = acc.normalized
    ? (acc.componentType === 5121 ? 255.0 : acc.componentType === 5123 ? 65535.0 : 1.0)
    : 1.0;
  for (let i = 0; i < count; i++) {
    const off = base + i * stride;
    for (let c = 0; c < numComp; c++) {
      const co = off + c * compSize;
      let val;
      if (acc.componentType === 5126) val = buf.readFloatLE(co);
      else if (acc.componentType === 5123) val = buf.readUInt16LE(co) / normDiv;
      else if (acc.componentType === 5121) val = buf.readUInt8(co) / normDiv;
      else if (acc.componentType === 5125) val = buf.readUInt32LE(co);
      else if (acc.componentType === 5122) val = buf.readInt16LE(co) / normDiv;
      else val = buf.readInt8(co) / normDiv;
      out[i * numComp + c] = val;
    }
  }
  return out;
}

function smoothstep(e0, e1, x) {
  const t = Math.max(0, Math.min(1, (x - e0) / Math.max(1e-6, e1 - e0)));
  return t * t * (3 - 2 * t);
}

function bakePackAO(packKey, buf) {
  const jsonLen = buf.readUInt32LE(12);
  const gltf = JSON.parse(buf.slice(20, 20 + jsonLen).toString("utf8"));
  const binOff = 20 + jsonLen + 8;
  const matNames = (gltf.materials || []).map((m) => m.name || "default");
  const isGrounded = GROUNDED_PACKS.has(packKey);
  const isMountain = packKey === "mountains";

  let totalVerts = 0;
  const meshResults = [];
  for (const meshDef of gltf.meshes || []) {
    const primData = [];
    let minX = Infinity, minY = Infinity, minZ = Infinity;
    let maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;

    for (const prim of meshDef.primitives) {
      const pos = readAccessorNode(gltf, buf, binOff, prim.attributes.POSITION);
      let norm = prim.attributes.NORMAL != null ? readAccessorNode(gltf, buf, binOff, prim.attributes.NORMAL) : null;
      const idx = prim.indices != null ? readAccessorNode(gltf, buf, binOff, prim.indices) : null;
      const vCount = pos.length / 3;
      totalVerts += vCount;
      for (let i = 0; i < vCount; i++) {
        const x = pos[i * 3], y = pos[i * 3 + 1], z = pos[i * 3 + 2];
        if (x < minX) minX = x; if (x > maxX) maxX = x;
        if (y < minY) minY = y; if (y > maxY) maxY = y;
        if (z < minZ) minZ = z; if (z > maxZ) maxZ = z;
      }
      if (!norm) {
        norm = new Float32Array(vCount * 3);
        const triCount = (idx ? idx.length : vCount) / 3;
        for (let t = 0; t < triCount; t++) {
          const i0 = idx ? idx[t * 3] : t * 3;
          const i1 = idx ? idx[t * 3 + 1] : t * 3 + 1;
          const i2 = idx ? idx[t * 3 + 2] : t * 3 + 2;
          const ax = pos[i1 * 3] - pos[i0 * 3], ay = pos[i1 * 3 + 1] - pos[i0 * 3 + 1], az = pos[i1 * 3 + 2] - pos[i0 * 3 + 2];
          const bx = pos[i2 * 3] - pos[i0 * 3], by = pos[i2 * 3 + 1] - pos[i0 * 3 + 1], bz = pos[i2 * 3 + 2] - pos[i0 * 3 + 2];
          const nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx;
          norm[i0 * 3] += nx; norm[i0 * 3 + 1] += ny; norm[i0 * 3 + 2] += nz;
          norm[i1 * 3] += nx; norm[i1 * 3 + 1] += ny; norm[i1 * 3 + 2] += nz;
          norm[i2 * 3] += nx; norm[i2 * 3 + 1] += ny; norm[i2 * 3 + 2] += nz;
        }
        for (let i = 0; i < vCount; i++) {
          const l = Math.hypot(norm[i * 3], norm[i * 3 + 1], norm[i * 3 + 2]) || 1;
          norm[i * 3] /= l; norm[i * 3 + 1] /= l; norm[i * 3 + 2] /= l;
        }
      }
      const mName = prim.material != null ? matNames[prim.material] : "default";
      primData.push({ pos, norm, idx, vCount, mName });
    }

    const dx = maxX - minX, dy = maxY - minY, dz = maxZ - minZ;
    const diag = Math.hypot(dx, dy, dz) || 1.0;
    const cellSize = Math.max(0.16, Math.min(isMountain ? 1.8 : 0.48, diag / 24));
    const invCell = 1.0 / cellSize;
    const radius = cellSize * 2.6;
    const radiusSq = radius * radius;

    // Aggregate triangle surfels into 3D voxel cells (cross-primitive self-occlusion!)
    const cells = new Map();
    const keyOf = (ix, iy, iz) => ((ix + 2048) * 16777216) + ((iy + 2048) * 4096) + (iz + 2048);

    for (const p of primData) {
      const { pos, idx, vCount } = p;
      const triCount = Math.floor((idx ? idx.length : vCount) / 3);
      for (let t = 0; t < triCount; t++) {
        const i0 = idx ? idx[t * 3] : t * 3;
        const i1 = idx ? idx[t * 3 + 1] : t * 3 + 1;
        const i2 = idx ? idx[t * 3 + 2] : t * 3 + 2;
        const x0 = pos[i0 * 3], y0 = pos[i0 * 3 + 1], z0 = pos[i0 * 3 + 2];
        const x1 = pos[i1 * 3], y1 = pos[i1 * 3 + 1], z1 = pos[i1 * 3 + 2];
        const x2 = pos[i2 * 3], y2 = pos[i2 * 3 + 1], z2 = pos[i2 * 3 + 2];
        const ax = x1 - x0, ay = y1 - y0, az = z1 - z0;
        const bx = x2 - x0, by = y2 - y0, bz = z2 - z0;
        const nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx;
        const area = 0.5 * Math.hypot(nx, ny, nz);
        if (area < 1e-6) continue;
        const cx = (x0 + x1 + x2) / 3, cy = (y0 + y1 + y2) / 3, cz = (z0 + z1 + z2) / 3;
        const ix = Math.floor((cx - minX) * invCell);
        const iy = Math.floor((cy - minY) * invCell);
        const iz = Math.floor((cz - minZ) * invCell);
        const k = keyOf(ix, iy, iz);
        let cell = cells.get(k);
        if (!cell) {
          cell = { cx: 0, cy: 0, cz: 0, nx: 0, ny: 0, nz: 0, area: 0 };
          cells.set(k, cell);
        }
        cell.cx += cx * area; cell.cy += cy * area; cell.cz += cz * area;
        cell.nx += nx * 0.5; cell.ny += ny * 0.5; cell.nz += nz * 0.5;
        cell.area += area;
      }
    }
    for (const cell of cells.values()) {
      cell.cx /= cell.area; cell.cy /= cell.area; cell.cz /= cell.area;
      const nl = Math.hypot(cell.nx, cell.ny, cell.nz) || 1;
      cell.nx /= nl; cell.ny /= nl; cell.nz /= nl;
      // Cap single-cell area to avoid over-darkening high-density bevel clusters
      cell.effArea = Math.min(cell.area, cellSize * cellSize * 2.2);
    }

    // Evaluate smooth hemisphere + cavity + ground-contact AO for each vertex
    const spanY = Math.max(0.05, dy);
    const cellSearch = 2; // 5x5x5 voxel neighborhood
    for (const p of primData) {
      const { pos, norm, vCount, mName } = p;
      const aoArr = new Uint8Array(vCount);
      if (EMISSIVE_MATS.has(mName)) {
        aoArr.fill(255);
        meshResults.push(aoArr);
        continue;
      }
      const occScale = isMountain ? 0.30 : 0.34;
      const minFloor = isMountain ? 0.66 : 0.48;
      for (let i = 0; i < vCount; i++) {
        const vx = pos[i * 3], vy = pos[i * 3 + 1], vz = pos[i * 3 + 2];
        const vnx = norm[i * 3], vny = norm[i * 3 + 1], vnz = norm[i * 3 + 2];
        const vix = Math.floor((vx - minX) * invCell);
        const viy = Math.floor((vy - minY) * invCell);
        const viz = Math.floor((vz - minZ) * invCell);
        let occ = 0.0;
        for (let ox = -cellSearch; ox <= cellSearch; ox++) {
          for (let oy = -cellSearch; oy <= cellSearch; oy++) {
            for (let oz = -cellSearch; oz <= cellSearch; oz++) {
              const cell = cells.get(keyOf(vix + ox, viy + oy, viz + oz));
              if (!cell) continue;
              const rx = cell.cx - vx, ry = cell.cy - vy, rz = cell.cz - vz;
              const d2 = rx * rx + ry * ry + rz * rz;
              if (d2 < 1e-5 || d2 > radiusSq) continue;
              const dist = Math.sqrt(d2);
              const invD = 1.0 / dist;
              const cosT = (rx * vnx + ry * vny + rz * vnz) * invD;
              // Require occluder strictly in front of tangent plane to prevent flat-surface self-occlusion
              if (cosT <= 0.14) continue;
              const facing = Math.max(0.25, 0.55 - 0.45 * ((rx * cell.nx + ry * cell.ny + rz * cell.nz) * invD));
              const falloff = 1.0 - dist / radius;
              occ += (cosT - 0.14) * facing * (cell.effArea / (d2 + cell.effArea * 0.75 + 0.03)) * falloff;
            }
          }
        }
        const cavity = Math.max(minFloor, 1.0 - Math.min(0.52, occ * occScale));
        const skyHemi = isMountain ? (0.90 + 0.10 * Math.max(0, Math.min(1, vny * 0.5 + 0.5)))
          : (0.86 + 0.14 * Math.max(0, Math.min(1, vny * 0.5 + 0.5)));
        let ground = 1.0;
        if (isGrounded && spanY > 0.6) {
          const hNorm = (vy - minY) / spanY;
          ground = 0.80 + 0.20 * smoothstep(0.0, 0.13, hNorm);
        }
        const finalAO = Math.max(minFloor, Math.min(1.0, cavity * skyHemi * ground));
        aoArr[i] = Math.round(finalAO * 255);
      }
      meshResults.push(aoArr);
    }
  }

  const packed = Buffer.allocUnsafe(totalVerts);
  let cursor = 0;
  let sum = 0, minV = 255, maxV = 0;
  for (const arr of meshResults) {
    for (let i = 0; i < arr.length; i++) {
      const v = arr[i];
      packed[cursor++] = v;
      sum += v;
      if (v < minV) minV = v;
      if (v > maxV) maxV = v;
    }
  }
  return {
    b64: packed.toString("base64"),
    stats: { verts: totalVerts, min: (minV / 255).toFixed(2), mean: (sum / Math.max(1, totalVerts) / 255).toFixed(2), max: (maxV / 255).toFixed(2) }
  };
}

const t0 = Date.now();
for (const file of fs.readdirSync(MODELS_DIR).sort()) {
  if (!file.endsWith(".glb")) continue;
  const key = file.replace(/\.glb$/, "");
  const buf = fs.readFileSync(path.join(MODELS_DIR, file));
  totalRaw += buf.length;
  glbMap[key] = buf.toString("base64");
  const baked = bakePackAO(key, buf);
  aoMap[key] = baked.b64;
  console.log(`  AO baked ${key.padEnd(18)} verts=${String(baked.stats.verts).padStart(6)} min=${baked.stats.min} mean=${baked.stats.mean} max=${baked.stats.max}`);
}
console.log(`AO bake finished in ${((Date.now() - t0) / 1000).toFixed(2)}s`);

const runtimeLoader = `/* Auto-generated by blender/pack_bundle.js — Castle Warrior Blender 5.3 GLB Assets + Baked Vertex AO */
(function (global) {
  'use strict';
  var GLB_B64 = ${JSON.stringify(glbMap)};
  var AO_B64 = ${JSON.stringify(aoMap)};
  var parsedPacks = {};
  var materialHooks = null;

  function b64ToArrayBuffer(b64) {
    var bin = atob(b64);
    var len = bin.length;
    var bytes = new Uint8Array(len);
    for (var i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
    return bytes.buffer;
  }

  function b64ToUint8(b64) {
    if (!b64) return null;
    var bin = atob(b64);
    var len = bin.length;
    var bytes = new Uint8Array(len);
    for (var i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
    return bytes;
  }

  var COMP_SIZES = { 5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4 };
  var TYPE_COUNTS = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };

  function readAccessor(gltf, binBuf, binByteOffset, accIdx) {
    var acc = gltf.accessors[accIdx];
    var bv = gltf.bufferViews[acc.bufferView];
    var count = acc.count;
    var numComp = TYPE_COUNTS[acc.type] || 1;
    var compSize = COMP_SIZES[acc.componentType] || 4;
    var byteStride = bv.byteStride || (numComp * compSize);
    var baseOffset = binByteOffset + (bv.byteOffset || 0) + (acc.byteOffset || 0);
    var dv = new DataView(binBuf);

    // Fast path for tightly packed Float32 / Uint16 / Uint32
    if (byteStride === numComp * compSize && !acc.normalized) {
      if (acc.componentType === 5126) {
        return new Float32Array(binBuf, baseOffset, count * numComp);
      }
      if (acc.componentType === 5123 && numComp === 1) {
        return new Uint16Array(binBuf, baseOffset, count);
      }
      if (acc.componentType === 5125 && numComp === 1) {
        return new Uint32Array(binBuf, baseOffset, count);
      }
    }

    // General path (handles normalized Uint8/Uint16 vertex colors & strided views)
    var out = acc.type === 'SCALAR' && !acc.normalized && acc.componentType !== 5126
      ? (acc.componentType === 5125 ? new Uint32Array(count) : new Uint16Array(count))
      : new Float32Array(count * numComp);
    var normDiv = acc.normalized
      ? (acc.componentType === 5121 ? 255.0 : acc.componentType === 5123 ? 65535.0 : 1.0)
      : 1.0;

    for (var i = 0; i < count; i++) {
      var off = baseOffset + i * byteStride;
      for (var c = 0; c < numComp; c++) {
        var co = off + c * compSize;
        var val;
        if (acc.componentType === 5126) val = dv.getFloat32(co, true);
        else if (acc.componentType === 5123) val = dv.getUint16(co, true) / normDiv;
        else if (acc.componentType === 5121) val = dv.getUint8(co) / normDiv;
        else if (acc.componentType === 5125) val = dv.getUint32(co, true);
        else if (acc.componentType === 5122) val = dv.getInt16(co, true) / normDiv;
        else val = dv.getInt8(co) / normDiv;
        out[i * numComp + c] = val;
      }
    }
    return out;
  }

  function generateBoxUVs(posArr, normArr) {
    var vCount = posArr.length / 3;
    var uvs = new Float32Array(vCount * 2);
    for (var i = 0; i < vCount; i++) {
      var x = posArr[i * 3], y = posArr[i * 3 + 1], z = posArr[i * 3 + 2];
      var nx = Math.abs(normArr ? normArr[i * 3] : 0);
      var ny = Math.abs(normArr ? normArr[i * 3 + 1] : 1);
      var nz = Math.abs(normArr ? normArr[i * 3 + 2] : 0);
      var u, v;
      if (ny >= nx && ny >= nz) { u = x * 0.45; v = z * 0.45; }
      else if (nx >= nz) { u = z * 0.45; v = y * 0.45; }
      else { u = x * 0.45; v = y * 0.45; }
      uvs[i * 2] = u;
      uvs[i * 2 + 1] = v;
    }
    return uvs;
  }

  function parsePack(packName) {
    if (parsedPacks[packName]) return parsedPacks[packName];
    var b64 = GLB_B64[packName];
    if (!b64 || typeof THREE === 'undefined') return null;

    var buf = b64ToArrayBuffer(b64);
    var aoBytes = b64ToUint8(AO_B64[packName]);
    var aoCursor = 0;
    var dv = new DataView(buf);
    var magic = dv.getUint32(0, true);
    if (magic !== 0x46546C67) throw new Error('Invalid GLB magic for ' + packName);

    var jsonLen = dv.getUint32(12, true);
    var jsonBytes = new Uint8Array(buf, 20, jsonLen);
    var jsonText = typeof TextDecoder !== 'undefined'
      ? new TextDecoder('utf-8').decode(jsonBytes)
      : String.fromCharCode.apply(null, jsonBytes);
    var gltf = JSON.parse(jsonText);

    var binHeaderOffset = 20 + jsonLen;
    var binByteOffset = binHeaderOffset + 8;

    // Parse glTF material descriptors
    var matDefs = (gltf.materials || []).map(function (m) {
      var pbr = m.pbrMetallicRoughness || {};
      var bc = pbr.baseColorFactor || [1, 1, 1, 1];
      var ef = m.emissiveFactor || [0, 0, 0];
      var extEm = m.extensions && m.extensions.KHR_materials_emissive_strength
        ? m.extensions.KHR_materials_emissive_strength.emissiveStrength : 1.0;
      return {
        name: m.name || 'default',
        baseColor: bc,
        roughness: pbr.roughnessFactor != null ? pbr.roughnessFactor : 0.78,
        metallic: pbr.metallicFactor != null ? pbr.metallicFactor : 0.0,
        emissive: ef,
        emissiveIntensity: extEm,
        doubleSided: !!m.doubleSided
      };
    });

    // Parse meshes into cached primitive geometry + material definitions
    var parsedMeshes = (gltf.meshes || []).map(function (meshDef) {
      return {
        name: meshDef.name || '',
        primitives: meshDef.primitives.map(function (prim) {
          var geo = new THREE.BufferGeometry();
          var pos = readAccessor(gltf, buf, binByteOffset, prim.attributes.POSITION);
          geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
          var vCount = pos.length / 3;

          var norm = null;
          if (prim.attributes.NORMAL != null) {
            norm = readAccessor(gltf, buf, binByteOffset, prim.attributes.NORMAL);
            geo.setAttribute('normal', new THREE.BufferAttribute(norm, 3));
          }

          if (prim.attributes.TEXCOORD_0 != null) {
            var uv = readAccessor(gltf, buf, binByteOffset, prim.attributes.TEXCOORD_0);
            geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
          } else {
            geo.setAttribute('uv', new THREE.BufferAttribute(generateBoxUVs(pos, norm), 2));
          }

          var hasColor = false;
          if (prim.attributes.COLOR_0 != null) {
            var colRaw = readAccessor(gltf, buf, binByteOffset, prim.attributes.COLOR_0);
            var accCol = gltf.accessors[prim.attributes.COLOR_0];
            var colStride = TYPE_COUNTS[accCol.type] || 4;
            var rgb = new Float32Array((colRaw.length / colStride) * 3);
            for (var ci = 0, vi = 0, ai = 0; ci < colRaw.length; ci += colStride, vi += 3, ai++) {
              var aoMul = aoBytes ? (aoBytes[aoCursor + ai] / 255.0) : 1.0;
              rgb[vi] = colRaw[ci] * aoMul;
              rgb[vi + 1] = colRaw[ci + 1] * aoMul;
              rgb[vi + 2] = colRaw[ci + 2] * aoMul;
            }
            if (aoBytes) aoCursor += vCount;
            geo.setAttribute('color', new THREE.BufferAttribute(rgb, 3));
            hasColor = true;
          } else if (aoBytes && aoCursor + vCount <= aoBytes.length) {
            var aoRgb = new Float32Array(vCount * 3);
            for (var av = 0; av < vCount; av++) {
              var a = aoBytes[aoCursor + av] / 255.0;
              aoRgb[av * 3] = a;
              aoRgb[av * 3 + 1] = a;
              aoRgb[av * 3 + 2] = a;
            }
            aoCursor += vCount;
            geo.setAttribute('color', new THREE.BufferAttribute(aoRgb, 3));
            hasColor = true;
          }

          if (prim.indices != null) {
            var idx = readAccessor(gltf, buf, binByteOffset, prim.indices);
            geo.setIndex(new THREE.BufferAttribute(idx, 1));
          }
          if (!norm) geo.computeVertexNormals();
          geo.computeBoundingSphere();

          var md = prim.material != null ? matDefs[prim.material] : {
            name: 'default', baseColor: [1, 1, 1, 1], roughness: 0.8, metallic: 0,
            emissive: [0, 0, 0], emissiveIntensity: 1, doubleSided: false
          };
          return { geometry: geo, matDef: md, hasVertexColors: hasColor };
        })
      };
    });

    // Map node names -> parsed mesh + local transform
    var nodesByName = {};
    (gltf.nodes || []).forEach(function (nd) {
      if (nd.mesh == null) return;
      nodesByName[nd.name || ('node_' + nd.mesh)] = {
        mesh: parsedMeshes[nd.mesh],
        translation: nd.translation || null,
        rotation: nd.rotation || null,
        scale: nd.scale || null
      };
    });

    var pack = { nodes: nodesByName, meshes: parsedMeshes };
    parsedPacks[packName] = pack;
    return pack;
  }

  var baseMatCache = {};
  function makeStandardMaterial(md, hasVertexColors, theme) {
    var themeKey = theme ? (theme.stone + '|' + theme.main + '|' + theme.roof + '|' + theme.accent + '|' + theme.banner + '|' + (theme.darkStone || '')) : '';
    var key = md.name + '|' + (hasVertexColors ? 1 : 0) + '|' + themeKey;
    if (baseMatCache[key]) return baseMatCache[key];

    var col = new THREE.Color().setRGB(md.baseColor[0], md.baseColor[1], md.baseColor[2]);
    if (theme) {
      if (md.name === 'theme_stone' && theme.stone != null) col.setHex(theme.stone);
      else if (md.name === 'theme_stone_dark' && (theme.darkStone != null || theme.stone != null)) {
        col.setHex(theme.darkStone != null ? theme.darkStone : theme.stone);
        if (theme.darkStone == null) col.multiplyScalar(0.78);
      }
      else if (md.name === 'theme_main' && theme.main != null) col.setHex(theme.main);
      else if (md.name === 'theme_roof' && theme.roof != null) col.setHex(theme.roof);
      else if (md.name === 'theme_accent' && theme.accent != null) col.setHex(theme.accent);
      else if (md.name === 'theme_banner' && theme.banner != null) col.setHex(theme.banner);
    }

    var opts = {
      color: col,
      roughness: md.roughness,
      metalness: md.metallic,
      vertexColors: hasVertexColors,
      side: md.doubleSided ? THREE.DoubleSide : THREE.FrontSide
    };
    if (md.emissive && (md.emissive[0] > 0.001 || md.emissive[1] > 0.001 || md.emissive[2] > 0.001)) {
      opts.emissive = new THREE.Color().setRGB(md.emissive[0], md.emissive[1], md.emissive[2]);
      opts.emissiveIntensity = Math.min(2.4, md.emissiveIntensity || 1.0);
    }

    var m = new THREE.MeshStandardMaterial(opts);
    m.name = md.name;
    if (typeof materialHooks === 'function') materialHooks(m, md, hasVertexColors, theme);
    baseMatCache[key] = m;
    return m;
  }

  function instantiate(packName, nodeName, opts) {
    opts = opts || {};
    var pack = parsePack(packName);
    if (!pack) return null;
    var entry = nodeName ? pack.nodes[nodeName] : pack.nodes[Object.keys(pack.nodes)[0]];
    if (!entry) return null;

    var grp = new THREE.Group();
    grp.name = nodeName || packName;
    if (entry.translation) grp.position.set(entry.translation[0], entry.translation[1], entry.translation[2]);
    if (entry.rotation) grp.quaternion.set(entry.rotation[0], entry.rotation[1], entry.rotation[2], entry.rotation[3]);
    if (entry.scale) grp.scale.set(entry.scale[0], entry.scale[1], entry.scale[2]);

    entry.mesh.primitives.forEach(function (prim) {
      var mat = opts.material || makeStandardMaterial(prim.matDef, prim.hasVertexColors, opts.theme);
      var mesh = new THREE.Mesh(prim.geometry, mat);
      mesh.castShadow = opts.castShadow !== false;
      mesh.receiveShadow = opts.receiveShadow !== false;
      mesh.userData.matName = prim.matDef.name;
      if (opts.noMerge) mesh.userData.noMerge = true;
      grp.add(mesh);
    });
    return grp;
  }

  function getGeometry(packName, nodeName, primIdx) {
    var pack = parsePack(packName);
    if (!pack) return null;
    var entry = nodeName ? pack.nodes[nodeName] : pack.nodes[Object.keys(pack.nodes)[0]];
    if (!entry) return null;
    var p = entry.mesh.primitives[primIdx || 0];
    return p ? p.geometry : null;
  }

  global.CastleWarriorModels = {
    setMaterialHook: function (fn) { materialHooks = fn; baseMatCache = {}; },
    instantiate: instantiate,
    getGeometry: getGeometry,
    packs: Object.keys(GLB_B64)
  };
})(typeof window !== 'undefined' ? window : globalThis);
`;

fs.writeFileSync(OUT_FILE, runtimeLoader, "utf8");
console.log(
  `Wrote ${OUT_FILE} (${(fs.statSync(OUT_FILE).size / 1024 / 1024).toFixed(2)} MB, ${Object.keys(glbMap).length} GLB packs, raw ${(totalRaw / 1024 / 1024).toFixed(2)} MB)`
);
