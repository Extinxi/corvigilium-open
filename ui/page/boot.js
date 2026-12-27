// Asks the app what there is, and only then builds the picture from it. If it can't be drawn here, the plain page takes over.
window.problems = [];
addEventListener('error', e => problems.push(e.message));
addEventListener('unhandledrejection', e => problems.push(String(e.reason)));
async function ask(name, ...args) {
  const r = await pywebview.api[name](...args);
  if (!r.ok) throw new Error(r.say);
  return r.data;
}
const plain = () => location.replace('../index.html');
const script = src => new Promise((good, bad) => { const s = document.createElement('script'); s.src = src; s.onload = good; s.onerror = () => bad(new Error(`${src} didn't load`)); document.body.append(s); });

(async () => {
  if (!window.pywebview?.api?.begin) await new Promise(go => addEventListener('pywebviewready', go, { once: true }));
  try {
    if (!document.createElement('canvas').getContext('webgl2')) throw new Error('No 3D on this PC');
    const [begin, agents] = await Promise.all([ask('begin'), ask('agents')]);
    window.BEGIN = begin;
    fillHub(begin, agents);
    const before = problems.length;
    await script('room.js');
    await script('app.js');
    if (problems.length > before) throw new Error(problems.at(-1));
    await START;
    window.isReady = true;
  } catch (e) {
    problems.push(e.message);
    console.error(e);
    if (!window.STAY) plain();
  }
})();
