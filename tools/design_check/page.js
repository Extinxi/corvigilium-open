// Opens the real page in a browser without a window, with the real Bridge and project list behind it, and temporary data.
// node tools/design_check/dashboard.js OUTFOLDER   (PW = folder of playwright-core, PLAYWRIGHT_BROWSERS_PATH = its browsers)
const { chromium } = require(process.env.PW || 'playwright-core'), { spawn } = require('child_process'), fs = require('fs'), http = require('http'), os = require('os'), path = require('path');
const ROOT = path.resolve(__dirname, '../..'), TYPES = { html: 'text/html', css: 'text/css', js: 'text/javascript', woff2: 'font/woff2' };
module.exports = async (work, { width = 1280, height = 760, page = 'index.html', server = 'srv.py' } = {}) => {
  const out = path.resolve(process.argv[2] || '.'), data = fs.mkdtempSync(path.join(os.tmpdir(), 'corv-')); fs.mkdirSync(out, { recursive: true });
  const py = spawn(process.env.PY || path.join(ROOT, '.venv/Scripts/python.exe'), [path.join(__dirname, server)], { cwd: ROOT, windowsHide: true, env: { ...process.env, PYTHONIOENCODING: 'utf-8', CORVIGILIUM_DATA: data, ...(server === 'srv.py' ? {} : { CORVIGILIUM_MAIN: fs.mkdtempSync(path.join(os.tmpdir(), 'corv-main-')) }) } }), waiting = new Map(); let n = 0, buf = '';
  const died = new Promise((_, no) => py.on('exit', c => no(new Error(`srv.py ended with ${c}`)))); died.catch(() => {});
  const late = sec => new Promise((_, no) => setTimeout(() => no(new Error(`took over ${sec} s`)), sec * 1000).unref());
  py.stderr.on('data', d => console.log('PY', ('' + d).slice(-600)));
  py.stdout.on('data', d => { buf += d; let i; while ((i = buf.indexOf('\n')) >= 0) { const [k, r] = JSON.parse(buf.slice(0, i)); buf = buf.slice(i + 1); waiting.get(k)?.(r); } });
  const s = http.createServer((q, r) => { const f = path.join(ROOT, 'ui/page', path.posix.normalize(q.url.split('?')[0])); if (!fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'content-type': TYPES[f.split('.').pop()] ?? 'application/octet-stream' }); r.end(fs.readFileSync(f)); }).listen(0, '127.0.0.1');
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] }), p = await (await b.newContext({ viewport: { width, height } })).newPage(); let bad = 0;
  try {
    p.on('pageerror', e => { bad++; console.log('ERR', e.message); }); p.on('console', m => m.type() === 'error' && !/404/.test(m.text()) && console.log('LOG', m.text().slice(0, 300)));
    await p.exposeFunction('py_', (name, args) => new Promise(go => { const i = n++; waiting.set(i, go); py.stdin.write(JSON.stringify([i, name, args]) + '\n'); }));
    await p.addInitScript(() => { window.STAY = 1; window.pywebview = { api: new Proxy({}, { get: (_, name) => (...a) => py_(name, a) }) }; });
    await p.goto(`http://127.0.0.1:${s.address().port}/${page}`); await Promise.race([died, p.waitForFunction(() => window.isReady, null, { timeout: 30000 })]); await p.evaluate(() => { window.STOP = true; }); await p.waitForTimeout(200);
    const t = { p, run: sec => p.evaluate(x => APP.run(x), sec), shot: async name => { await p.waitForTimeout(550); await p.screenshot({ path: path.join(out, name + '.png') }); }, click: q => p.locator(q).first().click({ timeout: 4000 }), text: q => p.locator(q).first().innerText() };
    t.go = async (name, f) => { try { console.log('ok  ', name, await Promise.race([died, late(15), f()]) ?? ''); } catch (e) { bad++; console.log('FAIL', name, e.message.slice(0, 300)); } };
    t.same = (a, b) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${JSON.stringify(a)} is not ${JSON.stringify(b)}`); };
    await work(t); const problems = await p.evaluate(() => typeof problems === 'undefined' ? [] : problems); if (problems.length) { bad++; console.log('problems', problems); }
  } finally { await b.close(); s.close(); py.stdin.end(); py.kill(); }
  process.exit(bad ? 1 : 0);
};
