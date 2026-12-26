// The ten shortest views as cards or a table, joined to a map: choose one and the map goes there.
import * as R from "../mobile/rules.js";
import { still, whileSeen, once } from "./motion.js";
import { RoadDrawing, baseMap, shortest, falseAlarm, middle, post } from "./road.js";

const $ = (id) => document.getElementById(id);
let front = null, spots = [], chosen = 0, map = null, drawing = null, pins = [], whole = true;

document.addEventListener("road", ({ detail }) => {
  const other = front?.id !== detail.id;
  front = detail;
  if (other) {
    spots = shortest(front.road);
    chosen = spots.findIndex((s) => !falseAlarm(front.road, s));
    whole = true;
    if (map) pinUp();
  }
  list(); details();
});

const need = () => front.stop;
const short = (s) => Math.max(0, need() - s.available_sd_m);

function list() {
  const cards = $("spots"), had = cards.children.length === spots.length && cards.dataset.road === front.id;
  if (!had) {
    cards.dataset.road = front.id;
    cards.innerHTML = spots.map((s, i) => `<li style="--i:${i}"><button data-i="${i}"><b>${i + 1}</b><span class="what"><strong>${post(s.chainage_start_m)}</strong><small></small></span>
      <span class="meter"><i></i></span></button></li>`).join("");
    once(cards, () => cards.classList.add("in"), { threshold: 0.1 });
  }
  $("spotRows").innerHTML = spots.map((s, i) => `<tr data-i="${i}"><td>${i + 1}</td><th scope="row"><button data-i="${i}">${post(s.chainage_start_m)}</button></th><td>${s.available_sd_m} m</td><td>${need()} m</td>
    <td>${short(s)} m</td><td>${R.advisorySpeed(front.table, s.available_sd_m)} km/h</td></tr>`).join("");
  [...cards.children].forEach((li, i) => {
    const s = spots[i];
    li.querySelector("small").textContent = `Sees ${s.available_sd_m} m, ${falseAlarm(front.road, s) ? "likely a false alarm" : short(s) ? `${short(s)} m too short` : "enough to stop"}`;
    li.style.setProperty("--see", Math.min(1, s.available_sd_m / need()));
    li.classList.toggle("doubt", falseAlarm(front.road, s));
  });
  for (const el of document.querySelectorAll("[data-stop]")) el.textContent = need();
  mark();
}

function mark() {
  for (const b of $("spots").querySelectorAll("button")) b.setAttribute("aria-pressed", Number(b.dataset.i) === chosen);
  for (const tr of $("spotRows").children) tr.classList.toggle("on", Number(tr.dataset.i) === chosen);
  pins.forEach((p, i) => p.getElement()?.classList.toggle("on", i === chosen));
}

function details() {
  const s = spots[chosen], box = $("spotBox");
  $("spotTitle").textContent = `${post(s.chainage_start_m)} to ${Math.floor(s.chainage_end_m / 1000)}+${String(s.chainage_end_m % 1000).padStart(3, "0")}`;
  $("spotFacts").innerHTML = [["Driver can see", `${s.available_sd_m} m`], ["Needed to stop", `${need()} m`], ["Needed to overtake", `${front.pass} m`], ["Advisory speed", `${R.advisorySpeed(front.table, s.available_sd_m)} km/h`]]
    .map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
  $("spotFix").textContent = `${falseAlarm(front.road, s) ? "Likely a false alarm: the ground beside this bend looks open in Street View. " : ""}Check on site first. Fix to consider: ${s.recommendation}. Data confidence: ${s.confidence}.`;
  return box;
}

function choose(i, tell = true) {
  chosen = i; whole = false;
  mark();
  const box = details();
  if (!still()) box.animate([{ transform: "translateY(12px)", opacity: 0.2 }, { transform: "none", opacity: 1 }], { duration: 320, easing: "cubic-bezier(.2,.8,.2,1)" });
  look();
  if (tell) document.dispatchEvent(new CustomEvent("go-to", { detail: middle(spots[i]) }));
}

// The road, or one bend of it.
function look(jump = false) {
  $("spotWhole").classList.toggle("on", !whole);
  if (!map) return;
  const quick = jump || still();
  drawing.hot = whole ? null : spots[chosen];
  if (whole) {
    const bounds = L.latLngBounds(front.segments.flatMap((s) => s.line.map((p) => [p.lat, p.lon]))), room = { padding: [46, 46] };
    if (quick) map.fitBounds(bounds, { ...room, animate: false }); else map.flyToBounds(bounds, { ...room, duration: 1.2 });
  } else {
    const p = R.pointAt(front.segments, middle(spots[chosen]));
    if (quick) map.setView([p.lat, p.lon], 16, { animate: false }); else map.flyTo([p.lat, p.lon], 16, { duration: 1.5 });
  }
  drawing.draw();
}

function pinUp() {
  pins.forEach((p) => p.remove());
  drawing.setRoad(front.road);
  look(true);
  pins = spots.map((s, i) => {
    const p = R.pointAt(front.segments, middle(s));
    return L.marker([p.lat, p.lon], { keyboard: false, zIndexOffset: 100 - i, icon: L.divIcon({ className: "pin", html: `<b>${i + 1}</b>`, iconSize: [30, 30] }) }).on("click", () => choose(i)).addTo(map);
  });
  mark();
}

$("spotTable").addEventListener("click", (e) => { const tr = e.target.closest("tr[data-i]"); if (tr) choose(Number(tr.dataset.i)); });
$("spots").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) choose(Number(b.dataset.i)); });
$("spotWhole").addEventListener("click", () => { whole = true; look(); });
$("spotView").addEventListener("click", (e) => {
  const view = e.target.dataset.view;
  if (!view || $("worst").dataset.view === view) return;
  const swap = () => {
    $("worst").dataset.view = view;
    for (const b of $("spotView").children) b.setAttribute("aria-pressed", b.dataset.view === view);
  };
  swap();
  const now = view === "table" ? $("spotTable") : $("spots");
  if (!still()) now.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 280, easing: "ease-out" });
});

once($("worst"), () => {
  map = baseMap($("worstMap"), { attributionControl: false, dragging: !L.Browser.mobile });
  drawing = new RoadDrawing(map, { width: 6, cased: 6 });
  if (front) pinUp();
  new ResizeObserver(() => { map.invalidateSize({ animate: false }); if (front) look(true); }).observe($("worstMap"));
}, { rootMargin: "500px" });
whileSeen($("worst"), (is) => { if (drawing) { drawing.live = is; if (is) drawing.draw(); } }, { rootMargin: "60px" });

// ---------- the report: real pages of the PDF, to look through before opening it ----------

const sheet = $("reader"), PAGES = 4;
let page = 1;
const file = (n) => `site/report/${front.id}-${n}.webp`;
document.addEventListener("road", () => {
  for (const img of document.querySelectorAll("[data-page]")) if (img.getAttribute("src") !== file(img.dataset.page)) img.src = file(img.dataset.page);
});
function turn(n) {
  page = Math.max(1, Math.min(PAGES, n));
  const img = $("readerPage");
  img.src = file(page);
  img.alt = `Page ${page} of the ${front.road.summary.route_name} audit report`;
  $("readerCount").textContent = `Page ${page}. The first ${PAGES} pages are shown here.`;
  $("readerBack").disabled = page === 1; $("readerNext").disabled = page === PAGES;
  sheet.querySelector(".paper").scrollTop = 0;
}
for (const b of document.querySelectorAll("[data-read]")) b.addEventListener("click", () => { if (front) { turn(Number(b.dataset.read)); sheet.showModal(); } });
$("readerBack").addEventListener("click", () => turn(page - 1));
$("readerNext").addEventListener("click", () => turn(page + 1));
$("readerClose").addEventListener("click", () => sheet.close());
sheet.addEventListener("click", (e) => { if (e.target === sheet) sheet.close(); });
sheet.addEventListener("keydown", (e) => { if (e.key === "ArrowRight") turn(page + 1); if (e.key === "ArrowLeft") turn(page - 1); });
