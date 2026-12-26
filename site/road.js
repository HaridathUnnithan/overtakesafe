// The road as every section draws it: the same data, colours and car.
import * as R from "../mobile/rules.js";
import { clamp } from "./motion.js";

export const TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
export const STATUS = {
  ssd_deficit: { rgb: [239, 59, 54], label: "can’t stop in time" },
  no_overtaking: { rgb: [245, 158, 11], label: "no overtaking" },
  overtake_ok: { rgb: [22, 163, 74], label: "overtaking OK" },
};
export const FALSE_ALARM = { NH744: 17670 }; // report/worst_ten_check.csv: open ground beside the bend
export const CAR = `<svg class="car" viewBox="0 0 24 44" width="24" height="44" aria-hidden="true">
  <rect x="1.5" y="1.5" width="21" height="41" rx="8" fill="#2f74ff" stroke="#fff" stroke-width="2.5"/>
  <path d="M5.5 15Q12 10.5 18.5 15L17 20.5H7Z" fill="#0b1118"/><path d="M7 33H17L18 37Q12 39.5 6 37Z" fill="#0b1118"/>
  <path d="M5 5.5h3.5M15.5 5.5H19" stroke="#fff" stroke-width="2.5" stroke-linecap="round"/></svg>`;

export const middle = (s) => (s.chainage_start_m + s.chainage_end_m) / 2;
export const km = (m) => `km ${(m / 1000).toFixed(1)}`;
export const post = (m) => `Km ${Math.floor(m / 1000)}+${String(m % 1000).padStart(3, "0")}`;
export const startOf = (road) => road.segments[0].chainage_start_m;
export const endOf = (road) => road.segments[road.segments.length - 1].chainage_end_m;
export const segmentAt = (road, m) => road.segments.find((s) => m <= s.chainage_end_m) ?? road.segments[road.segments.length - 1];

// Degrees clockwise from north, looking `reach` metres either side.
export function headingAt(road, m, reach = 15) {
  const a = R.pointAt(road.segments, clamp(m - reach, startOf(road), endOf(road))), b = R.pointAt(road.segments, clamp(m + reach, startOf(road), endOf(road)));
  return (Math.atan2((b.lon - a.lon) * Math.cos((a.lat * Math.PI) / 180), b.lat - a.lat) * 180) / Math.PI;
}

// Same rule as worst_spots() in dashboard/routes.py: the shortest views, one per 300 m.
export function shortest(road, count = 10) {
  const picked = [];
  for (const s of [...road.segments].sort((a, b) => a.available_sd_m - b.available_sd_m || a.chainage_start_m - b.chainage_start_m)) {
    if (picked.every((p) => Math.abs(p.chainage_start_m - s.chainage_start_m) >= 300)) picked.push(s);
    if (picked.length === count) break;
  }
  return picked;
}
export const falseAlarm = (road, s) => s.chainage_start_m === FALSE_ALARM[road.id];

export function baseMap(el, options = {}) {
  const map = L.map(el, { zoomControl: false, scrollWheelZoom: false, dragging: false, touchZoom: false, doubleClickZoom: false,
    boxZoom: false, keyboard: false, zoomSnap: 0, zoomAnimation: false, attributionControl: false, ...options });
  L.tileLayer(TILES, { maxZoom: 19 }).addTo(map);
  return map;
}

const all = new Set();
export const redraw = () => all.forEach((d) => d.draw());

// One canvas over a Leaflet map. Segments carry their own colour (s.paint) and weight (s.tall, 1 for red),
// so a speed change is drawn by changing those and calling redraw().
export class RoadDrawing {
  constructor(map, { width = 6, casing = "#05090d", cased = 7 } = {}) {
    Object.assign(this, { map, width, casing, cased, upto: Infinity, only: null, hot: null, trail: null, live: true });
    this.canvas = L.DomUtil.create("canvas", "", map.getPane("overlayPane"));
    this.canvas.style.pointerEvents = "none";
    map.on("move zoom viewreset resize", () => this.draw());
    all.add(this);
  }

  setRoad(road) {
    this.road = road;
    this.world = road.segments.map((s, i) => {
      const line = s.line.map((p) => L.CRS.EPSG3857.latLngToPoint(L.latLng(p.lat, p.lon), 0));
      const next = road.segments[i + 1]?.line[1];
      if (next) line.push(L.CRS.EPSG3857.latLngToPoint(L.latLng(next.lat, next.lon), 0)); // a small overlap hides the joints
      return line;
    });
    this.draw();
  }

  place() {
    const o = this.map.getPixelOrigin(), pane = this.map.layerPointToContainerPoint([0, 0]);
    return { k: 2 ** this.map.getZoom(), dx: pane.x - o.x, dy: pane.y - o.y };
  }

  draw() {
    if (!this.road || !this.live || !this.map._loaded) return;
    const { x: w, y: h } = this.map.getSize(), dpr = Math.min(2, devicePixelRatio || 1), c = this.canvas, g = c.getContext("2d");
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
      c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); c.style.width = `${w}px`; c.style.height = `${h}px`;
    }
    L.DomUtil.setPosition(c, this.map.containerPointToLayerPoint([0, 0]));
    const { k, dx, dy } = this.place();
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    g.lineJoin = "round";
    const trace = (line) => { g.moveTo(line[0].x * k + dx, line[0].y * k + dy); for (let i = 1; i < line.length; i++) g.lineTo(line[i].x * k + dx, line[i].y * k + dy); };
    const segs = this.road.segments, near = this.world.map((line) => {
      const x = line[0].x * k + dx, y = line[0].y * k + dy;
      return x > -400 && x < w + 400 && y > -400 && y < h + 400;
    });
    const drawn = (i) => near[i] && segs[i].chainage_start_m <= this.upto;
    const stroke = (test, width, color) => {
      g.beginPath(); segs.forEach((_, i) => { if (test(i)) trace(this.world[i]); });
      g.lineWidth = width; g.strokeStyle = color; g.stroke();
    };
    g.lineCap = "round";
    if (this.upto < Infinity) stroke((i) => near[i] && !drawn(i), 2, "rgba(150,170,190,.35)");
    stroke(drawn, this.width + this.cased, this.casing);
    // Amber first, red over it and a little wider, so colour is not the only sign.
    g.lineCap = "butt";
    for (const red of [false, true]) segs.forEach((s, i) => {
      if (!drawn(i) || s.tall > 0.5 !== red) return;
      g.globalAlpha = this.only && s.now !== this.only ? 0.16 : 1;
      g.beginPath(); trace(this.world[i]);
      g.lineWidth = this.width * (1 + 0.45 * s.tall); g.strokeStyle = s.paint; g.stroke();
    });
    g.globalAlpha = 1;
    g.lineCap = "round";
    if (this.hot) {
      const i = segs.indexOf(this.hot);
      stroke((n) => n === i, this.width * 1.45 + 7, "#fff");
      g.beginPath(); trace(this.world[i]); g.lineWidth = this.width * 1.45; g.strokeStyle = this.hot.paint; g.stroke();
    }
    if (this.trail) { // the last stretch driven, fading out behind the car
      const { from, to } = this.trail, n = 14;
      for (let j = 0; j < n; j++) {
        const a = this.point(from + ((to - from) * j) / n), b = this.point(from + ((to - from) * (j + 1)) / n);
        g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y);
        g.globalAlpha = (0.85 * (j + 1)) / n; g.lineWidth = this.width * 0.45; g.strokeStyle = "#fff"; g.stroke();
      }
      g.globalAlpha = 1;
    }
  }

  // Where a chainage is on the map, in pixels.
  point(m) {
    const p = R.pointAt(this.road.segments, m), q = L.CRS.EPSG3857.latLngToPoint(L.latLng(p.lat, p.lon), 0), { k, dx, dy } = this.place();
    return { x: q.x * k + dx, y: q.y * k + dy };
  }

  // The chainage under a point of the map, or null if the road is more than `reach` pixels away.
  hit({ x, y }, reach = 18) {
    const { k, dx, dy } = this.place();
    let best = null, off = reach;
    this.world.forEach((line, i) => {
      const s = this.road.segments[i], last = s.line.length - 1;
      for (let j = 0; j <= last; j++) {
        const d = Math.hypot(line[j].x * k + dx - x, line[j].y * k + dy - y);
        if (d < off) { off = d; best = s.chainage_start_m + (clamp(j, 0.5, last - 0.5) / last) * (s.chainage_end_m - s.chainage_start_m); }
      }
    });
    return best;
  }
}
