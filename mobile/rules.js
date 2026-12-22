// Pure logic: no map, no GPS, no page. Tested by test/rules.test.mjs.

export function checkTable(table) {
  const rows = [...(table.rows ?? [])].sort((a, b) => a.speed_kmph - b.speed_kmph);
  // Low-speed rows may have a stopping distance only.
  const osdRows = rows.filter((r) => r.osd_m != null);
  const rises = (list, key) => list.length >= 2 && list.every((r, i) => Number.isFinite(r[key]) &&
    r[key] > (i ? list[i - 1][key] : 0));
  if (!rises(rows, "speed_kmph") || !rises(rows, "ssd_m") || !rises(osdRows, "osd_m")) {
    throw new Error("irc_table.json needs at least two rows, with SSD and OSD rising with speed");
  }
  return { ...table, rows, osdRows };
}

// Linear between rows. Above the last row the last slope continues, so a faster
// driver never gets an easier limit. Below the first row the caller decides.
function lookup(rows, speed, key) {
  let i = rows.findIndex((r) => speed <= r.speed_kmph);
  if (i === -1) i = rows.length - 1;
  if (i === 0) i = 1;
  const [a, b] = [rows[i - 1], rows[i]];
  return a[key] + ((speed - a.speed_kmph) * (b[key] - a[key])) / (b.speed_kmph - a.speed_kmph);
}
// Below the first row: a straight line to 0 m at 0 km/h, as in engine/classify.py.
export function ssd(table, speed) {
  const first = table.rows[0];
  if (speed < first.speed_kmph) return (first.ssd_m * speed) / first.speed_kmph;
  return lookup(table.rows, speed, "ssd_m");
}
// Below the first overtaking row that row applies, so slow driving never relaxes it.
export function osd(table, speed) {
  return lookup(table.osdRows, Math.max(speed, table.osdRows[0].speed_kmph), "osd_m");
}

// The team's shared status rule.
export function statusAt(table, availableM, speed) {
  if (availableM < ssd(table, speed)) return "ssd_deficit";
  if (availableM < osd(table, speed)) return "no_overtaking";
  return "overtake_ok";
}

// Highest speed, in steps of 5 km/h, whose SSD fits. Same answer as engine/classify.py.
export function advisorySpeed(table, availableM) {
  let speed = Math.floor(table.rows[table.rows.length - 1].speed_kmph / 5) * 5;
  while (speed > 5 && ssd(table, speed) > availableM + 1e-9) speed -= 5;
  return speed;
}

const EARTH_M = 6371000;
const rad = (d) => (d * Math.PI) / 180;
export function distanceM(a, b) {
  const x = rad(b.lon - a.lon) * Math.cos(rad((a.lat + b.lat) / 2));
  return EARTH_M * Math.hypot(x, rad(b.lat - a.lat));
}

export function loadSegments(geojson) {
  const segments = geojson.features.map((f) => {
    const line = f.geometry.coordinates.map(([lon, lat]) => ({ lat, lon }));
    const along = [0];
    for (let i = 1; i < line.length; i++) along.push(along[i - 1] + distanceM(line[i - 1], line[i]));
    return { ...f.properties, line, along };
  });
  if (!segments.length) throw new Error("The segments file is empty");
  const bad = segments.find((s) => ![s.available_sd_m, s.chainage_start_m, s.chainage_end_m].every(Number.isFinite));
  if (bad) throw new Error(`Segment ${bad.seg_id} has no available_sd_m or chainage`);
  return segments.sort((a, b) => a.chainage_start_m - b.chainage_start_m);
}

function snapToSegment(seg, p) {
  const kx = EARTH_M * rad(1) * Math.cos(rad(p.lat));
  const ky = EARTH_M * rad(1);
  let best = { offM: Infinity };
  for (let i = 1; i < seg.line.length; i++) {
    const [a, b] = [seg.line[i - 1], seg.line[i]];
    const ax = (a.lon - p.lon) * kx, ay = (a.lat - p.lat) * ky;
    const dx = (b.lon - a.lon) * kx, dy = (b.lat - a.lat) * ky;
    const len2 = dx * dx + dy * dy;
    const t = len2 ? Math.min(1, Math.max(0, -(ax * dx + ay * dy) / len2)) : 0;
    const offM = Math.hypot(ax + t * dx, ay + t * dy);
    if (offM < best.offM) {
      best = { offM, m: seg.along[i - 1] + t * (seg.along[i] - seg.along[i - 1]) };
    }
  }
  const total = seg.along[seg.along.length - 1] || 1;
  const chainage = seg.chainage_start_m + (best.m / total) * (seg.chainage_end_m - seg.chainage_start_m);
  return { offM: best.offM, chainage };
}

// Nearest segment. On a hairpin the other leg can be a few metres away, so a
// segment the vehicle could not have reached yet is made to look 25 m further.
export function locate(segments, p, last = null, reachM = 0) {
  let best = null;
  segments.forEach((seg, index) => {
    const hit = snapToSegment(seg, p);
    const jumped = last !== null && Math.abs(hit.chainage - last) > reachM;
    const score = hit.offM + (jumped ? 25 : 0);
    if (!best || score < best.score) best = { index, score, ...hit };
  });
  return best;
}

export function pointAt(segments, chainage) {
  const seg = segments.find((s) => chainage <= s.chainage_end_m) ?? segments[segments.length - 1];
  const share = Math.min(1, Math.max(0, (chainage - seg.chainage_start_m) / (seg.chainage_end_m - seg.chainage_start_m)));
  const target = share * seg.along[seg.along.length - 1];
  let i = seg.along.findIndex((m) => m >= target);
  if (i < 1) i = 1;
  const span = seg.along[i] - seg.along[i - 1];
  const t = span ? (target - seg.along[i - 1]) / span : 0;
  const [a, b] = [seg.line[i - 1], seg.line[i]];
  return { lat: a.lat + t * (b.lat - a.lat), lon: a.lon + t * (b.lon - a.lon) };
}

// The next red segment in the direction of travel and the metres to it, or null
// if a green stretch comes first. Direction 0: the nearer of the two sides.
export function nextRed(table, segments, index, chainage, speed, direction) {
  if (direction === 0) {
    const both = [1, -1].map((d) => nextRed(table, segments, index, chainage, speed, d)).filter(Boolean);
    return both.sort((a, b) => a.metres - b.metres)[0] ?? null;
  }
  for (let i = index + direction; segments[i]; i += direction) {
    const status = statusAt(table, segments[i].available_sd_m, speed);
    if (status === "overtake_ok") return null;
    if (status === "ssd_deficit") {
      const edge = direction > 0 ? segments[i].chainage_start_m : segments[i].chainage_end_m;
      return { segment: segments[i], metres: Math.abs(edge - chainage) };
    }
  }
  return null;
}

// Metres until the next overtake_ok stretch in the direction of travel
// (1 = rising chainage, -1 = falling, 0 = not known yet: the longer of the two).
export function noOvertakingFor(table, segments, index, chainage, speed, direction) {
  if (direction === 0) {
    const both = [1, -1].map((d) => noOvertakingFor(table, segments, index, chainage, speed, d));
    return both[0].metres >= both[1].metres ? both[0] : both[1];
  }
  let i = index;
  while (segments[i + direction] && statusAt(table, segments[i + direction].available_sd_m, speed) !== "overtake_ok") {
    i += direction;
  }
  const edge = direction > 0 ? segments[i].chainage_end_m : segments[i].chainage_start_m;
  return { metres: Math.abs(edge - chainage), toRouteEnd: !segments[i + direction] };
}
