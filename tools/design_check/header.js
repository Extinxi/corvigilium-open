// The row of models at the top stands still under the mouse, also in a narrow window and with a very long name. node tools/design_check/header.js OUTFOLDER WIDTH
const width = +process.argv[3] || 830;
require('./page.js')(async t => { const { p } = t, at = '#models [data-m=other]';
  await t.go(`header ${width}`, async () => {
    await p.evaluate(() => { const L = (id, logo) => ({ id: 'ollama:' + id, name: id, logo, where: 'local', ready: true, size_gb: 6, fits: true, note: '', tools: true, best: '' }), M = { chosen: 'ollama:gemma4:12b', problems: [], models: [L('gemma4:12b', 'gemma'), L('gpt-oss:20b', 'openai'), L('example.com/somebody/A-Very-Long-Model-Name-8B-Instruct-GGUF:Q4_K_M', 'other'), L('qwen3.5:9b', 'qwen')] }, real = pywebview.api;
      window.pywebview = { api: new Proxy({}, { get: (_, n) => n === 'models' ? async () => ({ ok: true, data: M }) : real[n] }) }; dispatchEvent(new Event('focus')); });
    await p.waitForSelector(at); const b = await p.locator(at).boundingBox();
    await p.evaluate(at => { window.SEEN = []; new MutationObserver(() => SEEN.push(Math.round(document.querySelector(at).getBoundingClientRect().x))).observe(document.querySelector('#stay'), { childList: true, subtree: true }); }, at);
    for (let k = 0; k < 10; k++) await p.mouse.move(b.x + 18 + k % 3, b.y + 18);
    t.same([...new Set(await p.evaluate(() => SEEN))], [Math.round(b.x)]);
    await p.mouse.click(b.x + 18, b.y + 18); t.same(await p.evaluate(() => document.querySelector('#pick').hidden), false); await t.shot('header' + width);
  });
}, { width });
