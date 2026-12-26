// One simulated drive shown on two screens: the driver alert and the phone page.
// The warnings follow the rules and wording of mobile/app.js; change both together.
import * as R from "../mobile/rules.js";
import { still, whileSeen, once, clamp } from "./motion.js";
import { CAR, RoadDrawing, baseMap, startOf, endOf, segmentAt, headingAt } from "./road.js";

const $ = (id) => document.getElementById(id);
const COUNTDOWN_M = 300; // as on the phone page: our own choice, not an IRC distance
const FASTER = 3; // times real speed
const BEND = { NH744: 10870 }; // the bend in the demo video; otherwise the first red stretch after a clear run-up
const EDGE = 110; // the maps are this much larger than their frames on every side

let front = null, at = 0, from = 0, to = 0, playing = !still(), seen = false, voice = false, frame, before = null, shownState = "", screens = null;

document.addEventListener("road", ({ detail }) => {
  const other = front?.id !== detail.id;
  front = detail;
  for (const b of $("rideSpeeds").children) b.setAttribute("aria-pressed", Number(b.dataset.v) === front.speed);
  if (other) {
    const segs = front.segments, red = segs.findIndex((s, i) => s.chainage_start_m === BEND[front.id] ||
      (!BEND[front.id] && i > 5 && s.available_sd_m < R.ssd(front.table, 50) && segs.slice(i - 4, i).every((p) => p.available_sd_m >= R.ssd(front.table, 50))));
    const bend = segs[Math.max(5, red)].chainage_start_m;
    from = Math.max(startOf(front.road), bend - 480); to = Math.min(endOf(front.road), bend + 900);
    at = still() ? bend - 80 : from;
    screens?.forEach((s) => s.setRoad(front.road));
  }
  show();
});

// A map that slides under a car fixed on the screen. The picture is moved by the graphics chip;
// Leaflet only gets involved every hundred pixels or so.
class Screen {
  constructor(el, zoom, options) {
    this.el = el; this.zoom = zoom;
    this.sheet = el.querySelector(".sheet");
    this.map = baseMap(this.sheet, { fadeAnimation: false });
    this.drawing = new RoadDrawing(this.map, options);
    this.car = el.querySelector(".here");
    this.car.innerHTML = CAR;
    this.angle = null;
    new ResizeObserver(() => { this.map.invalidateSize({ animate: false }); this.base = null; show(); }).observe(el);
  }
  setRoad(road) { this.road = road; this.base = null; this.angle = null; this.move(at); this.drawing.setRoad(road); }
  move(m) {
    const p = R.pointAt(this.road.segments, m), here = L.latLng(p.lat, p.lon), q = this.map.project(here, this.zoom);
    if (!this.base || Math.max(Math.abs(q.x - this.base.x), Math.abs(q.y - this.base.y)) > EDGE - 14) {
      this.map.setView(here, this.zoom, { animate: false });
      this.base = this.map.project(this.map.getCenter(), this.zoom);
    }
    this.sheet.style.transform = `translate3d(${this.base.x - q.x}px, ${this.base.y - q.y}px, 0)`;
    const want = headingAt(this.road, m, 12);
    this.angle = this.angle === null ? want : this.angle + ((((want - this.angle) % 360) + 540) % 360 - 180) * 0.2;
    this.car.firstElementChild.style.transform = `rotate(${this.angle}deg)`;
  }
}

const metres = (m) => (m < 995 ? `${Math.max(10, Math.ceil(m / 10) * 10)} m` : `${(Math.ceil(m / 100) / 10).toFixed(1)} km`);
const causeOf = ({ vertical_sd_m: v, horizontal_sd_m: h }) => (v < h ? "Sharp crest" : h < v ? "Sharp bend" : "Bend or crest");

function warning() {
  const { table, segments, speed } = front, seg = segmentAt(front.road, at), i = segments.indexOf(seg), state = R.statusAt(table, seg.available_sd_m, speed);
  const ahead = R.noOvertakingFor(table, segments, i, at, speed, 1), long = ahead.metres > 2000;
  const amber = long ? "No overtaking here" : `No overtaking for next ${metres(ahead.metres)}`;
  const red = state === "ssd_deficit" ? null : R.nextRed(table, segments, i, at, speed, 1), base = { seg, left: null, limit: null };
  if (red && red.metres <= COUNTDOWN_M) {
    const limit = R.advisorySpeed(table, red.segment.available_sd_m), cause = causeOf(red.segment);
    return { ...base, state: "red_ahead", limit, left: red.metres / COUNTDOWN_M, headline: `${cause} in ${metres(red.metres)}`, detail: `Slow to ${limit} km/h. Do not start overtaking.`, say: `${cause} ahead. Slow to ${limit}.` };
  }
  if (state === "overtake_ok") return { ...base, state, headline: "Clear view ahead – check traffic", detail: "The road shape gives enough view at this speed. This page cannot see traffic." };
  if (state === "no_overtaking") return { ...base, state, headline: amber, detail: `Overtaking at ${speed} km/h needs ${Math.ceil(R.osd(table, speed))} m.`, say: amber };
  const limit = R.advisorySpeed(table, seg.available_sd_m), cause = causeOf(seg);
  return { ...base, state, limit, headline: `${cause}: slow to ${limit}\u00a0km/h`, detail: `${amber}.`, say: `${cause}. Slow to ${limit}.` };
}

const text = (el, value) => { if (el.textContent !== value) el.textContent = value; };

function show() {
  if (!front || !screens) return;
  for (const s of screens) if (s.road) s.move(at);
  const w = warning();
  for (const el of document.querySelectorAll(".banner")) {
    el.dataset.state = w.state;
    text(el.querySelector("strong"), w.headline);
    text(el.querySelector("p"), w.detail);
    const sign = el.querySelector(".sign");
    if (sign) { sign.classList.toggle("on", !!w.limit); if (w.limit) text(sign, String(w.limit)); }
    const left = el.querySelector(".left");
    if (left) left.style.transform = `scaleX(${w.left ?? 0})`;
  }
  $("ride").dataset.state = w.state;
  for (const el of document.querySelectorAll("[data-ride-see]")) text(el, `${w.seg.available_sd_m} m`);
  for (const el of document.querySelectorAll("[data-ride-at]")) text(el, `km ${(at / 1000).toFixed(2)}`);
  $("rideBar").style.transform = `scaleX(${clamp((at - from) / (to - from))})`;
  const key = `${w.state}${w.limit}`;
  if (key !== shownState) {
    shownState = key;
    if (seen && !still()) for (const el of document.querySelectorAll(".banner .words"))
      el.animate([{ transform: "translateY(10px)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 260, easing: "cubic-bezier(.2,.8,.2,1)" });
    if (voice && playing && seen && w.say) speak(w.say);
  }
}

function speak(words) {
  if (!("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(words);
  u.lang = "en-IN";
  speechSynthesis.speak(u);
}

function tick(now) {
  if (before !== null) {
    at += (front.speed / 3.6) * FASTER * Math.min(0.06, (now - before) / 1000);
    if (at >= to) { at = from; screens.forEach((s) => { s.angle = null; }); }
    show();
  }
  before = now;
  frame = requestAnimationFrame(tick);
}
function run() {
  cancelAnimationFrame(frame);
  before = null;
  const go = playing && seen && front && screens;
  $("ride").classList.toggle("playing", !!go);
  $("ridePlay").classList.toggle("on", playing);
  text($("ridePlayText"), playing ? "Pause" : "Play");
  if (go) frame = requestAnimationFrame(tick);
}

$("ridePlay").addEventListener("click", () => { playing = !playing; if (!playing && "speechSynthesis" in window) speechSynthesis.cancel(); run(); });
$("rideAgain").addEventListener("click", (e) => {
  at = from; playing = true; shownState = ""; show(); run();
  if (!still()) e.currentTarget.querySelector("svg").animate([{ transform: "none" }, { transform: "rotate(-360deg)" }], { duration: 500, easing: "ease-out" });
});
$("rideVoice").addEventListener("click", () => {
  voice = !voice;
  $("rideVoice").setAttribute("aria-pressed", voice);
  text($("rideVoiceText"), voice ? "Voice on" : "Voice off");
  if (voice && front) speak(warning().say ?? "Voice on"); else if ("speechSynthesis" in window) speechSynthesis.cancel();
});
$("rideSpeeds").addEventListener("click", (e) => { if (e.target.dataset.v) document.dispatchEvent(new CustomEvent("set-speed", { detail: Number(e.target.dataset.v) })); });

// The maps are only made when the reader gets near.
once($("ride"), () => {
  screens = [new Screen($("alertMap"), 16, { width: 9, cased: 8 }), new Screen($("phoneMap"), 15.5, { width: 7, cased: 5, casing: "#1d2326" })];
  if (front) screens.forEach((s) => s.setRoad(front.road));
  show(); run();
}, { rootMargin: "500px" });
whileSeen($("ride"), (is) => { seen = is; screens?.forEach((s) => { s.drawing.live = is; if (is) s.drawing.draw(); }); if (!is && "speechSynthesis" in window) speechSynthesis.cancel(); run(); }, { rootMargin: "60px" });
document.addEventListener("visibilitychange", () => { before = null; });
