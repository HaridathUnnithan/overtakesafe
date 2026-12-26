// The page's shared motion: one set of curves, one way to enter, one way to count.
//   tween(ms, step)      runs step(0..1); returns { stop, finish }
//   once(el, run)        calls run the first time el is well inside the window
//   whileSeen(el, run)   calls run(true/false) as el enters and leaves
//   [data-rise]          fades up once when seen; --i sets its place in a stagger
//   .seg                 a group of buttons with one sliding pill behind the pressed one
// With "reduce motion" on, tweens jump to the end and nothing is hidden before it is seen.
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
export const still = () => reduced.matches;

export const out = (t) => 1 - (1 - t) ** 3;
export const inOut = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);
export const clamp = (x, low = 0, high = 1) => Math.max(low, Math.min(high, x));

export function tween(ms, step, { ease = out, delay = 0, done } = {}) {
  let frame, over = false;
  const finish = () => { if (over) return; over = true; cancelAnimationFrame(frame); step(1); done?.(); };
  const stop = () => { over = true; cancelAnimationFrame(frame); };
  if (still() || document.hidden) { finish(); return { stop, finish }; }
  const t0 = performance.now() + delay;
  const tick = (now) => {
    if (over) return;
    const t = (now - t0) / ms;
    if (t >= 1) return finish();
    if (t >= 0) step(ease(t));
    frame = requestAnimationFrame(tick);
  };
  frame = requestAnimationFrame(tick);
  return { stop, finish };
}

export function once(el, run, options = { threshold: 0.25 }) {
  const watcher = new IntersectionObserver((seen) => {
    if (seen.some((s) => s.isIntersecting)) { watcher.disconnect(); run(); }
  }, options);
  watcher.observe(el);
}

export function whileSeen(el, run, options = {}) {
  new IntersectionObserver((seen) => run(seen[seen.length - 1].isIntersecting), options).observe(el);
}

export function risers(root = document) {
  const watcher = new IntersectionObserver((seen) => {
    for (const s of seen) if (s.isIntersecting) { s.target.classList.add("in"); watcher.unobserve(s.target); }
  }, { rootMargin: "0px 0px -12% 0px" });
  for (const el of root.querySelectorAll("[data-rise]")) watcher.observe(el);
}

export function pills() {
  for (const seg of document.querySelectorAll(".seg")) {
    const place = () => {
      const on = seg.querySelector("[aria-pressed=true]");
      seg.classList.toggle("none", !on);
      if (!on) return;
      seg.style.setProperty("--x", `${on.offsetLeft}px`);
      seg.style.setProperty("--w", `${on.offsetWidth}px`);
    };
    new MutationObserver(place).observe(seg, { subtree: true, childList: true, attributes: true, attributeFilter: ["aria-pressed"] });
    new ResizeObserver(place).observe(seg);
    place();
  }
}
