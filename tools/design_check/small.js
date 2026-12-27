// The small window (Ctrl+Alt+C) in a browser without a window, with pretend answers: node tools/design_check/small.js OUTFOLDER
const { chromium } = require(process.env.PW || 'playwright-core'), path = require('path'), { pathToFileURL } = require('url'), fs = require('fs');
(async () => {
  const out = path.resolve(process.argv[2] || '.'); fs.mkdirSync(out, { recursive: true });
  const b = await chromium.launch(), p = await (await b.newContext({ viewport: { width: 560, height: 300 } })).newPage(); let bad = 0;
  p.on('pageerror', e => { bad++; console.log('ERR', e.message); });
  await p.addInitScript(() => {
    window.did = []; window.next = [];
    window.pywebview = { api: new Proxy({}, { get: (_, name) => async (...a) => { did.push([name, ...a]); const r = name === 'hear' ? await next.shift() : name === 'answer' ? { ok: true, data: a[1] ? 'Deleted it' : 'Left as it was' } : name === 'front' ? { ok: true, data: 'Notepad' } : { ok: true, data: null }; return r; } }) };
  });
  await p.goto(pathToFileURL(path.resolve(__dirname, '../../ui/page/small.html')).href);
  const same = (a, c) => { if (JSON.stringify(a) !== JSON.stringify(c)) throw new Error(`${JSON.stringify(a)} is not ${JSON.stringify(c)}`); };
  const say = async (text, r) => { await p.evaluate(r => { did.length = 0; next.push(r); }, r); await p.fill('#q', text); await p.keyboard.press('Enter'); await p.waitForTimeout(80); };
  const names = () => p.$$eval('#row button', L => L.map(x => x.textContent)), answer = () => p.textContent('#answer'), did = () => p.evaluate(() => did);
  const go = async (name, f) => { try { await f(); console.log('ok  ', name); } catch (e) { bad++; console.log('FAIL', name, e.message.slice(0, 300)); } };
  await go('it says what is in front', async () => { await p.evaluate(() => opened()); same(await p.textContent('#front'), 'Notepad'); });
  for (const [name, yes, says] of [['Yes', true, 'Deleted it'], ['No', false, 'Left as it was']]) await go(`${name} is sent once, for the right question`, async () => {
    await say('delete it', { ok: true, data: { text: 'Delete the file for good?', ask: 7 } }); same(await names(), ['Yes', 'No']); if (yes) await p.screenshot({ path: path.join(out, 'small-ask.png') });
    await p.click(`#row button:text-is("${name}")`); await p.waitForTimeout(60); same((await did()).filter(d => d[0] === 'answer'), [['answer', 7, yes]]); same(await answer(), says); same(await names(), []); });
  await go('what has to be shown opens the big window', async () => { await say('open the calendar', { ok: true, data: { text: 'Here it is', show: { open: 'calendar' } } }); same((await did()).filter(d => d[0] === 'bring'), [['bring', { open: 'calendar' }]]); });
  await go('a choice is said again', async () => { await say('open notes', { ok: true, data: { text: 'Which one?', choices: ['Notepad', 'Notes'], whole: true } }); await p.evaluate(() => next.push({ ok: true, data: { text: 'Opened' } })); await p.click('#row button >> nth=0'); await p.waitForTimeout(60); same((await did()).filter(d => d[0] === 'hear').map(d => d[1]), ['open notes', 'Notepad']); });
  await go('text written while it thinks is kept, and stop works', async () => {
    await p.evaluate(() => { did.length = 0; next.push(new Promise(go => { window.end = go; })); }); await p.fill('#q', 'first'); await p.keyboard.press('Enter'); await p.fill('#q', 'second'); await p.keyboard.press('Enter'); await p.waitForTimeout(50);
    same(await p.inputValue('#q'), 'second'); same(await names(), ['Stop']); await p.click('#row button'); same((await did()).at(-1), ['stop']); await p.evaluate(() => end({ ok: true, data: { text: 'Stopped' } })); await p.waitForTimeout(50); same(await answer(), 'Stopped'); });
  await go('a failure is shown, and the words come back', async () => { await say('hello there', { ok: false, say: "That didn't work" }); same(await answer(), "That didn't work"); same(await p.inputValue('#q'), 'hello there'); });
  await b.close(); process.exit(bad ? 1 : 0);
})();
