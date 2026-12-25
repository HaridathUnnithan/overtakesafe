import * as R from "./rules.js";

// Banner and voice text. Change the wording here only.
const WORDING = {
  green: { headline: "Clear view ahead – check traffic", detail: "The road shape gives enough view at this speed. This page cannot see traffic." },
  amber: {
    headline: (dist) => `No overtaking for next ${dist}`,
    long: "No overtaking here",
  },
  red: { headline: (cause, kmph) => `${cause}: slow to ${kmph} km/h` },
  redAhead: { headline: (cause, dist) => `${cause} in ${dist}`, detail: (kmph) => `Slow to ${kmph} km/h. Do not start overtaking.` },
};
const COLOURS = { overtake_ok: "#16a34a", no_overtaking: "#f59e0b", ssd_deficit: "#dc2626" }; // the same as the dashboard;

const MAX_ACCURACY_M = 50; // a worse fix could be on another bend
const OFF_ROUTE_M = 40;
const LONG_STRETCH_M = 2000; // beyond this the distance is left out: it means little to a driver
const ROADS = ["NH744", "NH183"]; // the buttons at the top
const COUNTDOWN_M = 300; // count down to the next red stretch from here: our own choice, not an IRC distance
const RED_AHEAD_M = 1000; // amber also mentions the next red stretch when it is this close
const LOST_AFTER_MS = 10000; // no fix for this long while moving: stop showing a colour
const SPEED_HOLD_MS = 2000; // judge by the highest speed in this window, so the colour does not flicker
const VOICE_LIMIT_DROP = 10; // km/h
const VOICE_HOLD_MS = 1000; // a new state must last this long before it is spoken

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const testSpeed = params.has("speed") ? Number(params.get("speed")) : null;

let table, segments, map, marker, lines, drawnSpeed;
let mode = null; // "gps" | "sim"
let following = true;
let track; // what is known about the current drive

function resetTrack() {
  track = { fixes: [], speeds: [], chainage: null, at: 0, direction: 0, anchor: null, moving: false };
}

// ---------- loading ----------

async function getJson(url) {
  const res = await fetch(url, { cache: "no-cache" });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return res.json();
}

async function load() {
  const route = params.get("route") ?? "NH744";
  const wanted = params.get("data");
  if (!/^[\w-]+$/.test(route)) throw new Error("Route names use letters, numbers, - and _ only");
  if (wanted && !["results", "sample_results"].includes(wanted)) throw new Error("data must be results or sample_results");

  let geojson = null, folder;
  for (folder of wanted ? [wanted] : ["results", "sample_results"]) {
    geojson = await getJson(`../${folder}/${route}_segments.geojson`);
    if (geojson) break;
  }
  if (!geojson) throw new Error(`No segments file found for route ${route}`);
  const [summary, shared] = await Promise.all([
    getJson(`../${folder}/${route}_summary.json`),
    getJson("../engine/irc_table.json"),
  ]);
  if (!shared) throw new Error("engine/irc_table.json is missing");
  segments = R.loadSegments(geojson);
  table = R.checkTable(shared);

  $("route").textContent = summary?.route_name ?? route;
  if (ROADS.includes(route)) showRoads(route);
  if (folder === "sample_results") {
    $("badge").textContent = "FAKE SAMPLE DATA";
    $("badge").hidden = false;
  } else if (/^not validated/i.test(summary?.validation?.notes ?? "")) {
    $("badge").textContent = "NOT VALIDATED";
    $("badge").hidden = false;
  }
  if (table.values_verified !== true) $("notes").append(" IRC distances are not verified yet.");
}

// Plain links, so a tap starts the other road afresh. Other settings in the address are kept.
function showRoads(current) {
  for (const road of ROADS) {
    const a = document.createElement("a");
    const query = new URLSearchParams(params);
    query.set("route", road);
    a.href = `?${query}`;
    a.textContent = road.replace("NH", "NH ");
    if (road === current) a.setAttribute("aria-current", "page");
    $("roads").append(a);
  }
}

// ---------- map ----------

function drawMap() {
  map = L.map("map", { preferCanvas: true, zoomSnap: 0.5 });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors | Terrain: Copernicus DEM',
  }).addTo(map);
  const latlngs = (s) => s.line.map((p) => [p.lat, p.lon]);
  L.polyline(segments.map(latlngs), { color: "#1d2326", weight: 11, interactive: false }).addTo(map);
  lines = segments.map((s) => L.polyline(latlngs(s), { weight: 7, interactive: false }).addTo(map));
  marker = L.marker([0, 0], {
    interactive: false, keyboard: false,
    icon: L.divIcon({
      className: "car", iconSize: [40, 40],
      html: '<svg viewBox="0 0 40 40" width="40" height="40"><circle cx="20" cy="20" r="18" fill="#fff"/>' +
        '<path d="M20 6 31 31 20 25.5 9 31z" fill="#2563eb" stroke="#142b45" stroke-width="1.5" stroke-linejoin="round"/></svg>',
    }),
  });
  map.fitBounds(L.featureGroup(lines).getBounds(), { padding: [20, 20] });
  map.on("dragstart", () => { if (mode) setFollowing(false); });
  recolour(segments[0].design_speed_kmph);
}

function recolour(speed) {
  if (speed === drawnSpeed) return;
  drawnSpeed = speed;
  lines.forEach((line, i) => line.setStyle({ color: COLOURS[R.statusAt(table, segments[i].available_sd_m, speed)] }));
}

function setFollowing(on) {
  following = on;
  $("recentre").hidden = on;
}

function moveMarker(p) {
  marker.setLatLng([p.lat, p.lon]).addTo(map);
  if (!following) return;
  if (map.getZoom() < 15) map.setView([p.lat, p.lon], 16, { animate: false });
  else map.panTo([p.lat, p.lon], { animate: false });
}

// ---------- one position in, one banner out ----------

// The phone's own speed if it gives one, else distance over time, else null.
function speedOf(fix) {
  if (Number.isFinite(fix.speedMs) && fix.speedMs >= 0) return fix.speedMs * 3.6;
  const before = track.fixes.find((f) => fix.at - f.at >= 1000 && fix.at - f.at <= 10000);
  if (!before) return null;
  const kmph = (R.distanceM(before, fix) / (fix.at - before.at)) * 3600;
  return kmph < 200 ? kmph : null; // faster means the position jumped
}

function onFix(fix) {
  const measured = speedOf(fix);
  const speedNow = testSpeed !== null && mode === "gps" ? testSpeed : measured;
  track.moving = measured !== null && measured > 5;
  track.fixes = [...track.fixes.filter((f) => fix.at - f.at <= 10000), fix];
  moveMarker(fix);

  if (fix.accuracyM > MAX_ACCURACY_M) {
    return showNothing("Weak GPS signal", `Position is only known to within ${Math.round(fix.accuracyM)} m.`);
  }
  const reachM = 100 + (60 * (fix.at - track.at)) / 1000; // 60 m/s is faster than any car here
  const hit = R.locate(segments, fix, track.chainage, reachM);
  if (hit.offM > Math.max(OFF_ROUTE_M, fix.accuracyM)) {
    track.chainage = track.anchor = null;
    track.direction = 0;
    const away = hit.offM < 1000 ? `${Math.round(hit.offM)} m` : `${(hit.offM / 1000).toFixed(1)} km`;
    return showNothing("Not on the mapped route", `The route is ${away} away.`);
  }
  track.chainage = hit.chainage;
  track.at = fix.at;
  track.anchor ??= hit.chainage;
  if (Math.abs(hit.chainage - track.anchor) >= 15) {
    track.direction = Math.sign(hit.chainage - track.anchor);
    track.anchor = hit.chainage;
  }

  const seg = segments[hit.index];
  let speed, note = "";
  if (speedNow === null) {
    speed = seg.design_speed_kmph; // the cautious choice until the speed is known
    note = "assumed, speed not known yet";
  } else {
    track.speeds = [...track.speeds.filter((s) => fix.at - s.at <= SPEED_HOLD_MS), { at: fix.at, kmph: speedNow }];
    speed = Math.round(Math.max(...track.speeds.map((s) => s.kmph)));
    if (mode === "sim") note = "simulated";
    else if (testSpeed !== null) note = "test speed";
  }
  turnMarker(hit.chainage);
  showSegment(seg, hit, speed, note);
}

// Point the arrow along the road, once the direction of travel is known.
function turnMarker(chainage) {
  const ahead = 15 * (track.direction || 1);
  const a = R.pointAt(segments, chainage), b = R.pointAt(segments, Math.min(simEnd(), Math.max(simStart(), chainage + ahead)));
  const x = (b.lon - a.lon) * Math.cos((a.lat * Math.PI) / 180), y = b.lat - a.lat;
  if (x || y) marker.getElement().firstElementChild.style.transform = `rotate(${(Math.atan2(x, y) * 180) / Math.PI}deg)`;
}

const metres = (m) => (m < 995 ? `${Math.max(10, Math.ceil(m / 10) * 10)} m` : `${(Math.ceil(m / 100) / 10).toFixed(1)} km`);

const spokenDistance = (text) => text.replace(/ m$/, " metres").replace(/ km$/, " kilometres");
const causeOf = ({ vertical_sd_m: v, horizontal_sd_m: h }) => (v < h ? "Sharp crest" : h < v ? "Sharp bend" : "Bend or crest");

function showSegment(seg, hit, speed, note) {
  const state = R.statusAt(table, seg.available_sd_m, speed);
  const ahead = R.noOvertakingFor(table, segments, hit.index, hit.chainage, speed, track.direction);
  const isLong = ahead.metres > LONG_STRETCH_M;
  const noOvertaking = (toText) => (isLong ? WORDING.amber.long : WORDING.amber.headline(toText(metres(ahead.metres))));
  const red = state === "ssd_deficit" ? null : R.nextRed(table, segments, hit.index, hit.chainage, speed, track.direction);
  let headline, detail, say = null, limit = null, shown = state;
  if (red && red.metres <= COUNTDOWN_M) {
    shown = "red_ahead";
    limit = R.advisorySpeed(table, red.segment.available_sd_m);
    const cause = causeOf(red.segment);
    headline = WORDING.redAhead.headline(cause, metres(red.metres));
    detail = WORDING.redAhead.detail(limit);
    say = `${cause} ahead. Slow to ${limit}.`;
  } else if (state === "overtake_ok") {
    ({ headline, detail } = WORDING.green);
  } else if (state === "no_overtaking") {
    headline = noOvertaking((d) => d);
    say = noOvertaking(spokenDistance);
    detail = `Overtaking at ${speed} km/h needs ${Math.ceil(R.osd(table, speed))} m.`;
    if (red && red.metres <= RED_AHEAD_M) {
      detail += ` ${causeOf(red.segment)} in ${metres(red.metres)}: slow to ${R.advisorySpeed(table, red.segment.available_sd_m)} km/h.`;
    }
  } else {
    limit = R.advisorySpeed(table, seg.available_sd_m);
    const cause = causeOf(seg);
    headline = WORDING.red.headline(cause, limit);
    detail = `${noOvertaking((d) => d)}.`;
    say = `${cause}. Slow to ${limit}.`;
  }
  if (state !== "overtake_ok" && ahead.toRouteEnd && !isLong) detail += ` The mapped route ends in ${metres(ahead.metres)}.`;
  if (seg.confidence === "low") detail += " Low-confidence data here.";

  setBanner(shown, headline, detail);
  $("speed").textContent = speed;
  $("speedNote").textContent = note;
  $("view").textContent = `${seg.available_sd_m} m`;
  $("place").textContent = `km ${(hit.chainage / 1000).toFixed(2)}`;
  recolour(speed);
  considerVoice(shown, limit, say);
}

function setBanner(state, headline, detail) {
  $("banner").dataset.state = state;
  // Only touch the text when it changes, so screen readers are not flooded.
  if ($("headline").textContent !== headline) $("headline").textContent = headline;
  $("detail").textContent = detail;
}

function showNothing(headline, detail) {
  setBanner("unknown", headline, detail);
  $("speed").textContent = "–";
  $("speedNote").textContent = "";
  $("view").textContent = $("place").textContent = "–";
  considerVoice("unknown", null, null);
}

// ---------- voice ----------

let voiceOn = true;
let spoken = { state: null, limit: null };
let pending = null;

function speak(text) {
  if (!voiceOn || !window.speechSynthesis) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-IN";
  speechSynthesis.speak(u);
}

// Speaks on entering amber or red, and again inside red when the next bend is much tighter.
function considerVoice(state, limit, text) {
  // Reaching the bend just announced is not news, unless it is tighter than announced.
  if (state === "ssd_deficit" && spoken.state === "red_ahead" && limit >= spoken.limit) spoken.state = state;
  if (state === spoken.state && limit > spoken.limit) spoken.limit = limit; // an easier bend: compare the next one with this
  const isNew = state !== spoken.state || (limit !== null && limit <= spoken.limit - VOICE_LIMIT_DROP);
  if (!isNew) { pending = null; return; }
  if (!pending || pending.state !== state) pending = { state, since: performance.now() };
  if (performance.now() - pending.since < VOICE_HOLD_MS) return;
  pending = null;
  spoken = { state, limit };
  if (text) speak(text);
}

function silence() {
  pending = null;
  spoken = { state: null, limit: null };
  window.speechSynthesis?.cancel();
}

// ---------- GPS ----------

let watchId = null, lostTimer = null, lastFixAt = 0, wakeLock = null;

function onGps(pos) {
  if (mode !== "gps") return;
  lastFixAt = performance.now();
  const c = pos.coords;
  onFix({ lat: c.latitude, lon: c.longitude, speedMs: c.speed, accuracyM: c.accuracy, at: lastFixAt });
}

function onGpsError(err) {
  if (mode !== "gps") return;
  if (err.code === err.PERMISSION_DENIED) {
    stop();
    showNothing("Location is blocked", "Allow location for this site in the browser settings, then try again.");
  } else if (err.code === err.POSITION_UNAVAILABLE) {
    showLost();
  }
}

const showLost = () => showNothing("GPS signal lost", "No overtaking advice until the position returns.");

function startGps() {
  stop();
  if (!window.isSecureContext || !navigator.geolocation) {
    return showNothing("GPS is not available", "Phones only share location with https pages. Use the GitHub Pages link.");
  }
  mode = "gps";
  begin();
  showNothing("Finding your position", "Stay in the open if this takes long.");
  watchId = navigator.geolocation.watchPosition(onGps, onGpsError, { enableHighAccuracy: true, maximumAge: 0 });
  // Browsers go quiet when the phone is parked, which is fine. Silence while moving means the signal is gone.
  lostTimer = setInterval(() => {
    if (track.moving && performance.now() - lastFixAt > LOST_AFTER_MS) showLost();
  }, 1000);
  keepAwake();
}

async function keepAwake() {
  try { wakeLock = await navigator.wakeLock?.request("screen"); } catch { /* the phone may refuse on low battery */ }
}

// ---------- simulation ----------

let simTimer = null, simAt = 0, simTick = 0;
const simStart = () => segments[0].chainage_start_m;
const simEnd = () => segments[segments.length - 1].chainage_end_m;

function simFix(movingKmph) {
  $("simPos").value = simAt;
  $("simPosOut").textContent = `km ${(simAt / 1000).toFixed(2)}`;
  onFix({ ...R.pointAt(segments, simAt), speedMs: movingKmph / 3.6, accuracyM: 5, at: performance.now() });
}

function setPlaying(on) {
  clearInterval(simTimer);
  simTimer = null;
  $("simPlay").textContent = on ? "Pause" : "Play";
  if (!on) return;
  if (simAt >= simEnd()) jumpTo(simStart());
  simTick = performance.now();
  simTimer = setInterval(() => {
    const now = performance.now();
    const kmph = Number($("simSpeed").value);
    simAt = Math.min(simEnd(), simAt + (kmph / 3.6) * ((now - simTick) / 1000) * Number($("simRate").value));
    simTick = now;
    simFix(kmph);
    if (simAt >= simEnd()) setPlaying(false);
  }, 200);
}

function jumpTo(chainage) {
  simAt = chainage;
  resetTrack();
  track.direction = 1;
}

function startSim() {
  stop();
  mode = "sim";
  begin();
  $("simPanel").hidden = false;
  map.invalidateSize();
  jumpTo(simStart());
  setPlaying(true);
}

// ---------- shared start and stop ----------

function begin() {
  resetTrack();
  setFollowing(true);
  $("gps").textContent = mode === "gps" ? "Stop GPS" : "Use GPS";
  $("sim").textContent = mode === "sim" ? "Stop" : "Simulate";
  // iPhones only allow speech after it has been started once from a tap.
  if (window.speechSynthesis) speechSynthesis.speak(new SpeechSynthesisUtterance(""));
}

function stop() {
  if (watchId !== null) navigator.geolocation.clearWatch(watchId);
  clearInterval(lostTimer);
  watchId = lostTimer = null;
  setPlaying(false);
  wakeLock?.release();
  wakeLock = null;
  silence();
  mode = null;
  $("simPanel").hidden = true;
  $("gps").textContent = "Use GPS";
  $("sim").textContent = "Simulate";
  marker.remove();
  map.invalidateSize();
  showReady();
}

function showReady() {
  showNothing("Ready", "Use your GPS on the route, or replay a drive.");
  $("banner").dataset.state = "idle";
}

function wireUp() {
  $("gps").onclick = () => (mode === "gps" ? stop() : startGps());
  $("sim").onclick = () => (mode === "sim" ? stop() : startSim());
  $("recentre").onclick = () => setFollowing(true);
  $("voice").onclick = () => {
    voiceOn = !voiceOn;
    $("voice").textContent = voiceOn ? "Voice on" : "Voice off";
    $("voice").setAttribute("aria-pressed", voiceOn);
    if (!voiceOn) window.speechSynthesis?.cancel();
  };
  $("simPlay").onclick = () => setPlaying(simTimer === null);
  $("simSpeed").oninput = () => {
    $("simSpeedOut").textContent = `${$("simSpeed").value} km/h`;
    track.speeds = [];
    simFix(Number($("simSpeed").value));
  };
  $("simSpeed").value = segments[0].design_speed_kmph;
  $("simSpeedOut").textContent = `${$("simSpeed").value} km/h`;
  $("simPos").min = simStart();
  $("simPos").max = simEnd();
  $("simPos").oninput = () => {
    jumpTo(Number($("simPos").value));
    simFix(Number($("simSpeed").value));
  };
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && mode === "gps") keepAwake(); // the lock is dropped when the page is hidden
  });
  $("gps").disabled = $("sim").disabled = false;
}

try {
  if (testSpeed !== null && !(testSpeed >= 0 && testSpeed <= 200)) throw new Error("speed must be 0 to 200");
  await load();
  drawMap();
  wireUp();
  showReady();
} catch (err) {
  console.error(err);
  setBanner("unknown", "Could not load the route", err.message);
}
