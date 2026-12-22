// DVP Copilot demo page: 3D results viewer (left) and the agent's live steps and summary (right).
import * as THREE from "three";
import { OrbitControls } from "/static/vendor/OrbitControls.js";
import { RoomEnvironment } from "/static/vendor/RoomEnvironment.js";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
// the model's replies use a little Markdown: bold, inline code, bullets and line breaks
const md = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>")
  .replace(/^\s*[-*] (.*)$/gm, "• $1").replace(/^#+ /gm, "").replace(/\n/g, "<br>");
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---------------------------------------------------------------- viewer
const host = $("canvas-host");
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.max(devicePixelRatio, 1.5)); // supersample on 1x screens, on top of MSAA
renderer.toneMapping = THREE.NeutralToneMapping; // keeps the contour hues true
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
host.appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture; // studio reflections
const camera = new THREE.PerspectiveCamera(32, 1, 1, 50000);
camera.up.set(0, 0, 1); // model axes: x forward, y left, z up
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
scene.add(new THREE.HemisphereLight(0xffffff, 0xdfe4ea, 0.5));
const sun = new THREE.DirectionalLight(0xffffff, 1.4);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.radius = 6;
sun.shadow.bias = -0.0005;
scene.add(sun, sun.target);
// a floor that only shows the frame's soft shadow and a faint reflection
const floor = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({ opacity: 0.16 }));
floor.receiveShadow = true;
const mirror = new THREE.Group(); // the frame upside down under a fading floor: a cheap reflection
const BG = 0xf6f7f9; // matches .viewer's background
const fade = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ color: BG, transparent: true, opacity: 0.88, toneMapped: false }));
mirror.scale.z = -1;
scene.add(floor, mirror, fade);

// put the floor just under the frame and aim the sun's shadow at it
function stage(f) {
  const z = f.nodes.map((p) => p[2]), box = new THREE.Box3().setFromArray(f.nodes.flat());
  const c = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3()).length();
  floorZ = Math.min(...z) - 0.12 * size;
  mirror.position.z = 2 * floorZ;
  for (const [m, dz] of [[floor, 1], [fade, 0]]) { m.position.set(c.x, c.y, floorZ + dz); m.scale.setScalar(size * 8); }
  sun.position.set(c.x - 0.25 * size, c.y - 0.45 * size, c.z + 1.4 * size);
  sun.target.position.copy(c).setZ(floorZ);
  Object.assign(sun.shadow.camera, { left: -size, right: size, top: size, bottom: -size, near: 1, far: 4 * size });
  sun.shadow.camera.updateProjectionMatrix();
}

const BANDS = 9; // banded contour, like a post-processor's default legend
const RAINBOW = ["#1f3fd1", "#1a7fe6", "#19b8e0", "#1fc98f", "#5fd33a", "#c3dd25", "#f2d21b", "#f59a17", "#e33a1c"];
const NEUTRAL = new THREE.Color("#A9B4C2"), DIMMED = new THREE.Color("#D3D8DE");
const CONTOURS = {
  vm: { name: "von Mises stress", unit: "MPa", element: true },
  umag: { name: "Displacement magnitude", unit: "mm" },
  ux: { name: "Displacement X", unit: "mm" },
  uy: { name: "Displacement Y", unit: "mm" },
  uz: { name: "Displacement Z", unit: "mm" },
};
const GROUP = { head: "steering head", top: "top tube", down: "down tube", cradle: "cradle rail",
  seat_rail: "seat rail", seat_stay: "seat stay", cross: "cross tube" };

let joints = null, floorZ = 0;
let frame = null, field = null, tubes = [], extras = new THREE.Group(), undeformed = null, picked = -1;
const view = { contour: "vm", scale: 0, autoScale: 1, hot: 3, thr: 0, anim: false, phase: 0 };
scene.add(extras);

function resize() {
  const { clientWidth: w, clientHeight: h } = host;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  camera.setViewOffset(w, h, 0, ($("dock")?.offsetHeight ?? 0) / 2, w, h); // centre the model in the space above the dock
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(host);

function buildFrame(f) {
  tubes.forEach((m) => { scene.remove(m); m.geometry.dispose(); m.material.dispose(); });
  if (undeformed) scene.remove(undeformed);
  if (joints) { scene.remove(joints); joints.geometry.dispose(); }
  mirror.clear();
  const PAINT = { roughness: .32, metalness: .05, clearcoat: .8, clearcoatRoughness: .12 }; // clear-coated steel
  const ghostPaint = new THREE.MeshPhysicalMaterial({ ...PAINT, vertexColors: true, side: THREE.DoubleSide }); // the mirror flips faces
  tubes = f.elements.map(([a, b], i) => {
    const [od] = f.gauges[f.groups[i]];
    const geo = new THREE.CylinderGeometry(od / 2, od / 2, 1, 40, 1, true); // 40 sides: round in close-ups
    geo.setAttribute("color", new THREE.BufferAttribute(new Float32Array(geo.attributes.position.count * 3), 3));
    const mesh = new THREE.Mesh(geo, new THREE.MeshPhysicalMaterial({ ...PAINT, vertexColors: true, transparent: true }));
    mesh.castShadow = true;
    mesh.userData = { i, a, b };
    scene.add(mesh);
    const ghost = new THREE.Mesh(geo, ghostPaint); // the reflection shares geometry, so it shares the colours too
    ghost.userData.of = mesh;
    mirror.add(ghost);
    return mesh;
  });
  // a ball at every node rounds off the tube joints
  const r = new Array(f.nodes.length).fill(0);
  f.elements.forEach(([a, b], i) => { const od = f.gauges[f.groups[i]][0]; r[a] = Math.max(r[a], od / 2); r[b] = Math.max(r[b], od / 2); });
  joints = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 32, 16), new THREE.MeshPhysicalMaterial(PAINT), f.nodes.length);
  const adj = f.nodes.map(() => []);
  f.elements.forEach(([a, b], i) => { adj[a].push(i); adj[b].push(i); });
  joints.userData = { r, adj };
  joints.castShadow = true;
  for (let n = 0; n < f.nodes.length; n++) joints.setColorAt(n, NEUTRAL);
  scene.add(joints);
  const pts = f.elements.flatMap(([a, b]) => [...f.nodes[a], ...f.nodes[b]]);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
  undeformed = new THREE.LineSegments(g, new THREE.LineDashedMaterial({ color: 0x5b6676, dashSize: 14, gapSize: 9, transparent: true, opacity: .6 }));
  undeformed.computeLineDistances();
  undeformed.visible = false;
  scene.add(undeformed);
}

const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _d = new THREE.Vector3(), Y = new THREE.Vector3(0, 1, 0);
const pos = (n, s) => {
  const p = frame.nodes[n];
  if (!field || !s) return [p[0], p[1], p[2]];
  const u = field.disp[n];
  return [p[0] + s * u[0], p[1] + s * u[1], p[2] + s * u[2]];
};
function place(s) {
  for (const m of tubes) {
    _a.set(...pos(m.userData.a, s)); _b.set(...pos(m.userData.b, s));
    _d.subVectors(_b, _a);
    const len = _d.length();
    m.position.addVectors(_a, _b).multiplyScalar(.5);
    m.scale.set(1, len, 1);
    m.quaternion.setFromUnitVectors(Y, _d.normalize());
  }
  const { r } = joints.userData, M = new THREE.Matrix4(), q = new THREE.Quaternion();
  for (let n = 0; n < r.length; n++) {
    _a.set(...pos(n, s));
    joints.setMatrixAt(n, M.compose(_a, q, _b.setScalar(r[n] || 0.001)));
  }
  joints.instanceMatrix.needsUpdate = true;
  for (const g of mirror.children) { const m = g.userData.of; g.position.copy(m.position); g.quaternion.copy(m.quaternion); g.scale.copy(m.scale); }
}

// result values: per node (displacements) or per element (stress)
function nodal(key) {
  return field.disp.map((u) => key === "umag" ? Math.hypot(...u) : u["xyz".indexOf(key[1])]);
}
function elementValues(key) {
  if (key === "vm") return field.von_mises;
  const v = nodal(key);
  return field.elements.map(([a, b]) => (Math.abs(v[a]) > Math.abs(v[b]) ? v[a] : v[b]));
}
function range(key) {
  const vals = key === "vm" ? field.von_mises : nodal(key);
  return [Math.min(...vals), Math.max(...vals)];
}
function band(v, lo, hi) {
  const k = hi > lo ? Math.floor(((v - lo) / (hi - lo)) * BANDS) : BANDS - 1;
  return new THREE.Color(RAINBOW[Math.max(0, Math.min(BANDS - 1, k))]);
}
function colour(mix = 1) {
  const key = view.contour, c = CONTOURS[key];
  const [lo, hi] = field ? range(key) : [0, 1];
  const thr = lo + (hi - lo) * view.thr / 100;
  const nv = field && !c.element ? nodal(key) : null;
  const ev = field ? elementValues(key) : null;
  for (const m of tubes) {
    const { i, a, b } = m.userData;
    const geo = m.geometry, p = geo.attributes.position, col = geo.attributes.color;
    const below = field && view.thr > 0 && Math.abs(ev[i]) < Math.abs(thr) && !(lo < 0 && ev[i] >= thr);
    for (let k = 0; k < p.count; k++) {
      let target = NEUTRAL;
      if (field) target = below ? DIMMED : band(c.element ? ev[i] : (p.getY(k) > 0 ? nv[b] : nv[a]), lo, hi);
      const out = NEUTRAL.clone().lerp(target, mix);
      col.setXYZ(k, out.r, out.g, out.b);
    }
    col.needsUpdate = true;
    m.material.opacity = below ? .35 : 1;
    m.material.emissive.set(i === picked ? 0x554400 : 0x000000);
  }
  // each joint takes the colour of its most loaded tube, or its own nodal value
  const { adj } = joints.userData;
  for (let n = 0; n < adj.length; n++) {
    let target = NEUTRAL;
    if (field && adj[n].length) {
      const top = adj[n].reduce((p, q) => (Math.abs(ev[q]) > Math.abs(ev[p]) ? q : p));
      const below = view.thr > 0 && Math.abs(ev[top]) < Math.abs(thr) && !(lo < 0 && ev[top] >= thr);
      target = below ? DIMMED : band(c.element ? ev[top] : nv[n], lo, hi);
    }
    joints.setColorAt(n, NEUTRAL.clone().lerp(target, mix));
  }
  joints.instanceColor.needsUpdate = true;
  legend(lo, hi);
}

function legend(lo, hi) {
  const el = $("legend");
  if (!field) { el.hidden = true; return; }
  const c = CONTOURS[view.contour];
  const step = (hi - lo) / BANDS, fmt = (v) => Math.abs(hi - lo) < 1 ? v.toFixed(3) : Math.abs(hi) < 100 ? v.toFixed(2) : v.toFixed(1);
  let rows = `<div></div><div class="v">${fmt(hi)}</div>`; // labels sit on the band boundaries
  for (let k = BANDS - 1; k >= 0; k--) rows += `<div class="sw" style="background:${RAINBOW[k]}"></div><div class="v">${fmt(lo + step * k)}</div>`;
  const ev = elementValues(view.contour);
  const iMax = ev.indexOf(Math.max(...ev)), iMin = ev.indexOf(Math.min(...ev));
  el.innerHTML = `<div class="ttl">${c.name}, ${c.unit}</div><div class="bands">${rows}</div>
    <div class="ext">Max ${fmt(ev[iMax])} at element ${field.element_ids[iMax]}<br>Min ${fmt(ev[iMin])} at element ${field.element_ids[iMin]}
    <br>Deformed x${Math.round(view.scale)}</div>`;
  el.hidden = false;
}

function markers() {
  extras.clear();
  if (!$("bcs").checked) return;
  const s = currentScale();
  const size = 40;
  for (const c of field?.constraints ?? []) for (const n of c.nodes) {
    const cone = new THREE.Mesh(new THREE.ConeGeometry(size * .45, size, 4), new THREE.MeshStandardMaterial({ color: 0x2b7bd6 }));
    cone.rotation.x = Math.PI / 2; // point up at the node (+z)
    const p = pos(n, s);
    cone.position.set(p[0], p[1], p[2] - size * .6);
    extras.add(cone);
  }
  for (const ld of field?.loads ?? []) {
    const axis = "xyz".indexOf(ld.direction[1]), sign = ld.direction[0] === "-" ? -1 : 1;
    const dir = new THREE.Vector3(); dir.setComponent(axis, sign);
    for (const n of ld.nodes) {
      const tip = new THREE.Vector3(...pos(n, s));
      extras.add(new THREE.ArrowHelper(dir, tip.clone().addScaledVector(dir, -80), 72, 0x1b2433, 22, 12));
    }
  }
}

function hotspots() {
  const list = [];
  if (field && view.hot > 0) {
    const ev = elementValues(view.contour).map(Math.abs);
    const order = ev.map((v, i) => i).sort((p, q) => ev[q] - ev[p]);
    const mid = (i) => { const [a, b] = field.elements[i]; return field.nodes[a].map((v, k) => (v + field.nodes[b][k]) / 2); };
    for (const i of order) { // one marker per region: skip elements within 120 mm of a hotspot already listed
      if (list.length >= view.hot) break;
      const m = mid(i);
      if (list.some((j) => Math.hypot(...mid(j).map((v, k) => v - m[k])) < 120)) continue;
      list.push(i);
    }
  }
  const c = CONTOURS[view.contour], ev = field ? elementValues(view.contour) : [];
  $("labels").innerHTML = list.map((i, k) => `<div class="hot" data-i="${i}"><div class="tag"><b>${k + 1}</b>${ev[i].toFixed(c.unit === "MPa" ? 1 : 3)} ${c.unit}, ${GROUP[field.groups[i]] ?? field.groups[i]} E${field.element_ids[i]}</div><div class="stem"></div><div class="dot"></div></div>`).join("");
}
const _m = new THREE.Vector3();
function placeLabels() {
  const { clientWidth: w, clientHeight: h } = host;
  for (const el of $("labels").children) {
    tubes[+el.dataset.i].getWorldPosition(_m).project(camera);
    el.style.left = `${(_m.x + 1) / 2 * w}px`;
    el.style.top = `${(1 - _m.y) / 2 * h}px`;
    el.style.display = _m.z < 1 ? "" : "none";
  }
}

function bounds() {
  const box = new THREE.Box3();
  tubes.forEach((m) => box.expandByObject(m));
  return box;
}
function setView(name) {
  const box = bounds(), c = box.getCenter(new THREE.Vector3()), r = box.getSize(new THREE.Vector3()).length();
  const dirs = { iso: [-0.9, -1.4, 0.75], side: [0, -1, 0.02], front: [1, 0, 0.02], top: [0.001, 0, 1] };
  const d = new THREE.Vector3(...(dirs[name] ?? camera.position.clone().sub(controls.target).normalize().toArray())).normalize();
  camera.position.copy(c).addScaledVector(d, r * 1.15 / Math.tan(camera.fov * Math.PI / 360) / 2 / Math.min(1, camera.aspect));
  controls.target.copy(c);
  controls.update();
}

const currentScale = () => view.anim ? view.scale * (0.5 - 0.5 * Math.cos(view.phase)) : view.scale;
function redraw() { place(currentScale()); colour(); markers(); hotspots(); }

// one orchestrated moment: results grow from the grey undeformed frame into the deformed contour
function reveal() {
  const t0 = performance.now(), dur = reduceMotion ? 1 : 1400 * (window.dvp?.slow ?? 1);
  const target = view.scale;
  (function tick(now) {
    const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);
    place(target * e); colour(e);
    if (k < 1) requestAnimationFrame(tick); else { markers(); hotspots(); }
  })(t0);
}

function resetViewer() {
  if (!frame) return;
  field = null; picked = -1; view.anim = false;
  $("animate").setAttribute("aria-pressed", false);
  buildFrame(frame); stage(frame); place(0); colour(0); markers(); hotspots();
  $("badge").hidden = $("probe").hidden = true;
  document.querySelectorAll(".dock select, .dock input[type=range], #undeformed, #animate").forEach((el) => (el.disabled = true));
  $("hud-title").innerHTML = `Baseline frame<small>${frame.nodes.length} nodes, ${frame.elements.length} beam elements, ${Object.keys(frame.gauges).length} tube groups. Run a check to see results.</small>`;
}

function loadField(f, summary) {
  field = f;
  buildFrame(f); stage(f); // tube sizes may differ from the baseline (a requested gauge change)
  const size = Math.max(...[0, 1, 2].map((k) => Math.max(...f.nodes.map((p) => p[k])) - Math.min(...f.nodes.map((p) => p[k]))));
  const dmax = Math.max(...f.disp.map((u) => Math.hypot(...u)));
  view.autoScale = dmax > 0 ? Math.round(0.08 * size / dmax) : 1; // largest displacement drawn at 8% of the frame
  view.scale = view.autoScale;
  view.thr = 0; picked = -1; $("probe").hidden = true;
  const sc = $("scale"); sc.max = view.autoScale * 4; sc.value = view.autoScale;
  $("scale-out").textContent = `x${view.autoScale}`;
  $("thr").value = 0; $("thr-out").textContent = "min";
  document.querySelectorAll(".dock [disabled]").forEach((el) => (el.disabled = false));
  $("undeformed").checked = true; undeformed.visible = true;
  const r = summary?.results, cl = summary?.clause;
  $("hud-title").innerHTML = `${esc(cl?.id)}: ${esc(cl?.title)}<small>${esc(summary?.load_case?.gauges && Object.keys(summary.load_case.gauges).length ? "Modified tubes: " + Object.entries(summary.load_case.gauges).map(([g, v]) => `${GROUP[g] ?? g} ${v}`).join(", ") : "Baseline tube sizes")}, linear static, CalculiX</small>`;
  const badge = $("badge");
  if (r) {
    const v = r.verdicts[0];
    badge.className = `verdict-badge ${r.overall.toLowerCase()}`;
    badge.innerHTML = `${r.overall}<small>${esc(v.criterion)}: ${v.value.toFixed(v.unit === "mm" ? 3 : 1)} / ${v.limit.toFixed(v.unit === "mm" ? 1 : 1)} ${v.unit}</small>`;
    badge.hidden = false;
  }
  // open on the result that governs the verdict: the criterion with the highest utilisation
  const gov = r ? [...r.verdicts].sort((p, q) => q.value / q.limit - p.value / p.limit)[0] : null;
  view.contour = !gov || gov.unit === "MPa" ? "vm" : /^max displacement/.test(gov.criterion) ? "umag" : `u${gov.criterion.trim().slice(-1)}`;
  $("contour").value = view.contour;
  place(0);
  setView("iso");
  reveal();
}

// probe: click a tube to read its values
const ray = new THREE.Raycaster(), ptr = new THREE.Vector2();
let down = null;
renderer.domElement.addEventListener("pointerdown", (e) => (down = [e.clientX, e.clientY]));
renderer.domElement.addEventListener("pointerup", (e) => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
  const r = renderer.domElement.getBoundingClientRect();
  ptr.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ptr, camera);
  const hit = ray.intersectObjects(tubes)[0];
  picked = hit ? hit.object.userData.i : -1;
  probe();
  colour();
});
function probe() {
  const el = $("probe");
  if (picked < 0) { el.hidden = true; return; }
  const f = field ?? frame, i = picked, [od, t] = f.gauges[f.groups[i]];
  let rows = `<dt>Tube</dt><dd>${GROUP[f.groups[i]] ?? f.groups[i]}, ${od} x ${t} mm</dd>`;
  if (field) {
    const [a, b] = field.elements[i], ua = field.disp[a], ub = field.disp[b];
    rows += `<dt>von Mises</dt><dd>${field.von_mises[i].toFixed(1)} MPa</dd>
      <dt>Node ${field.node_ids[a]} |U|</dt><dd>${Math.hypot(...ua).toFixed(3)} mm</dd>
      <dt>Node ${field.node_ids[b]} |U|</dt><dd>${Math.hypot(...ub).toFixed(3)} mm</dd>`;
  }
  el.innerHTML = `<h3>Element ${f.element_ids[i]}</h3><dl>${rows}</dl>`;
  el.hidden = false;
}

// dock controls
$("contour").onchange = (e) => { view.contour = e.target.value; redraw(); };
$("scale").oninput = (e) => { view.scale = +e.target.value; $("scale-out").textContent = `x${view.scale}`; redraw(); };
$("hot").oninput = (e) => { view.hot = +e.target.value; $("hot-out").textContent = view.hot; hotspots(); };
$("thr").oninput = (e) => {
  view.thr = +e.target.value;
  const [lo, hi] = range(view.contour);
  $("thr-out").textContent = view.thr ? `${(lo + (hi - lo) * view.thr / 100).toFixed(view.contour === "vm" ? 0 : 2)} ${CONTOURS[view.contour].unit}` : "min";
  colour();
};
$("undeformed").onchange = (e) => (undeformed.visible = e.target.checked);
$("bcs").onchange = markers;
$("animate").onclick = (e) => {
  view.anim = !view.anim; view.phase = 0;
  e.target.setAttribute("aria-pressed", view.anim);
  if (!view.anim) redraw();
};
document.querySelectorAll(".views button").forEach((b) => (b.onclick = () => setView(b.dataset.view)));

let lastFrame = 0;
renderer.setAnimationLoop((now) => {
  if (now - lastFrame < (window.dvp?.frameMs ?? 0)) return; // the demo recorder throttles rendering to free the CPU
  lastFrame = now;
  if (view.anim && field) { view.phase += 0.045; place(currentScale()); markers(); }
  controls.update();
  renderer.render(scene, camera);
  placeLabels();
});

// ---------------------------------------------------------------- chat
const recorded = document.body.classList.contains("recorded"); // the static demo on the portfolio (export_demo.py)
let info = null, mode = "replay", busy = false, demo = null, nextIdx = 0;
const log = $("log");
const scrollDown = () => (log.scrollTop = log.scrollHeight);
function add(html, cls = "") {
  $("empty")?.remove();
  const d = document.createElement("div");
  d.className = cls; d.innerHTML = html;
  log.appendChild(d); scrollDown();
  return d;
}

function stepHtml(ev) {
  const body = JSON.stringify({ arguments: ev.arguments, result: ev.result }, null, 1);
  return `<details><summary><span>${esc(ev.title)}</span><span class="ms">${(ev.ms / 1000).toFixed(1)} s</span></summary><pre>${esc(body.length > 6000 ? body.slice(0, 6000) + "\n..." : body)}</pre></details><div class="detail">${esc(ev.detail)}</div>`;
}

function cardHtml(s, model) {
  const r = s.results;
  if (!r && !s.clause) return "";
  const cls = r ? r.overall.toLowerCase() : "none";
  const lc = s.load_case;
  const fix = (v, u) => v.toFixed(u === "mm" ? 3 : 1);
  const crit = r ? r.verdicts.map((v) => {
    const pct = Math.min(100, (v.value / v.limit) * 100);
    return `<span>${esc(v.criterion)}</span><span><b>${fix(v.value, v.unit)}</b> / ${fix(v.limit, v.unit)} ${v.unit} (${Math.round(v.value / v.limit * 100)}%)</span><span class="bar"><i class="${v.passed ? "" : "over"}" style="width:${pct}%"></i></span>`;
  }).join("") : "";
  return `<div class="banner ${cls}"><strong>${r ? r.overall : "NOT SOLVED"}</strong><span>${esc(s.clause.id)}: ${esc(s.clause.title)}<br>${esc(s.clause.component)}</span></div>
  <section><h4>What was checked</h4><p>${esc(s.clause.intent)}</p></section>
  <section><h4>Load case, taken from the clause</h4><ul>${lc.loads.map((l) => `<li>${esc(l)}</li>`).join("")}${lc.constraints.map((c) => `<li>Fixed ${esc(c)}</li>`).join("")}
    <li>Material ${esc(lc.material)}${Object.keys(lc.gauges).length ? "; tubes changed: " + Object.entries(lc.gauges).map(([g, v]) => `${esc(GROUP[g] ?? g)} ${esc(v)}`).join(", ") : ""}</li></ul></section>
  <section><h4>Model checks before the solve</h4><ul class="checks">${s.checks.map((c) => `<li class="${c.passed ? "" : "no"}" title="${esc(c.message)}">${esc(c.name.replace(/_/g, " "))}</li>`).join("")}</ul></section>
  ${r ? `<section><h4>Results</h4><div class="kpis"><div class="kpi"><b>${r.max_von_mises_MPa} MPa</b><span>max von Mises, in the ${esc(GROUP[r.max_von_mises_group] ?? r.max_von_mises_group)}</span></div><div class="kpi"><b>${r.max_displacement_mm} mm</b><span>max displacement</span></div></div>
  <div class="crit">${crit}</div></section>
  <section class="files"><h4>Result files</h4><p>CalculiX <code>${esc(r.files.deck)}</code> and <code>${esc(r.files.dat)}</code>, plus a Nastran-format <code>${esc(r.files.bdf)}</code> deck and ASCII <code>${esc(r.files.hwascii)}</code> results</p></section>` : ""}
  <section><h4>What the agent did</h4><p class="recap">${s.steps.map(esc).join(", then ").replace(/^./, (c) => c.toUpperCase())}. ${s.tool_calls} tool calls in ${s.seconds} s${model ? `, planned by ${esc(model)}` : ""}. The verdict and numbers above come from the tools, not from the model's text.</p></section>`;
}

async function send(text) {
  if (busy || !text.trim()) return;
  busy = true; $("send").disabled = true;
  add(esc(text), "msg user");
  const run = add(`<div class="run-head"><span>Agent working</span><span class="t">0.0 s</span></div><ol></ol>`, "run");
  const ol = run.querySelector("ol"), timer = run.querySelector(".t"), t0 = performance.now();
  const tick = setInterval(() => (timer.textContent = `${((performance.now() - t0) / 1000).toFixed(1)} s`), 100);
  let thinking = null;
  const think = () => {
    thinking?.remove();
    thinking = document.createElement("li");
    thinking.className = "step thinking";
    thinking.textContent = `${{ live: info?.model, claude: "Claude" }[mode] ?? "The model"} is planning the next step`;
    ol.appendChild(thinking); scrollDown();
  };
  const handle = (ev) => {
    if (ev.type === "thinking") think();
    else if (ev.type === "tool") {
      thinking?.remove(); thinking = null;
      const li = document.createElement("li");
      li.className = `step${ev.ok ? "" : " bad"}`;
      li.innerHTML = stepHtml(ev);
      ol.appendChild(li); scrollDown();
    } else if (ev.type === "done") {
      thinking?.remove();
      run.querySelector(".run-head span").textContent = ol.children.length ? `Agent finished: ${ol.children.length} steps` : "Answered without tools";
      if (!ol.children.length) ol.remove();
      const msg = add(md(ev.reply), `msg bot${ev.question ? " ask" : ""}`);
      const card = cardHtml(ev.summary, ev.model);
      if (card) add(card, "card");
      if (ev.field) loadField(ev.field, ev.summary);
      if (card) msg.scrollIntoView({ block: "start", behavior: reduceMotion ? "auto" : "smooth" }); // the summary reads top-down
    } else if (ev.type === "error") {
      thinking?.remove();
      add(esc(ev.message), "problem");
    }
  };
  try {
    const res = await fetch("/api/send", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
    const reader = res.body.getReader(), dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let k;
      while ((k = buf.indexOf("\n")) >= 0) { handle(JSON.parse(buf.slice(0, k))); buf = buf.slice(k + 1); }
    }
  } catch (e) {
    add(`Lost the connection to the DVP Copilot server: ${esc(e.message)}. Check the window that run.bat opened.`, "problem");
  }
  clearInterval(tick);
  timer.textContent = `${((performance.now() - t0) / 1000).toFixed(1)} s`;
  busy = false; $("send").disabled = false;
  offerNext();
}

// replay: the next message of the scenario is offered as a button
function offerNext() {
  if (mode !== "replay" || !demo) return;
  const msgs = info.demos[demo].messages;
  if (nextIdx >= msgs.length) return;
  const b = add("", "next");
  b.textContent = `Answer: "${msgs[nextIdx]}"`;
  b.setAttribute("role", "button"); b.tabIndex = 0;
  b.onclick = b.onkeydown = (e) => { if (e.type === "keydown" && e.key !== "Enter") return; b.remove(); typeAndSend(msgs[nextIdx++]); };
}

async function typeAndSend(text) {
  const box = $("input");
  if (!reduceMotion) for (let i = 1; i <= text.length; i++) { box.value = text.slice(0, i); await new Promise((r) => setTimeout(r, 22 * (window.dvp?.slow ?? 1))); }
  box.value = "";
  send(text);
}

async function reset(newDemo = null) {
  await fetch("/api/new", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode, demo: newDemo, model: info?.model }) });
  demo = newDemo; nextIdx = 0;
  log.innerHTML = "";
  resetViewer();
}

function scenarioButtons() {
  $("scenarios").innerHTML = "";
  for (const [key, d] of Object.entries(info.demos)) {
    const b = document.createElement("button");
    b.className = "example";
    b.innerHTML = `<b>${esc(d.label)}</b><span>${esc(d.about)}</span><q>${esc(d.messages[0])}</q>`;
    b.onclick = async () => {
      if (busy) return;
      $("examples").open = false; // give the chat its room back
      if (mode === "replay") { await reset(key); nextIdx = 1; typeAndSend(d.messages[0]); }
      else typeAndSend(d.messages[0]);
    };
    $("scenarios").appendChild(b);
  }
}

function guideHtml(g) {
  const rows = g.clauses.map((c) => `<tr><th scope="row">${esc(c.id)}</th><td><b>${esc(c.title)}</b><br><span class="muted">${esc(c.component)}</span></td>
    <td>${c.acceptance.map(esc).join("<br>")}</td><td>${c.inputs.length ? c.inputs.map(esc).join("<br>") : "Nothing extra"}</td></tr>`).join("");
  const groups = Object.entries(g.model.groups).map(([k, v]) => `${esc(GROUP[k] ?? k)} ${esc(v)}`).join(", ");
  const mats = Object.entries(g.materials).map(([k, v]) => `${esc(k.replace(/_/g, " "))} (${esc(v)})`).join(", ");
  return `<p>DVP Copilot runs <b>linear static</b> checks on one generic steel motorcycle frame: a beam model with ${g.model.nodes} nodes and ${g.model.elements} elements, solved in CalculiX. It checks it against six design verification plan (DVP) clauses. The clauses are synthetic examples written for this project.</p>
  <h3>The six checks</h3>
  <div class="table-wrap"><table><thead><tr><th scope="col">Clause</th><th scope="col">Check</th><th scope="col">Passes when (default steel)</th><th scope="col">You must give</th></tr></thead><tbody>${rows}</tbody></table></div>
  <h3>What you can ask</h3>
  <ul>
    <li>Run a check by its id ("Run DVP-FR-02") or in your own words ("Will the frame survive hard cornering?").</li>
    <li>Give a value a clause needs, in the request or when the agent asks. It checks the unit and the range.</li>
    <li>Change a tube size by group, outer diameter x wall in mm. Baseline: ${groups}.</li>
    <li>Change the material: ${mats}.</li>
    <li>Ask for a quick estimate of a wall-thickness change before solving. The estimate is a screen, never a verdict.</li>
  </ul>
  <h3>What it will not do</h3>
  <ul>
    <li>Other kinds of analysis: ${g.unsupported.map(esc).join(", ")}. These are refused before the model runs, because a static PASS does not answer them.</li>
    <li>Invent a load, a mass or a constraint. If the clause or your request does not give it, the agent asks.</li>
    <li>Write the solver deck. The model only chooses tools; tested code builds the deck from the clause.</li>
    <li>Other geometry: no shell or solid models, no frames of your own, no welds, brackets or bushes.</li>
    <li>Dynamic or nonlinear effects: loads are static equivalents and the material stays linear elastic.</li>
  </ul>
  <p class="muted">Every solve also writes a Nastran-format .bdf deck and ASCII results next to the CalculiX files.</p>`;
}

async function setMode(m) {
  if (busy) return;
  mode = m;
  document.querySelectorAll(".mode button").forEach((b) => b.setAttribute("aria-checked", b.dataset.mode === m));
  const box = $("input");
  box.readOnly = m === "replay";
  if (recorded) { await reset(); $("examples").open = true; return; }
  box.placeholder = m === "replay" ? "Open Example requests above. Switch to Live or Claude to type your own request." : "Ask for a durability check, or answer the agent's question";
  await reset();
  if (m !== "replay") {
    const chk = await (await fetch(`/api/info?check=${m}`)).json();
    if (chk.problem) add(esc(chk.problem), "problem");
    else if (m === "claude") add(`Claude mode: Claude Code (${esc(chk.claude_model)}) plans each step, using your own Claude login and plan usage. Your messages and the tool results go to Anthropic. The tools, checks and CalculiX solve still run on this computer.`, "msg bot");
    else add(`Live mode: ${esc(chk.model)} on Ollama plans each step. On a laptop CPU a request takes about 1 to 5 minutes.`, "msg bot");
  } else {
    add(`<h2>Open Example requests above</h2><p>Replay mode plays a scripted tool plan for each example, the same steps the local model takes in live runs, with a short pause per model turn. The tools, the model checks and the CalculiX solve run live.</p>`, "empty");
  }
}

$("composer").onsubmit = (e) => { e.preventDefault(); const t = $("input").value; $("input").value = ""; send(t); };
$("input").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("composer").requestSubmit(); } };
document.addEventListener("click", (e) => { if (e.target.closest("#guide-open, [data-guide]")) $("guide").showModal(); });
$("guide-close").onclick = () => $("guide").close();
$("guide").onclick = (e) => { if (e.target === $("guide")) $("guide").close(); }; // click outside closes
$("new").onclick = () => !busy && setMode(mode);
document.querySelectorAll(".mode button").forEach((b) => (b.onclick = () => setMode(b.dataset.mode)));

(async () => {
  info = await (await fetch("/api/info")).json();
  $("model-name").textContent = info.model;
  if (info.claude_model) $("claude-name").textContent = info.claude_model;
  frame = info.frame;
  resetViewer();
  resize(); setView("iso");
  scenarioButtons();
  $("guide-body").innerHTML = guideHtml(info.guide);
  window.dvp = { send: typeAndSend, setView, view, camera, controls, slow: 1 }; // for the demo recorder (slow stretches the animations)
})();
