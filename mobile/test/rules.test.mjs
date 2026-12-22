// node --test mobile/test/rules.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import * as R from "../rules.js";

// Fixed numbers for the arithmetic below. The shared file is used in the last test.
const ROWS = [[40, 45, 165], [50, 60, 235], [60, 80, 300], [80, 120, 470], [100, 180, 640]]
  .map(([speed_kmph, ssd_m, osd_m]) => ({ speed_kmph, ssd_m, osd_m }));
const T = R.checkTable({ rows: ROWS });
const flat = (sds) => R.loadSegments({ features: sds.map((sd, i) => ({
  geometry: { coordinates: [[77 + i * 0.001, 9], [77 + (i + 1) * 0.001, 9]] },
  properties: { seg_id: `T_${i}`, chainage_start_m: i * 100, chainage_end_m: (i + 1) * 100, available_sd_m: sd },
})) });

test("SSD and OSD: exact on rows, linear between, safe outside", () => {
  assert.equal(R.ssd(T, 80), 120);
  assert.equal(R.osd(T, 80), 470);
  assert.equal(R.ssd(T, 70), 100);
  assert.equal(R.osd(T, 70), 385);
  assert.equal(R.ssd(T, 20), 22.5);
  assert.equal(R.osd(T, 20), 165);
  assert.equal(R.ssd(T, 120), 240);
});

test("status rule uses strict 'less than' at both limits", () => {
  assert.equal(R.statusAt(T, 119, 80), "ssd_deficit");
  assert.equal(R.statusAt(T, 120, 80), "no_overtaking");
  assert.equal(R.statusAt(T, 469, 80), "no_overtaking");
  assert.equal(R.statusAt(T, 470, 80), "overtake_ok");
});

test("the same place changes colour with speed", () => {
  assert.deepEqual([50, 60, 80, 100].map((v) => R.statusAt(T, 250, v)),
    ["overtake_ok", "no_overtaking", "no_overtaking", "no_overtaking"]);
  assert.equal(R.statusAt(T, 90, 80), "ssd_deficit");
  assert.equal(R.statusAt(T, 90, 60), "no_overtaking");
});

test("advisory speed fits and is a multiple of 5, also under 45 m", () => {
  const cases = [[90, 65], [45, 40], [44, 35], [30, 25], [0, 5], [800, 100]];
  for (const [sd, want] of cases) assert.equal(R.advisorySpeed(T, sd), want);
  for (let sd = 10; sd < 180; sd++) assert.ok(R.ssd(T, R.advisorySpeed(T, sd)) <= sd);
});

test("obeying the advisory speed always clears the red", () => {
  for (let sd = 10; sd < 180; sd++) assert.notEqual(R.statusAt(T, sd, R.advisorySpeed(T, sd)), "ssd_deficit");
});

test("low-speed rows without an overtaking distance work", () => {
  const t = R.checkTable({ rows: [{ speed_kmph: 20, ssd_m: 20 }, { speed_kmph: 30, ssd_m: 30, osd_m: null }, ...ROWS] });
  assert.equal(R.advisorySpeed(t, 30), 30);
  assert.equal(R.ssd(t, 25), 25);
  assert.equal(R.osd(t, 25), 165);
  assert.equal(R.statusAt(t, 100, 25), "no_overtaking");
  assert.equal(R.osd(t, 70), 385);
});

test("a bad table is refused", () => {
  assert.throws(() => R.checkTable({ rows: [] }));
  assert.throws(() => R.checkTable({ rows: [{ speed_kmph: 40, ssd_m: 45, osd_m: 165 }, { speed_kmph: 50, ssd_m: 40, osd_m: 235 }] }));
});

test("no-overtaking distance spans amber and red, both ways", () => {
  const s = flat([800, 200, 90, 200, 800]);
  assert.deepEqual(R.noOvertakingFor(T, s, 1, 130, 80, 1), { metres: 270, toRouteEnd: false });
  assert.deepEqual(R.noOvertakingFor(T, s, 1, 130, 80, -1), { metres: 30, toRouteEnd: false });
  assert.equal(R.noOvertakingFor(T, s, 1, 130, 80, 0).metres, 270);
  assert.equal(R.noOvertakingFor(T, flat([800, 200]), 1, 150, 80, 1).toRouteEnd, true);
});

test("next red: found through amber, both ways, but not beyond a green", () => {
  const s = flat([90, 200, 200, 90, 800, 90]);
  assert.deepEqual([R.nextRed(T, s, 1, 130, 80, 1)].map((r) => [r.metres, r.segment.seg_id])[0], [170, "T_3"]);
  assert.equal(R.nextRed(T, s, 1, 130, 80, -1).metres, 30);
  assert.equal(R.nextRed(T, s, 1, 130, 80, 0).metres, 30);
  assert.equal(R.nextRed(T, s, 3, 350, 80, 1), null);
  assert.equal(R.nextRed(T, flat([200, 200]), 0, 50, 80, 1), null);
});

test("on a hairpin, stays on the leg the vehicle is on", () => {
  const leg = (id, start, lat, west) => ({
    geometry: { coordinates: west ? [[77.001, lat], [77, lat]] : [[77, lat], [77.001, lat]] },
    properties: { seg_id: id, chainage_start_m: start, chainage_end_m: start + 100, available_sd_m: 100 },
  });
  const s = R.loadSegments({ features: [leg("up", 0, 9, false), leg("back", 500, 9.0002, true)] });
  const nearerBack = { lat: 9.00012, lon: 77.0005 };
  assert.equal(R.locate(s, nearerBack).index, 1);
  assert.equal(R.locate(s, nearerBack, 40, 100).index, 0);
});

test("pointAt and locate agree", () => {
  const s = flat([800, 200, 90]);
  for (const c of [0, 55, 100, 250, 300]) {
    const hit = R.locate(s, R.pointAt(s, c));
    assert.ok(Math.abs(hit.chainage - c) < 0.5 && hit.offM < 0.5);
  }
});

// The engine and this page must agree on every segment of every route.
const root = new URL("../../", import.meta.url);
const readJson = (path) => JSON.parse(readFileSync(new URL(path, root)));
const table = R.checkTable(readJson("engine/irc_table.json"));
for (const folder of ["results", "sample_results"]) {
  for (const name of readdirSync(new URL(folder, root)).filter((n) => n.endsWith("_segments.geojson"))) {
    test(`${folder}/${name}: same status and advisory speed as the file`, () => {
      for (const s of R.loadSegments(readJson(`${folder}/${name}`))) {
        assert.equal(R.statusAt(table, s.available_sd_m, s.design_speed_kmph), s.status, s.seg_id);
        if (s.status === "ssd_deficit") assert.equal(R.advisorySpeed(table, s.available_sd_m), s.advisory_speed_kmph, s.seg_id);
      }
    });
  }
}
