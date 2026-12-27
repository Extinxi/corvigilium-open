// The page with the invented example behind it: node tools/design_check/example.js OUTFOLDER   (see page.js for what it needs)
process.env.CORVIGILIUM_MAIN ||= require('path').resolve(__dirname, '../../example');
require('./page.js')(async ({ p, go, run, shot, same }) => {
  await go('the dashboard', async () => { await run(3); same(await p.locator('#note').isVisible(), true); await shot('1-dashboard'); });
  await go('the universe', async () => { await p.evaluate(() => APP.space(true)); await p.waitForFunction(() => document.querySelectorAll('#stars [data-star]').length > 0 || (APP.run(.5), false), null, { timeout: 12000, polling: 300 }); await run(9); await p.mouse.move(5, 500); await run(3); await shot('2-universe'); });
});
