// Things every picture shares: small helpers and where you are.
const T = THREE, TAU = Math.PI * 2, still = matchMedia('(prefers-reduced-motion:reduce)');
const seeded = s => () => (s = (s * 16807) % 2147483647) / 2147483647;
const ease = (dt, k) => still.matches ? 1 : 1 - Math.exp(-dt * k);
const turn = (from, to) => Math.atan2(Math.sin(to - from), Math.cos(to - from));
const LOOK = { sel: null, t: 0, mo: 1, ptr: new T.Vector2(9, 9), phone: false };
