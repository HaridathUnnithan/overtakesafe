// The front page's road: data, speed, the opening, the strip and the map behind the headline.
// Every number is worked out from the engine's results with the shared status rule in mobile/rules.js.
// Tells the other sections about changes with two events: "road" (road or speed) and "place" (position).
import * as R from "../mobile/rules.js";
import { still, tween, risers, pills, whileSeen, clamp, inOut, out } from "./motion.js";
import { STATUS, CAR, RoadDrawing, baseMap, redraw, middle, km, startOf, endOf, segmentAt, headingAt, shortest, falseAlarm } from "./road.js";

const $ = (id) => document.getElementById(id);
const FIRST_PLACE = { NH744: 5570 }; // the bend used in the demo; otherwise the shortest view
const KEYS = Object.keys(STATUS);
const hero = document.querySelector(".hero"), strip = $("strip");

const map = baseMap("map", { dragging: !L.Browser.mobile, attributionControl: true });
map.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>');
map.attributionControl.addAttribution('© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors');
const drawing = new RoadDrawing(map, { width: innerWidth > 820 ? 7 : 5 });
const icon = (className, html, size) => L.divIcon({ className, html, iconSize: [size, size] });
const car = L.marker([0, 0], { interactive: false, keyboard: false, zIndexOffset: 900, icon: icon("car-pin", CAR, 44) });
const ghost = L.marker([0, 0], { interactive: false, keyboard: false, icon: icon("ghost", "", 26) });
let rings = [];

const read = async (url) => {
  const answer = await fetch(url);
  if (!answer.ok) throw new Error(url);
  return answer.json();
};
const loading = {};
const load = (id) => (loading[id] ??= Promise.all([read(`results/${id}_segments.geojson`), read(`results/${id}_summary.json`)])
  .then(([geo, summary]) => ({ id, summary, segments: R.loadSegments(geo) })));

let table, road, speed = Number($("speed").value);
let place = 0; // where the reader is on the road, in metres
let carAt = 0; // where the car is drawn: it glides to `place`
let pen = Infinity; // how far the road has been drawn
let hoverAt = null, only = null, opening = null, drive = null, glide = null, counting = null, colouring = null;
let shown = null; // the numbers on the page right now, on their way to the exact ones

// ---------- numbers ----------

// Kilometres of each class and separate red spots, from the start up to `upto`.
function count(upto = Infinity) {
  const sum = { ssd_deficit: 0, no_overtaking: 0, overtake_ok: 0, spots: 0 };
  let before = null;
  for (const s of road.segments) {
    if (s.chainage_start_m >= upto) break;
    sum[s.now] += (Math.min(upto, s.chainage_end_m) - s.chainage_start_m) / 1000;
    if (s.now === "ssd_deficit" && before !== s.now) sum.spots++;
    before = s.now;
  }
  return sum;
}

function write(n) {
  shown = n;
  $("redKm").textContent = n.ssd_deficit.toFixed(1);
  for (const k of KEYS) $(`n-${k}`).textContent = n[k].toFixed(1);
  $("n-spots").textContent = Math.round(n.spots);
}

function countTo(exact) {
  counting?.stop();
  const from = shown;
  counting = tween(600, (t) => write(t === 1 ? exact : Object.fromEntries(Object.keys(exact).map((k) => [k, from[k] + (exact[k] - from[k]) * t]))));
}

// ---------- road and speed ----------

const paintOf = ({ rgb }) => `rgb(${rgb.map(Math.round)})`;

// Work out every segment again for this speed. Colours change outwards from the car.
function judge(animate) {
  const len = endOf(road) - startOf(road);
  for (const s of road.segments) {
    s.now = R.statusAt(table, s.available_sd_m, speed);
    s.from = { rgb: s.rgb ?? STATUS[s.now].rgb, tall: s.tall ?? 0 };
    s.to = { rgb: STATUS[s.now].rgb, tall: s.now === "ssd_deficit" ? 1 : 0 };
    s.wait = Math.abs(middle(s) - place) / len;
  }
  colouring?.stop();
  const step = (t) => {
    for (const s of road.segments) {
      const u = t === 1 ? 1 : out(clamp((t * 1.6 - s.wait * 0.6)));
      s.rgb = s.from.rgb.map((c, i) => c + (s.to.rgb[i] - c) * u);
      s.tall = s.from.tall + (s.to.tall - s.from.tall) * u;
      s.paint = paintOf(s);
    }
    redraw(); drawStrip();
  };
  if (animate) colouring = tween(560, step, { ease: (t) => t }); else step(1);
}

function tell() {
  document.dispatchEvent(new CustomEvent("road", { detail: { id: road.id, road, table, segments: road.segments, speed, place,
    stop: Math.round(R.ssd(table, speed)), pass: Math.round(R.osd(table, speed)) } }));
}

function say() {
  clearTimeout(say.wait);
  say.wait = setTimeout(() => {
    $("claimSay").textContent = `At ${speed} km/h, drivers can’t see far enough to stop on ${count().ssd_deficit.toFixed(1)} km of this road.`;
  }, 400);
}

function showSpeed() {
  for (const input of document.querySelectorAll("input.speed-input")) {
    input.value = speed;
    input.setAttribute("aria-valuetext", `${speed} km/h`);
    input.parentElement.style.setProperty("--at", (speed - input.min) / (input.max - input.min));
  }
  for (const el of document.querySelectorAll("[data-kmph]")) el.textContent = speed;
}

function setSpeed(v) {
  if (v === speed || !road) return;
  settle();
  speed = v;
  showSpeed();
  judge(true);
  countTo(count());
  showPlace();
  say();
  tell();
}

async function open(id, first) {
  settle();
  const next = await load(id);
  if (next === road) return;
  const change = !!road;
  stopDriving();
  road = next;
  road.lines = null;
  for (const s of road.segments) { s.rgb = null; s.tall = undefined; }
  const spot = road.segments.find((s) => s.chainage_start_m === FIRST_PLACE[id]) ?? shortest(road, 1)[0];
  place = carAt = middle(spot);
  judge(false);
  $("roadName").textContent = road.summary.route_name;
  $("roadKm").textContent = road.summary.length_km.toFixed(1);
  $("endKm").textContent = km(endOf(road));
  for (const el of document.querySelectorAll("[data-unvalidated]")) el.hidden = id === "NH744";
  for (const el of document.querySelectorAll("[data-pdf]")) el.href = `report/pdf/${id}_audit.pdf`;
  for (const el of document.querySelectorAll("[data-phone]")) el.href = id === "NH744" ? "mobile/" : `mobile/?route=${id}`;
  for (const b of $("roads").children) b.setAttribute("aria-pressed", b.dataset.road === id);
  strip.setAttribute("aria-valuemin", startOf(road));
  strip.setAttribute("aria-valuemax", endOf(road));
  rings.forEach((r) => r.marker.remove());
  rings = shortest(road, 6).filter((s) => !falseAlarm(road, s)).slice(0, 4).map((s) => {
    const at = R.pointAt(road.segments, middle(s));
    return { at: middle(s), marker: L.marker([at.lat, at.lon], { interactive: false, keyboard: false, icon: icon("ring", "<i></i>", 24) }).addTo(map) };
  });
  drawing.setRoad(road);
  tell();
  say();
  if (change) hero.classList.add("swap");
  setTimeout(() => hero.classList.remove("swap"), 500);
  begin(first ? 2900 : 2100, first ? 250 : 500, change);
}

// ---------- the opening: the road draws itself, the numbers count what has been drawn, the car drives in ----------

function begin(ms, delay, fly) {
  fit(fly);
  const from = startOf(road), to = endOf(road), goal = place, exact = count();
  if (still()) { setPen(Infinity); write(exact); showPlace(); moveCar(goal); hero.dataset.opening = "done"; return; }
  setPen(from); write(count(from)); carAt = from; showPlace(); moveCar(from);
  hero.dataset.opening = "on";
  const parts = [
    tween(ms, (t) => { const m = from + (to - from) * t; setPen(t === 1 ? Infinity : m); write(t === 1 ? exact : count(m)); }, { ease: (t) => 1 - (1 - t) ** 1.7, delay }),
    tween(ms * 0.72, (t) => moveCar(from + (goal - from) * t, t < 1), { ease: inOut, delay: delay + ms * 0.42,
      done: () => { opening = null; hero.dataset.opening = "done"; } }),
  ];
  opening = { finish: () => parts.forEach((p) => p.finish()) };
}

// Any use of a control ends the opening at its exact final state.
function settle() {
  opening?.finish();
  opening = null;
  counting?.finish();
}

function setPen(m) {
  pen = drawing.upto = m;
  drawing.draw(); drawStrip();
  for (const r of rings) r.marker.getElement()?.classList.toggle("on", r.at <= m);
}

// ---------- the car and the place ----------

let angle = 0;
function moveCar(m, moving = false) {
  const back = clamp(carAt - m, -1400, 1400);
  carAt = m;
  const at = R.pointAt(road.segments, m);
  car.setLatLng([at.lat, at.lon]).addTo(map);
  const want = headingAt(road, m, 110) + (moving && back > 1 ? 180 : 0), turn = ((((want - angle) % 360) + 540) % 360) - 180;
  angle += moving ? turn * 0.25 : turn;
  car.getElement().firstElementChild.style.transform = `rotate(${angle}deg)`;
  const tail = moving ? clamp(m - Math.sign(-back || 1) * 1300, startOf(road), endOf(road)) : m;
  drawing.trail = moving && pen >= m ? { from: tail, to: m } : null;
  drawing.draw(); drawStrip();
}

function go(m, smooth = true) {
  settle();
  place = clamp(m, startOf(road) + 1, endOf(road) - 1);
  glide?.stop();
  if (smooth) {
    const from = carAt;
    glide = tween(clamp(Math.abs(place - from) / 18, 220, 900), (t) => moveCar(from + (place - from) * t, t < 1), { ease: inOut });
  } else moveCar(place);
  showPlace();
}

function showPlace() {
  const s = segmentAt(road, place), text = `${km(s.chainage_start_m)}: a driver can see ${s.available_sd_m} m`;
  strip.setAttribute("aria-valuenow", Math.round(place));
  strip.setAttribute("aria-valuetext", `${text}, ${STATUS[s.now].label}`);
  $("hint").textContent = text;
  if (showPlace.last === s && showPlace.speed === speed) return;
  showPlace.last = s; showPlace.speed = speed;
  document.dispatchEvent(new CustomEvent("place", { detail: { road, table, segment: s, speed } }));
}

// "Drive the road": the whole road in about 45 seconds, on the map and the strip together.
function driveOn() {
  settle();
  if (place >= endOf(road) - 60) go(startOf(road), false);
  let before = null, frame;
  const perMs = (endOf(road) - startOf(road)) / 45000;
  const tick = (now) => {
    if (before !== null) {
      place = Math.min(endOf(road) - 1, place + Math.min(60, now - before) * perMs);
      moveCar(place, true); showPlace();
      if (place >= endOf(road) - 2) return stopDriving();
    }
    before = now;
    frame = requestAnimationFrame(tick);
  };
  frame = requestAnimationFrame(tick);
  drive = { stop: () => cancelAnimationFrame(frame) };
  showDrive();
}
function stopDriving() {
  if (!drive) return;
  drive.stop(); drive = null;
  moveCar(place); showDrive();
}
function showDrive() {
  $("drive").classList.toggle("on", !!drive);
  $("driveText").textContent = drive ? "Pause" : "Drive the road";
}

// ---------- strip ----------

const across = (m) => (m - startOf(road)) / (endOf(road) - startOf(road));

function drawStrip() {
  if (!road) return;
  const dpr = Math.min(2, devicePixelRatio || 1), w = strip.clientWidth, h = strip.clientHeight, g = strip.getContext("2d");
  if (strip.width !== Math.round(w * dpr) || strip.height !== Math.round(h * dpr)) { strip.width = Math.round(w * dpr); strip.height = Math.round(h * dpr); }
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  g.fillStyle = "#22303d"; g.fillRect(0, h - 3, w, 3);
  const x = (m) => across(m) * w, rise = (endOf(road) - startOf(road)) * 0.05, hot = hoverAt === null ? null : segmentAt(road, hoverAt);
  for (const s of road.segments) {
    const up = pen === Infinity ? 1 : out(clamp((pen - s.chainage_start_m) / rise));
    if (!up) break;
    const tall = (h - 15 + 15 * s.tall) * up; // red also stands taller, so colour is not the only sign
    g.globalAlpha = only && s.now !== only ? 0.18 : 1;
    g.fillStyle = s.paint;
    g.fillRect(x(s.chainage_start_m), h - tall, x(s.chainage_end_m) - x(s.chainage_start_m) + 0.6, tall);
    if (s === hot) { g.globalAlpha = 0.55; g.fillStyle = "#fff"; g.fillRect(x(s.chainage_start_m) - 0.5, 0, Math.max(4, x(s.chainage_end_m) - x(s.chainage_start_m) + 1), h); }
  }
  g.globalAlpha = 1;
  g.fillStyle = "#0b1118"; g.fillRect(x(carAt) - 5, 0, 10, h);
  g.fillStyle = "#fff"; g.fillRect(x(carAt) - 2, 0, 4, h);
}

// Point at the map or the strip, and both answer.
function hover(m, x, y) {
  hoverAt = m;
  const tip = $("tip"), s = m === null ? null : segmentAt(road, m);
  drawing.hot = s;
  tip.classList.toggle("on", !!s);
  hero.classList.toggle("on-road", !!s);
  if (s) {
    const at = R.pointAt(road.segments, m);
    ghost.setLatLng([at.lat, at.lon]).addTo(map);
    tip.dataset.now = s.now;
    $("tipKm").textContent = km(s.chainage_start_m);
    $("tipSee").textContent = `${s.available_sd_m} m in view`;
    const need = Math.round(s.now === "ssd_deficit" ? R.ssd(table, speed) : R.osd(table, speed));
    $("tipWhy").textContent = `${STATUS[s.now].label[0].toUpperCase()}${STATUS[s.now].label.slice(1)}. ${s.now === "ssd_deficit" ? "Stopping" : "Overtaking"} needs ${need} m.`;
    const half = tip.offsetWidth / 2 + 10;
    tip.style.transform = `translate(${clamp(x, half, hero.clientWidth - half)}px, ${y}px) translate(-50%, -100%)`;
  } else ghost.remove();
  drawing.draw(); drawStrip();
}

function atPointer(e) {
  const b = strip.getBoundingClientRect(), h = hero.getBoundingClientRect();
  return { m: startOf(road) + clamp((e.clientX - b.left) / b.width) * (endOf(road) - startOf(road) - 1), x: e.clientX - h.left, y: b.top - h.top - 10 };
}

// ---------- layout ----------

// Fit the road into the part of the map that no text covers.
function fit(fly = false) {
  const consoleH = document.querySelector(".console").offsetHeight, wide = innerWidth > 820;
  hero.style.setProperty("--console", `${consoleH}px`);
  const bottom = (el) => { let y = el.offsetHeight; while (el && el !== hero) { y += el.offsetTop; el = el.offsetParent; } return y; };
  const claim = bottom(document.querySelector(".claim h1")), text = bottom(document.querySelector(".claim p"));
  map.invalidateSize({ animate: false });
  const bounds = L.latLngBounds(road.segments.flatMap((s) => s.line.map((p) => [p.lat, p.lon])));
  const room = {
    paddingTopLeft: wide ? [Math.max(innerWidth * 0.4, document.querySelector(".claim p").offsetWidth + 70), Math.min(claim - 30, hero.clientHeight * 0.45)] : [26, text + 26],
    paddingBottomRight: [wide ? innerWidth * 0.06 : 26, consoleH + (wide ? 62 : 76)],
  };
  $("whole").classList.remove("on");
  if (fly && !still()) map.flyToBounds(bounds, { ...room, duration: 1.7 }); else map.fitBounds(bounds, { ...room, animate: false });
}

// ---------- wiring ----------

for (const input of document.querySelectorAll("input.speed-input")) input.addEventListener("input", () => setSpeed(Number(input.value)));
document.addEventListener("set-speed", (e) => setSpeed(e.detail));
document.addEventListener("go-to", (e) => { stopDriving(); go(e.detail); });
$("roads").addEventListener("click", (e) => { if (e.target.dataset.road) open(e.target.dataset.road); });
$("drive").addEventListener("click", () => (drive ? stopDriving() : driveOn()));
$("whole").addEventListener("click", () => fit(true));
hero.addEventListener("pointerdown", (e) => { if (e.target.closest(".console")) settle(); });

strip.addEventListener("pointerdown", (e) => { if (!road) return; stopDriving(); strip.setPointerCapture(e.pointerId); const p = atPointer(e); go(p.m); hover(p.m, p.x, p.y); });
strip.addEventListener("pointermove", (e) => { if (!road || opening) return; const p = atPointer(e); hover(p.m, p.x, p.y); if (e.buttons) go(p.m, false); });
for (const end of ["pointerleave", "pointercancel"]) strip.addEventListener(end, () => road && hover(null));
strip.addEventListener("pointerup", (e) => { if (e.pointerType !== "mouse") hover(null); });
strip.addEventListener("keydown", (e) => {
  const to = { ArrowRight: place + 100, ArrowUp: place + 100, ArrowLeft: place - 100, ArrowDown: place - 100, PageUp: place + 1000, PageDown: place - 1000, Home: 0, End: Infinity }[e.key];
  if (to !== undefined) { e.preventDefault(); stopDriving(); go(to, false); }
});

map.on("mousemove", (e) => {
  if (opening || !road) return;
  const m = drawing.hit(e.containerPoint);
  if (m !== null) hover(m, e.containerPoint.x, e.containerPoint.y - 16); else if (hoverAt !== null) hover(null);
});
map.on("mouseout", () => hoverAt !== null && hover(null));
map.on("click", (e) => { const m = road && drawing.hit(e.containerPoint, 24); if (m) { stopDriving(); go(m); } });
map.on("dblclick", (e) => { map.flyTo(e.latlng, Math.min(16, map.getZoom() + 1.5), { duration: still() ? 0 : 0.8 }); $("whole").classList.add("on"); });
map.on("dragend", () => $("whole").classList.add("on"));

// Point at a number to see only that part of the road; press to keep it.
let kept = null;
const pickOut = (k) => { if (only === k) return; only = drawing.only = k; drawing.draw(); drawStrip(); };
for (const b of document.querySelectorAll("#legend button")) {
  b.addEventListener("pointerenter", () => pickOut(b.dataset.only));
  b.addEventListener("pointerleave", () => pickOut(kept));
  b.addEventListener("click", () => {
    kept = kept === b.dataset.only ? null : b.dataset.only;
    for (const q of document.querySelectorAll("#legend button")) q.setAttribute("aria-pressed", q.dataset.only === kept);
    pickOut(kept);
  });
}

let wait;
addEventListener("resize", () => { clearTimeout(wait); wait = setTimeout(() => { if (road) { settle(); fit(); drawStrip(); } }, 140); });
whileSeen(hero, (seen) => { drawing.live = seen; if (seen) drawing.draw(); else stopDriving(); });

// The bar at the top: how far down the page, and which section.
const links = [...document.querySelectorAll("nav.sections a")].map((a) => ({ a, el: document.querySelector(a.hash) }));
let due = false;
function onScroll() {
  due = false;
  const max = document.documentElement.scrollHeight - innerHeight;
  $("rail").style.transform = `scaleX(${max > 0 ? clamp(scrollY / max) : 0})`;
  document.querySelector(".bar").classList.toggle("solid", scrollY > 40);
  const now = links.filter(({ el }) => el.getBoundingClientRect().top < innerHeight * 0.45).pop();
  for (const l of links) if (l === now) l.a.setAttribute("aria-current", "true"); else l.a.removeAttribute("aria-current");
}
addEventListener("scroll", () => { if (!due) { due = true; requestAnimationFrame(onScroll); } }, { passive: true });
onScroll();

risers(); pills(); showSpeed();
document.documentElement.classList.add("ready");
try {
  table = R.checkTable(await read("engine/irc_table.json"));
  const id = new URLSearchParams(location.search).get("route") === "NH183" ? "NH183" : "NH744";
  await Promise.all([load(id), Promise.race([document.fonts?.ready, new Promise((r) => setTimeout(r, 1200))])]);
  await open(id, true);
  load(id === "NH744" ? "NH183" : "NH744").catch(() => {}); // so that switching is immediate
} catch (error) {
  console.error(error);
  hero.dataset.opening = "done";
  $("hint").textContent = "The road data did not load. Reload the page to try again.";
}
