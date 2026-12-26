// The front page's road: the same status rule and data as the phone page and dashboard.
import * as R from "../mobile/rules.js";

const $ = (id) => document.getElementById(id);
const STATUS = {
  ssd_deficit: { color: "#ef3b36", label: "can’t stop in time" },
  no_overtaking: { color: "#f59e0b", label: "no overtaking" },
  overtake_ok: { color: "#16a34a", label: "overtaking OK" },
};
const FIRST_PLACE = { NH744: 5570 }; // the bend used in the demo; otherwise the shortest view
const FALSE_ALARM = { NH744: 17670 }; // report/worst_ten_check.csv: open ground beside the bend
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

const map = L.map("map", { zoomControl: false, scrollWheelZoom: false, dragging: !L.Browser.mobile, zoomSnap: 0.1 });
map.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>');
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);
const pin = L.marker([0, 0], { interactive: false, keyboard: false, icon: L.divIcon({ className: "pin", iconSize: [22, 22] }) });

const read = async (url) => {
  const answer = await fetch(url);
  if (!answer.ok) throw new Error(url);
  return answer.json();
};
const table = R.checkTable(await read("engine/irc_table.json"));
const roads = {};
let road, layers, place, drawn = 1;

async function open(id) {
  if (!roads[id]) {
    const [geo, summary] = await Promise.all([read(`results/${id}_segments.geojson`), read(`results/${id}_summary.json`)]);
    roads[id] = { id, summary, segments: R.loadSegments(geo) };
  }
  road = roads[id];
  layers?.remove();
  const line = road.segments.map((s) => s.line);
  layers = L.featureGroup([L.polyline(line, { color: "#05090d", weight: 17, interactive: false })]).addTo(map);
  road.lines = road.segments.map((s) => L.polyline(s.line, { weight: 9 }).on("click", () => go(middle(s))).addTo(layers));
  $("roadName").textContent = road.summary.route_name;
  $("roadKm").textContent = road.summary.length_km.toFixed(1);
  $("endKm").textContent = `km ${(last().chainage_end_m / 1000).toFixed(1)}`;
  $("unvalidated").hidden = id === "NH744";
  $("pdf").href = `report/pdf/${id}_audit.pdf`;
  for (const b of $("roads").children) b.setAttribute("aria-pressed", b.dataset.road === id);
  const first = road.segments.find((s) => s.chainage_start_m === FIRST_PLACE[id])
    ?? road.segments.reduce((a, b) => (b.available_sd_m < a.available_sd_m ? b : a));
  place = middle(first);
  fit();
  paint();
}

const middle = (s) => (s.chainage_start_m + s.chainage_end_m) / 2;
const last = () => road.segments[road.segments.length - 1];
const speed = () => Number($("speed").value);

// Fit the road into the part of the map that no text covers.
function fit() {
  const hero = document.querySelector(".hero").getBoundingClientRect();
  const consoleH = document.querySelector(".console").offsetHeight;
  document.querySelector(".hero").style.setProperty("--console", `${consoleH}px`);
  document.querySelector(".shade").style.height = `${document.querySelector(".claim p").getBoundingClientRect().bottom - hero.top + 70}px`;
  map.invalidateSize();
  const wide = innerWidth > 820, text = document.querySelector(".claim p").getBoundingClientRect().bottom - hero.top;
  map.fitBounds(layers.getBounds(), {
    animate: false,
    paddingTopLeft: wide ? [innerWidth * 0.12, text + 6] : [26, text + 20],
    paddingBottomRight: [wide ? innerWidth * 0.05 : 26, consoleH + 34],
  });
}

function paint() {
  const v = speed(), km = { ssd_deficit: 0, no_overtaking: 0, overtake_ok: 0 };
  let spots = 0, before = null;
  road.segments.forEach((s, i) => {
    s.now = R.statusAt(table, s.available_sd_m, v);
    km[s.now] += (s.chainage_end_m - s.chainage_start_m) / 1000;
    if (s.now === "ssd_deficit" && before !== s.now) spots++;
    before = s.now;
    road.lines[i].setStyle({ color: STATUS[s.now].color });
  });
  $("speedOut").textContent = `${v} km/h`;
  $("kmph").textContent = v;
  $("redKm").textContent = km.ssd_deficit.toFixed(1);
  $("legend").innerHTML = Object.entries(STATUS).map(([k, s]) =>
    `<li><b>${km[k].toFixed(1)} km</b><i style="background:${s.color}"></i>${s.label}</li>`).join("") +
    `<li><b>${spots}</b>separate red spots</li>`;
  showPlace();
  document.dispatchEvent(new CustomEvent("road", { detail: { id: road.id, segments: road.segments, speed: v, stop: Math.round(R.ssd(table, v)), pass: Math.round(R.osd(table, v)) } }));
}

function drawStrip() {
  const c = $("strip"), dpr = devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight, g = c.getContext("2d");
  c.width = w * dpr; c.height = h * dpr; g.scale(dpr, dpr);
  const start = road.segments[0].chainage_start_m, x = (m) => ((m - start) / (last().chainage_end_m - start)) * w;
  for (const s of road.segments) {
    g.fillStyle = x(s.chainage_start_m) <= drawn * w ? STATUS[s.now].color : "#2b3a4a";
    const top = s.now === "ssd_deficit" ? 0 : 14; // red also stands taller, so colour is not the only sign
    g.fillRect(x(s.chainage_start_m), top, x(s.chainage_end_m) - x(s.chainage_start_m) + 0.6, h - top);
  }
  g.fillStyle = "#0d141c"; g.fillRect(x(place) - 5, 0, 10, h);
  g.fillStyle = "#fff"; g.fillRect(x(place) - 2, 0, 4, h);
}

function go(m) {
  place = Math.min(last().chainage_end_m - 1, Math.max(road.segments[0].chainage_start_m + 1, m));
  showPlace();
}

function showPlace() {
  const s = road.segments.find((q) => place <= q.chainage_end_m) ?? last(), v = speed();
  const at = R.pointAt(road.segments, place), km = `km ${(s.chainage_start_m / 1000).toFixed(1)}`;
  pin.setLatLng([at.lat, at.lon]).addTo(map);
  drawStrip();
  $("strip").setAttribute("aria-valuemax", last().chainage_end_m);
  $("strip").setAttribute("aria-valuenow", Math.round(place));
  $("strip").setAttribute("aria-valuetext", `${km}, ${STATUS[s.now].label}`);
  $("hint").textContent = `${km}: a driver can see ${s.available_sd_m} m`;
  const stop = Math.round(R.ssd(table, v)), pass = Math.round(R.osd(table, v)), see = s.available_sd_m;
  $("spotKm").textContent = km;
  $("spotText").textContent = `The road is in view for about ${see} m. At ${v} km/h, stopping takes ${stop} m and overtaking needs ${pass} m of clear road.` +
    (see < stop ? ` Slowing to ${R.advisorySpeed(table, see)} km/h makes the stop fit.` : "");
  drawScale(see, stop, pass);
  $("spotNote").textContent = `Drawn to scale. ` + (s.chainage_start_m === FALSE_ALARM[road.id]
    ? "Likely a false alarm: the ground beside this bend looks open in Street View. "
    : "") + `Confidence in the data here: ${s.confidence}. Stopping and overtaking distances: IRC:73-2023.`;
}

// The road ahead of the driver, to scale. What is in view is lit; the rest is dark.
function drawScale(see, stop, pass) {
  const small = innerWidth <= 820, W = small ? 720 : 1600, H = small ? 330 : 300, y = 96, h = small ? 120 : 110;
  const car = 30, full = Math.max(pass, 100) * 1.06, x = (m) => car + (Math.min(m, full) / full) * (W - car - 10);
  const mark = (m, text, row, color) => {
    const right = x(m) > W * 0.6;
    return `<path d="M${car} ${y + h + 26 + row * 50}H${x(m)}" stroke="${color}" stroke-width="8"/>
      <path d="M${x(m)} ${y - 10}V${y + h + 34 + row * 50}" stroke="${color}" stroke-width="4"/>
      <text x="${right ? x(m) - 14 : x(m) + 14}" y="${y + h + (right ? 60 : 34) + row * 50}" text-anchor="${right ? "end" : "start"}">${text}</text>`;
  };
  const over = see >= full;
  $("scale").innerHTML = `<svg viewBox="0 0 ${W} ${H + 46}" role="img" aria-label="In view ${see} m, to stop ${stop} m, to overtake ${pass} m">
    <rect x="0" y="${y}" width="${W}" height="${h}" fill="#1b2733"/>
    <rect x="0" y="${y}" width="${x(see)}" height="${h}" fill="#7f93a6"/>
    <path d="M0 ${y + h / 2}H${W}" stroke="#fff" stroke-width="5" stroke-dasharray="34 26" opacity=".85"/>
    <g transform="translate(${car - 26} ${y + h * 0.75 - 13})"><rect width="26" height="26" rx="6" fill="#2563eb" stroke="#fff" stroke-width="3"/></g>
    <path d="M${x(see)} ${y - 36}V${y + h}" stroke="#142b45" stroke-width="4"/>
    <text x="${x(see) + (x(see) > W * 0.6 ? -14 : 14)}" y="${y - 20}" text-anchor="${x(see) > W * 0.6 ? "end" : "start"}">In view: ${see} m${over ? " or more" : ""}</text>
    ${mark(stop, `To stop: ${stop} m`, 0, "#dc2626")}${mark(pass, `To overtake: ${pass} m`, 1, "#d08700")}</svg>`;
}

const pick = (e) => {
  const box = $("strip").getBoundingClientRect(), start = road.segments[0].chainage_start_m;
  go(start + ((e.clientX - box.left) / box.width) * (last().chainage_end_m - start));
};
$("strip").addEventListener("pointerdown", (e) => { $("strip").setPointerCapture(e.pointerId); pick(e); });
$("strip").addEventListener("pointermove", (e) => { if (e.buttons) pick(e); });
$("strip").addEventListener("keydown", (e) => {
  const step = { ArrowRight: 100, ArrowUp: 100, ArrowLeft: -100, ArrowDown: -100, PageUp: 1000, PageDown: -1000 }[e.key];
  if (step) { e.preventDefault(); go(place + step); }
});
$("speed").addEventListener("input", paint);
$("roads").addEventListener("click", (e) => { if (e.target.dataset.road) open(e.target.dataset.road); });
let wait;
addEventListener("resize", () => { clearTimeout(wait); wait = setTimeout(() => { fit(); showPlace(); }, 120); });

await open(new URLSearchParams(location.search).get("route") === "NH183" ? "NH183" : "NH744");
document.fonts?.ready.then(() => { fit(); });

// One opening move: the road colours in from its start.
if (!still) {
  const t0 = performance.now(), n = road.lines.length, lines = road.lines;
  lines.forEach((l) => l.setStyle({ opacity: 0 }));
  (function step(t) {
    drawn = Math.max(0, Math.min(1, (t - t0) / 1400));
    lines.forEach((l, i) => l.setStyle({ opacity: i / n <= drawn ? 1 : 0 }));
    drawStrip();
    if (drawn < 1) requestAnimationFrame(step);
  })(t0);
}
