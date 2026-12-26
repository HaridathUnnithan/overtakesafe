// Run: node --test site/test/bend.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { loadSegments } from "../../mobile/rules.js";
import { bendAt, meeting, pointOn, sees, LANE, EYE } from "../bend.js";

const SPOTS = { NH744: [5570, 19670, 1570, 3570], NH183: [19180, 30980, 20880, 23880] };
for (const [road, list] of Object.entries(SPOTS)) {
  const segments = loadSegments(JSON.parse(readFileSync(new URL(`../../results/${road}_segments.geojson`, import.meta.url))));
  for (const start of list) test(`${road} ${start}: the car comes into view at the estimated distance`, () => {
    const segment = segments.find((s) => s.chainage_start_m === start), view = segment.available_sd_m;
    const bend = bendAt(segments, segment), { bank, m } = meeting(bend, view);
    assert.ok(bank > 4.5 && bank < 8, `bank ${bank} m from the centre line`);
    const wall = bend.pts.map((_, s) => pointOn(bend, s, bank));
    const seen = (gap, offset = LANE + EYE) => sees(bend, wall, m - gap / 2, offset, m + gap / 2, LANE - 0.8);
    assert.ok(seen(view - 0.5));
    for (let gap = view + 1; gap < 110; gap += 0.5) assert.ok(!seen(gap), `already in view at ${gap} m`);
    // From the driver's own lane, before pulling out, at every speed on the slider.
    for (const v of [40, 50, 60, 70, 80]) for (let t = 0; t < 0.9; t += 0.1) {
      const gap = view + (2 * v / 3.6) * (4.2 - t);
      if (seen(gap, EYE - LANE)) console.log(road, start, "glimpse", v, gap);
    }
  });
}
