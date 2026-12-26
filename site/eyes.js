// "Through the driver's eyes": the story, the buttons and the clock. The picture is in scene.js.
import { bendAt, meeting, LANE } from "./bend.js";

const $ = (id) => document.getElementById(id);
const still = matchMedia("(prefers-reduced-motion: reduce)");
const SPOTS = { NH744: [5570, 19670, 1570, 3570], NH183: [19180, 30980, 20880, 23880] }; // among the shortest views; 17670 is left out as a likely false alarm
const RUN = 4.2; // seconds from pressing the button to first sight
const LORRY = 0.55; // the lorry's share of the driver's speed

const box = $("eyes"), stageBox = $("stage");
let front, stage, spot, scene, clock = 0, rate = 1, mode = null, running = false, frame, before, slow = 0, near = false, stale = false;

document.addEventListener("road", ({ detail }) => {
  const other = front?.id !== detail.id, faster = front && front.speed !== detail.speed;
  front = detail;
  if (other) {
    $("eyesSpots").innerHTML = SPOTS[front.id].map((m) => `<button data-m="${m}">km ${(m / 1000).toFixed(1)}</button>`).join("");
    choose(SPOTS[front.id][0]);
  } else if (faster && stage && scene) {
    // The bend is the same at any speed: only the clock and the readouts start again, once the drawing is in view.
    if (near) reset(); else stale = true;
  }
});

function choose(m) {
  spot = front.segments.find((s) => s.chainage_start_m === m);
  for (const b of $("eyesSpots").children) b.setAttribute("aria-pressed", Number(b.dataset.m) === m);
  $("eyesKm").textContent = `km ${(m / 1000).toFixed(1)}`;
  $("eyesUnvalidated").hidden = front.id === "NH744";
  scene = null;
  if (stage) prepare();
}

function prepare() {
  if (scene?.spot !== spot) {
    const bend = bendAt(front.segments, spot);
    scene = { spot, bend, ...meeting(bend, spot.available_sd_m) };
    stage.build(bend, scene.bank, spot.chainage_start_m);
  }
  reset();
}

function reset() {
  running = false;
  cancelAnimationFrame(frame);
  mode = null; clock = 0; rate = 1;
  box.dataset.state = "ready";
  $("eyesSay").textContent = "";
  stage.resize();
  picture();
}

// Where everything is, t seconds after the button.
function at(t) {
  const v = front.speed / 3.6, view = spot.available_sd_m, start = scene.m - view / 2 - v * RUN;
  const ease = (x) => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };
  const over = mode === "overtake";
  return {
    eye: { s: start + v * t * (mode === "stay" ? LORRY : 1), offset: over ? -LANE + 2 * LANE * ease((t - 0.2) / 1.6) : -LANE },
    truck: { s: start + 12 + v * LORRY * t },
    other: { s: scene.m + view / 2 + v * (RUN - t) },
    fix: mode === "stay",
  };
}

function picture(t = clock) {
  if (!stage || !scene) return;
  const now = at(t);
  stage.draw(now);
  const swing = mode === "overtake" ? Math.sin(Math.max(0, Math.min(1, (t - 0.2) / 1.6)) * Math.PI * 2) * 16 : 0;
  $("wheel").style.transform = `rotate(${swing}deg)`;
  $("eyesSpeed").textContent = Math.round(front.speed * (mode === "stay" || !mode ? LORRY : 1));
  return now;
}

const meetAt = () => RUN + spot.available_sd_m / (2 * (front.speed / 3.6));

function play(newMode, newRate = 1) {
  if (!scene) return;
  mode = newMode; rate = newRate;
  clock = rate < 1 ? RUN - 0.5 : 0;
  if (still.matches) return finish();
  box.dataset.state = "running";
  running = true; before = null;
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(tick);
}

function tick(now) {
  if (!running) return;
  clock += before === null ? 0 : Math.min(0.1, (now - before) / 1000) * rate;
  if (before !== null) slow = slow === -Infinity ? slow : Math.max(0, slow + (now - before > 34 ? 1 : -1));
  if (slow === 14) { stage.lighter(); slow = -Infinity; }
  before = now;
  const place = picture();
  if (mode === "overtake") {
    const gap = Math.max(0, place.other.s - place.eye.s);
    if (clock >= RUN) {
      box.dataset.state = "seen";
      $("eyesGap").textContent = `${Math.round(Math.min(gap, spot.available_sd_m))} m`;
    }
    if (clock >= meetAt() - 0.12) return finish();
  } else if (place.other.s < place.eye.s - 6) return finish();
  frame = requestAnimationFrame(tick);
}

function finish() {
  running = false;
  cancelAnimationFrame(frame);
  const v = front.speed, view = spot.available_sd_m;
  if (mode === "overtake") {
    // Go back to the moment the other car came into view, and say what it meant.
    clock = RUN + 0.04;
    picture();
    $("eyesBig").textContent = `${(meetAt() - RUN).toFixed(1)} seconds`.replace(/^1\.0 seconds/, "1 second");
    $("eyesWhat").textContent = `That is about how long you had, from first seeing the car to meeting it, if you both do ${v} km/h.`;
    $("eyesWhy").textContent = `In view: ${view} m. To stop: ${front.stop} m. To overtake: ${front.pass} m.`;
  } else {
    if (still.matches) { clock = RUN + 0.4; picture(); }
    $("eyesBig").textContent = "It goes past";
    $("eyesWhat").textContent = "Same car, same moment, but you stayed in your lane. A continuous yellow line and a No Overtaking sign ask every driver to do that here.";
    $("eyesWhy").textContent = view < front.stop ? `The view is also too short to stop from ${v} km/h, so the advisory speed is ${spot.advisory_speed_kmph} km/h.` : "";
  }
  box.dataset.state = mode === "overtake" ? "met" : "stayed";
  $("eyesSay").textContent = `${$("eyesBig").textContent}. ${$("eyesWhat").textContent} ${$("eyesWhy").textContent}`;
}

$("eyesGo").addEventListener("click", () => play("overtake"));
$("eyesStay").addEventListener("click", () => play("stay"));
$("eyesSlow").addEventListener("click", () => play("overtake", 0.2));
$("eyesAgain").addEventListener("click", reset);
$("eyesSpots").addEventListener("click", (e) => { if (e.target.dataset.m) choose(Number(e.target.dataset.m)); });

new IntersectionObserver((seen) => {
  near = seen[seen.length - 1].isIntersecting;
  if (near && stale && scene) { stale = false; reset(); }
}, { rootMargin: "60px" }).observe(box);

// The 3D library is only fetched when the reader gets near.
new IntersectionObserver(async (seen, watcher) => {
  if (!seen.some((s) => s.isIntersecting)) return;
  watcher.disconnect();
  try {
    const { createStage } = await import("./scene.js");
    await document.fonts?.ready;
    stage = createStage($("eyesCanvas"));
    if (front) prepare();
    new ResizeObserver(() => { stage.resize(); if (!running) picture(); }).observe(stageBox);
  } catch (error) {
    console.error(error);
    box.dataset.state = "off";
  }
}, { rootMargin: "700px" }).observe(box);
