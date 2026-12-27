// Resting the mouse on a maker opens its versions, the way down to the list keeps it open, and each version can be chosen. node tools/design_check/models.js OUTFOLDER
require('./page.js')(async t => { const { p } = t, open = () => p.evaluate(() => !document.querySelector('#pick').hidden);
  await t.go('versions', async () => {
    await p.evaluate(() => { const L = (id, logo) => ({ id: 'ollama:' + id, name: id, logo, where: 'local', ready: true, size_gb: 6, fits: true, note: '', tools: true, best: '' }), C = (n, f, v) => ({ id: 'claude:' + n, name: n, label: v === 'Newest' ? f : `${f} ${v}`, family: f, version: v, logo: 'claude', where: 'cloud', ready: true, best: '' });
      const M = window.M = { chosen: 'ollama:qwen3.5:9b', problems: [], models: [L('qwen3:8b', 'qwen'), L('qwen3.5:9b', 'qwen'), L('gemma4:12b', 'gemma'), C('opus', 'Opus', 'Newest'), C('claude-opus-5-6', 'Opus', '5.6'), C('claude-opus-5-5', 'Opus', '5.5'), C('sonnet', 'Sonnet', 'Newest'), C('claude-sonnet-5-5', 'Sonnet', '5.5'), C('haiku', 'Haiku', 'Newest')] }, real = window.pywebview?.api ?? {};
      window.pywebview = { api: new Proxy({}, { get: (_, n) => n === 'models' ? async () => ({ ok: true, data: M }) : n === 'choose_model' ? async id => { M.chosen = id; return { ok: true, data: null }; } : real[n] ?? (async () => ({ ok: true, data: null })) }) }; dispatchEvent(new Event('focus')); });
    await p.waitForSelector('#models [data-m=claude]'); const at = async s => { const b = await p.locator(s).boundingBox(); return [b.x + b.width / 2, b.y + b.height / 2]; };
    await p.mouse.move(...await at('#models [data-m=claude]')); await p.waitForTimeout(400); t.same(await open(), true); await t.shot('models-claude');
    t.same(await p.evaluate(() => [...document.querySelectorAll('#pick .fam')].map(f => [...f.querySelectorAll('button')].map(b => b.textContent).join(' '))), ['Newest 5.6 5.5', 'Newest 5.5', 'Newest']);
    const to = '#pick [data-pick="claude:claude-opus-5-5"]'; await p.mouse.move(...await at(to), { steps: 12 }); await p.waitForTimeout(700); t.same(await open(), true);
    await p.mouse.click(...await at(to)); await p.waitForTimeout(200); t.same(await p.evaluate(() => [M.chosen, document.querySelector('#pick').hidden, document.querySelector('#stay b').textContent]), ['claude:claude-opus-5-5', true, 'Opus 5.5']);
    await p.mouse.move(...await at('#models [data-m=qwen]')); await p.waitForTimeout(400); t.same(await p.evaluate(() => document.querySelectorAll('#pick [data-pick]').length), 2);
    await p.mouse.click(...await at('#models [data-m=qwen]')); t.same(await open(), true); await t.shot('models-qwen');
    await p.mouse.move(300, 500); await p.waitForTimeout(800); t.same(await open(), false);
  });
});
