// Things every picture shares: small helpers and where you are.
const T = THREE, TAU = Math.PI * 2, still = matchMedia('(prefers-reduced-motion:reduce)');
const seeded = s => () => (s = (s * 16807) % 2147483647) / 2147483647;
const ease = (dt, k) => still.matches ? 1 : 1 - Math.exp(-dt * k);
const turn = (from, to) => Math.atan2(Math.sin(to - from), Math.cos(to - from));
const LOOK = { sel: null, t: 0, mo: 1, ptr: new T.Vector2(9, 9), wake: new T.Vector2(9, 9), push: new T.Vector2(), phone: false };
// The pointer brushes dots along the way it moves. `wake` is where, a little behind it, and `push` how hard: nothing when it stands still.
const brush = (() => { const was = new T.Vector2(9, 9), d = new T.Vector2(); return dt => {
  const { ptr, wake, push } = LOOK; if (dt <= 0) return; if (was.x > 1.5 || !LOOK.mo) { was.copy(ptr); wake.copy(ptr); push.set(0, 0); return; }
  d.subVectors(ptr, was).divideScalar(dt * 1.6); was.copy(ptr); if (d.length() > 1) d.setLength(1); push.lerp(d, ease(dt, d.length() > push.length() ? 14 : 2.2)); if (push.length() < .002) push.set(0, 0); wake.lerp(ptr, ease(dt, 9));
}; })();
