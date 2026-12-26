// The shape of one bend, and where two cars first see each other on it. No page, no 3D.
// Distances are metres. Offsets are across the road: positive is the driver's right.
import { distanceM } from "../mobile/rules.js";

export const LANE = 1.75; // centre of a 3.5 m lane
export const EYE = 0.35; // the driver sits on the right
const REACH = 260; // road kept on each side of the spot
const FAR = 110; // sightings further away than this are before the run starts

// The mapped centre line round a chainage, smoothed, one point a metre,
// turned so that the bend goes to the driver's right: the overtaking lane is then on the inside.
export function bendAt(segments, segment) {
  const mid = (segment.chainage_start_m + segment.chainage_end_m) / 2, raw = [];
  for (const s of segments) {
    if (s.chainage_end_m < mid - REACH || s.chainage_start_m > mid + REACH) continue;
    for (const p of s.line) if (!raw.length || distanceM(raw[raw.length - 1], p) > 0.5) raw.push(p);
  }
  const o = segment.line[Math.floor(segment.line.length / 2)];
  const kx = distanceM(o, { lat: o.lat, lon: o.lon + 0.01 }) / 0.01, ky = distanceM(o, { lat: o.lat + 0.01, lon: o.lon }) / 0.01;
  let pts = even(raw.map((p) => ({ x: (p.lon - o.lon) * kx, y: (p.lat - o.lat) * ky })));
  for (let k = 0; k < 3; k++) pts = pts.map((p, i) => mean(pts.slice(Math.max(0, i - 3), i + 4)));
  pts = even(pts);
  let at = 0;
  pts.forEach((p, i) => { if (Math.hypot(p.x, p.y) < Math.hypot(pts[at].x, pts[at].y)) at = i; });
  const turn = angle(heading(pts, at + 45) - heading(pts, at - 45));
  if (turn > 0) { pts.reverse(); at = pts.length - 1 - at; } // anticlockwise is a left bend
  return { pts, at };
}

const mean = (list) => ({ x: list.reduce((a, p) => a + p.x, 0) / list.length, y: list.reduce((a, p) => a + p.y, 0) / list.length });
const angle = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const heading = (pts, i) => {
  const a = pts[Math.max(0, Math.min(pts.length - 2, Math.round(i) - 1))], b = pts[Math.max(1, Math.min(pts.length - 1, Math.round(i) + 1))];
  return Math.atan2(b.y - a.y, b.x - a.x);
};
function even(list) {
  const out = [list[0]];
  let left = 1;
  for (let i = 1; i < list.length; i++) {
    const a = list[i - 1], b = list[i], d = Math.hypot(b.x - a.x, b.y - a.y);
    let t = left;
    for (; t <= d; t += 1) out.push({ x: a.x + ((b.x - a.x) * t) / d, y: a.y + ((b.y - a.y) * t) / d });
    left = t - d;
  }
  return out;
}

export function pointOn(bend, s, offset = 0) {
  const { pts } = bend, c = Math.max(0, Math.min(pts.length - 1.001, s)), i = Math.floor(c), t = c - i;
  const a = pts[i], b = pts[i + 1], h0 = heading(pts, i), h = h0 + angle(heading(pts, i + 1) - h0) * t;
  return { x: a.x + (b.x - a.x) * t + Math.sin(h) * offset, y: a.y + (b.y - a.y) * t - Math.cos(h) * offset, h };
}

const side = (a, b, p) => (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x);
const edge = (bend, bank) => bend.pts.map((_, s) => pointOn(bend, s, bank));
export function sees(bend, wall, eyeS, eyeOffset, carS, carOffset) {
  const eye = pointOn(bend, eyeS, eyeOffset), car = pointOn(bend, carS, carOffset);
  for (let s = Math.max(1, Math.ceil(eyeS)); s <= carS && s < wall.length; s++) {
    const a = wall[s - 1], b = wall[s];
    if (side(eye, car, a) * side(eye, car, b) < 0 && side(a, b, eye) * side(a, b, car) < 0) return false;
  }
  return true;
}

// Two cars that would meet at m: how far apart are they when they first see each other?
function firstSight(bend, wall, m) {
  for (let d = FAR; d > 4; d -= 0.5) if (sees(bend, wall, m - d / 2, LANE + EYE, m + d / 2, LANE - 0.8)) return d;
  return 4;
}

// The bank beside the road is put where the shortest first sight equals the estimated view.
export function meeting(bend, view) {
  const shortest = (bank) => {
    const wall = edge(bend, bank);
    let best = { d: Infinity, m: bend.at };
    for (let m = bend.at - 50; m <= bend.at + 50; m += 2) {
      const d = firstSight(bend, wall, m);
      if (d < best.d) best = { d, m };
    }
    return best;
  };
  let low = 3, high = 16;
  for (let k = 0; k < 9; k++) {
    const middle = (low + high) / 2;
    if (shortest(middle).d < view) low = middle; else high = middle;
  }
  const { m, d } = shortest(high);
  return { bank: high, m, view: d };
}
