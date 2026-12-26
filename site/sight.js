// "What the driver sees": the road ahead, to scale, with the distances a driver needs laid beside it.
import * as R from "../mobile/rules.js";
import { still, tween, once, whileSeen, inOut, clamp } from "./motion.js";
import { km, falseAlarm } from "./road.js";

const $ = (id) => document.getElementById(id);
const box = $("scale");
let now = null; // what is drawn: distances in metres
let goal = null, seen = false, entered = false, moving = null;
const grow = { deck: 0, see: 0, stop: 0, pass: 0, slow: 0 }; // 0 to 1, for the first drawing

document.addEventListener("place", ({ detail }) => {
  const { road, table, segment: s, speed } = detail, see = s.available_sd_m;
  const stop = Math.round(R.ssd(table, speed)), pass = Math.round(R.osd(table, speed)), advisory = R.advisorySpeed(table, see), short = see < stop;
  goal = { see, stop, pass, slow: short ? Math.round(R.ssd(table, advisory)) : 0, full: Math.max(pass, 100) * 1.06, advisory, speed, short };
  $("spotKm").textContent = km(s.chainage_start_m);
  $("spotText").textContent = `The road is in view for about ${see} m. At ${speed} km/h, stopping takes ${stop} m and overtaking needs ${pass} m of clear road.`;
  $("spotNote").textContent = "Drawn to scale. " + (falseAlarm(road, s) ? "Likely a false alarm: the ground beside this bend looks open in Street View. " : "") +
    `Confidence in the data here: ${s.confidence}. Stopping and overtaking distances: IRC:73-2023.`;
  $("signText").textContent = short ? `Slowing to ${advisory} km/h makes the stop fit: it then takes ${goal.slow} m.` : `At ${speed} km/h the stop fits in the view.`;
  const sign = $("sign");
  sign.hidden = !short;
  if (short && sign.firstChild.data !== String(advisory)) {
    sign.firstChild.data = advisory;
    if (seen && !still()) sign.animate([{ transform: "scale(.7)", opacity: 0.2 }, { transform: "none", opacity: 1 }], { duration: 320, easing: "cubic-bezier(.2,.8,.2,1)" });
  }
  moving?.stop();
  const from = now;
  if (!from || !seen || !entered) { now = { ...goal }; draw(); return; }
  moving = tween(520, (t) => {
    now = { ...goal };
    if (t < 1) for (const k of ["see", "stop", "pass", "slow", "full"]) now[k] = from[k] + (goal[k] - from[k]) * t;
    draw();
  });
});

function draw() {
  if (!now) return;
  const W = box.clientWidth, small = W < 700, y = 12, h = small ? 96 : 132, x0 = small ? 46 : 74, row = small ? 46 : 50, bar = small ? 12 : 14;
  const full = now.full, x = (m) => x0 + (Math.min(m, full) / full) * (W - x0 - 8), deck = W * grow.deck, lane = y + h * 0.74;
  const { see, stop, pass, slow } = now, seeX = x(see * grow.see), stopX = x(stop * grow.stop), size = small ? 17 : 21, H = y + h + 26 + row * (now.short ? 4 : 3);
  const labels = [], label = (html) => { labels.push(html); return ""; }; // drawn last, over the guide lines
  const line = (n, m, g, color, text, dash = "") => {
    const yy = y + h + 30 + n * row, end = x(m * g), width = text.length * size * 0.56, inside = end + 16 + width > W;
    return !g ? "" : `<path d="M${end} ${y + h}V${yy + bar / 2}" stroke="${color}" stroke-width="2" ${dash}/>
      <rect x="${x0}" y="${yy - bar / 2}" width="${Math.max(0, end - x0)}" height="${bar}" fill="${color}"/>
      ${label(`<text x="${inside ? end : end + 14}" y="${inside ? yy + bar / 2 + size + 1 : yy + size * 0.36}" text-anchor="${inside ? "end" : "start"}" opacity="${clamp(g * 3 - 2)}">${text}</text>`)}`;
  };
  const auto = (bx, alpha, extra = "") => `<g transform="translate(${bx} ${lane}) scale(${small ? 0.8 : 1.1})" opacity="${alpha}"><rect x="-42" y="-11" width="42" height="22" rx="8" fill="#2f74ff" stroke="#fff" stroke-width="2.5" ${extra}/><path d="M-15-6.5Q-10 0-15 6.5L-21 5V-5Z" fill="#0b1118"/></g>`;
  const n = (v) => Math.round(v);
  box.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="In view ${goal.see} m, to stop ${goal.stop} m, to overtake ${goal.pass} m">
    <defs><pattern id="hatch" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="12" fill="#ef3b36" opacity=".75"/></pattern>
      <clipPath id="deck"><rect x="0" y="${y}" width="${deck}" height="${h}"/></clipPath></defs>
    <g clip-path="url(#deck)">
      <rect y="${y}" width="${W}" height="${h}" fill="#16202a"/>
      ${stopX > seeX && grow.stop ? `<rect x="${seeX}" y="${y}" width="${stopX - seeX}" height="${h}" fill="url(#hatch)" opacity=".55"/>` : ""}
      <path d="M${x0 - 14} ${lane}L${Math.min(seeX, x0 + h * 0.55)} ${y}H${seeX}V${y + h}H${Math.min(seeX, x0 + h * 0.3)}Z" fill="#8da2b5" opacity="${grow.see ? 1 : 0}"/>
      <path d="M0 ${y + 7}H${W}M0 ${y + h - 7}H${W}" stroke="#fff" stroke-width="3" opacity=".7"/>
      <path d="M0 ${y + h / 2}H${W}" stroke="#fff" stroke-width="5" stroke-dasharray="${small ? "20 16" : "34 26"}" opacity=".9"/>
      ${grow.stop ? auto(Math.max(x0, stopX), 0.55, 'stroke-dasharray="4 3"') : ""}
      ${auto(x0, 1)}
    </g>
    ${line(0, see, grow.see, "#5f778d", `In view: ${n(see)} m${goal.see >= goal.full ? " or more" : ""}`)}
    ${line(1, stop, grow.stop, "#dc2626", `To stop: ${n(stop)} m`)}
    ${now.short ? line(2, slow, grow.slow, "#2563eb", `To stop at ${now.advisory} km/h: ${n(slow)} m`) : ""}
    ${line(now.short ? 3 : 2, pass, grow.pass, "#d97706", `To overtake: ${n(pass)} m`)}${labels.join("")}</svg>`;
}

// First sight: the road, then the view, then what the driver needs, one after the other.
once(box, () => {
  const part = (key, ms, delay) => tween(ms, (t) => { grow[key] = t; draw(); }, { ease: inOut, delay });
  part("deck", 650, 0); part("see", 480, 520); part("stop", 620, 950); part("slow", 420, 1500);
  tween(1000, (t) => { grow.pass = t; draw(); }, { ease: inOut, delay: 1750, done: () => { entered = true; } });
}, { threshold: 0.35 });
whileSeen(box, (is) => { seen = is; });
let width = 0;
new ResizeObserver(() => { if (box.clientWidth !== width) { width = box.clientWidth; draw(); } }).observe(box);
