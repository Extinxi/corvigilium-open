// The code window. Everything on it is made as nodes with text in them, so nothing in a file, a commit or an issue can become part of the page.
const $ = id => document.getElementById(id), P = Parts;
const el = (tag, more = {}, ...inside) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(more)) if (k.startsWith('on')) e[k] = v; else if (k === 'class') e.className = v; else if (v === true) e.setAttribute(k, ''); else if (v !== false && v != null) e.setAttribute(k, v); e.append(...inside.flat().filter(x => x != null && x !== false)); return e; };
const btn = (text, work, more = {}) => el('button', { type: 'button', onclick: work, ...more }, text);
async function ask(name, ...args) { const r = await pywebview.api[name](...args); if (!r.ok) throw new Error(r.say); return r.data; }
let fades; const tell = (text, bad = false) => { clearTimeout(fades); if (text && !/ing(?: |$)/.test(text.split(' ')[0] + ' ')) fades = setTimeout(() => tell(''), bad ? 15000 : 6000); $('state').textContent = text; $('state').className = bad ? 'bad' : ''; };
const does = work => async (...a) => { try { return await work(...a); } catch (e) { tell(e.message, true); } };
const ICON = { files: 'M4 6h6l2 2h8v10H4z', search: 'M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13M15.5 15.5 20 20', git: 'M7 4v16M7 14c8 0 10-3 10-6M7 4h.01M17 6h.01M7 20h.01', github: 'M8 5H5v14h3M16 5h3v14h-3M9 12h6', agent: 'M5 19 19 5M14 5h5v5M5 13v6h6' };
const NAMES = { files: 'Files', search: 'Search', git: 'Changes', github: 'GitHub', agent: 'Let an agent change it' };
const svg = d => { const s = document.createElementNS('http:' + '//www.w3.org/2000/svg', 'svg'), p = document.createElementNS(s.namespaceURI, 'path'); s.setAttribute('viewBox', '0 0 24 24'); p.setAttribute('d', d); for (const [k, v] of [['fill', 'none'], ['stroke', 'currentColor'], ['stroke-width', '1.7'], ['stroke-linecap', 'round'], ['stroke-linejoin', 'round']]) p.setAttribute(k, v); s.append(p); return s; };

const S = { projects: [], project: null, files: [], open: new Set(), tabs: [], tab: null, side: 'files', git: { git: false, files: [] }, problems: [], ticked: new Set(), left: new Set(), message: '', low: null, term: null, query: '', found: null, hub: null, goal: '', plan: null, job: null, log: null };
const here = () => S.projects.find(p => p.id === S.project), last = path => path.split('/').pop();

// --- asking for a yes, or for a word ---
function box(title, fields, go, note) {
  return new Promise(done => {
    const inputs = fields.map(([name, value, long]) => el(long ? 'textarea' : 'input', { 'aria-label': name, placeholder: name })); fields.forEach((f, i) => { inputs[i].value = f[1] ?? ''; });
    const end = v => { $('box').onclose = null; $('box').close(); done(v); };
    const form = el('form', { onsubmit: e => { e.preventDefault(); end(inputs.length ? inputs.map(i => i.value) : true); } }, el('h2', {}, title), note && el('p', { class: 'dim' }, note), inputs, el('div', { class: 'buttons' }, el('button', { class: 'main' }, go), btn('Cancel', () => end(null))));
    $('box').replaceChildren(form); $('box').onclose = () => done(null); $('box').showModal(); (inputs[0] ?? form.querySelector('.main')).focus();
  });
}

// --- tabs ---
const same = (a, b) => a.kind === b.kind && a.path === b.path && a.of === b.of;
function show(tab) {
  const old = S.tabs.find(t => same(t, tab));
  if (old && tab.kind !== 'file' && !old.dirty) { drop(old, true); return show(tab); }
  if (!old) { S.tabs.push(tab); tab.pane = el('div', { class: 'pane' }); $('view').append(tab.pane); tab.make(tab); }
  S.tab = old ?? tab; tabs(); S.tab.view?.focus?.(); return S.tab;
}
function drop(tab, quiet) { tab.view?.destroy?.(); tab.pane.remove(); S.tabs = S.tabs.filter(t => t !== tab); if (S.tab === tab) S.tab = S.tabs.at(-1) ?? null; if (tab.dirty) ask('unsaved', S.tabs.filter(t => t.dirty).length).catch(() => {}); if (!quiet) tabs(); }
async function shut(tab) { if (tab.dirty && !await box(`${last(tab.path)} isn't saved`, [], 'Close without saving')) return; drop(tab); }
function tabs() {
  $('tabs').replaceChildren(...S.tabs.map(t => el('div', { role: 'tab', 'aria-selected': String(t === S.tab), title: t.path }, btn((t.dirty ? '• ' : '') + (t.kind === 'file' ? '' : 'Changes: ') + last(t.path), () => { S.tab = t; tabs(); t.view?.focus?.(); }), btn('×', () => shut(t), { class: 'x', 'aria-label': `Close ${last(t.path)}` }))));
  for (const t of S.tabs) t.pane.hidden = t !== S.tab, t.pane.style.display = t === S.tab ? '' : 'none';
  $('view').querySelector('.empty')?.remove();
  if (!S.tabs.length) $('view').append(el('div', { class: 'empty', style: 'padding-top:20vh' }, el('p', {}, 'Open a file from the list'), el('p', {}, el('kbd', {}, 'Ctrl K'), ' finds files and commands')));
  if (S.side === 'files') side();
}
const dirty = (t, on = true) => { if (!!t.dirty !== on) { t.dirty = on; tabs(); ask('unsaved', S.tabs.filter(t => t.dirty).length).catch(() => {}); } };
const open = does(async (path, line) => {
  let t = S.tabs.find(t => t.kind === 'file' && t.path === path);
  if (!t) { const f = await ask('read', S.project, path); t = S.tabs.find(t => t.kind === 'file' && t.path === path) ?? { kind: 'file', path, mark: f.mark, make: t => { t.view = P.editor(t.pane, path, f.text, { save: () => save(t), changed: () => dirty(t) }); marks(t); } }; }
  show(t); if (line) P.goto(t.view, line); const r = await ask('read', S.project, path); if (!t.dirty && r.mark !== t.mark) { t.mark = r.mark; t.view.dispatch({ changes: { from: 0, to: t.view.state.doc.length, insert: r.text } }); dirty(t, false); }
});
const marks = t => P.problems(t.view, S.problems.filter(p => p.path === t.path));
const save = does(async t => {
  if (!t || !t.dirty && t.kind === 'file' || t.kind === 'diff' && !t.can) return;
  const doc = t.kind === 'file' ? t.view.state.doc.toString() : t.view.b.state.doc.toString(), r = await ask('save', S.project, t.path, doc, t.mark ?? null);
  t.mark = r.mark; if (doc === (t.kind === 'file' ? t.view : t.view.b).state.doc.toString()) dirty(t, false);
  S.problems = [...S.problems.filter(p => p.path !== t.path), ...r.problems]; if (t.kind === 'file') marks(t);
  tell(r.problems.length ? `Saved. ${r.problems[0].text} on line ${r.problems[0].line}` : `Saved ${last(t.path)}`, r.problems.length > 0); low(); if (!S.files.includes(t.path)) S.files = await ask('files', S.project); await git();
});
// Side by side. `can` tells whether the right side is the real file, which can be changed and saved
function compare(path, before, now, { of = '', mark, can = true, heads = ['Before', 'Now'], made } = {}) {
  show({ kind: 'diff', path, of, mark, can, make: t => {
    const bar = can ? el('div', { class: 'bar' }, el('p', {}, path), el('span', { class: 'dim' }, 'The arrow takes one part back'), btn('Save what is left', () => save(t)), btn('Take it all back', does(async () => { const v = t.view.b; if (made?.new) { if (await box(`Put ${last(path)} in the Recycle Bin?`, [], 'Yes', 'It is a new file.')) { await ask('remove', S.project, path); drop(t); await after(); } } else if (await box(`Take back every change in ${last(path)}?`, [], 'Yes', `It becomes as it was: ${heads[0].toLowerCase()}.`)) { v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: before } }); t.dirty = true; await save(t); await after(); } }))) : el('div', { class: 'bar' }, el('p', {}, path));
    t.pane.append(bar, el('div', { class: 'heads' }, el('span', {}, heads[0]), el('span', {}, heads[1]))); t.view = P.compare(t.pane, path, before, now, { changed: () => can && dirty(t) });
  } });
}
const diff = does(async path => { const c = await ask('changes', S.project, path); compare(path, c.before, c.now, { mark: c.mark, can: c.mark !== null, made: { new: c.new }, heads: ['Last commit', 'Now'] }); });

// --- the side ---
function side() {
  $('views').replaceChildren(...Object.keys(NAMES).map(k => { const n = k === 'git' ? S.git.files?.length : 0; return el('button', { type: 'button', title: NAMES[k], 'aria-label': NAMES[k], 'aria-pressed': String(S.side === k), onclick: () => { S.side = k; side(); if (k === 'github') hub(); if (k === 'git') git(); } }, svg(ICON[k]), n ? el('i', {}, n > 99 ? '99+' : n) : null); }));
  const top = $('side').scrollTop; $('side').replaceChildren(...[SIDES[S.side]()].flat().filter(Boolean)); $('side').scrollTop = top;
}
const head = text => el('h2', {}, text);
function tree() {
  const all = {}, state = Object.fromEntries((S.git.files ?? []).map(f => [f.path, f.state]));
  for (const f of S.files) { let at = all; const parts = f.split('/'); parts.slice(0, -1).forEach(p => { at = at[p + '/'] ??= {}; }); at[parts.at(-1)] = f; }
  const rows = [], walk = (at, before, deep) => { for (const k of Object.keys(at).sort((a, b) => b.endsWith('/') - a.endsWith('/') || a.localeCompare(b))) { const path = before + k, pad = { style: `padding-left:${8 + deep * 14}px` };
    if (k.endsWith('/')) { const on = S.open.has(path); rows.push(btn(el('span', {}, `${on ? '▾' : '▸'} ${k.slice(0, -1)}`), () => { on ? S.open.delete(path) : S.open.add(path); side(); }, { class: 'row', 'aria-expanded': String(on), ...pad })); if (on) walk(at[k], path, deep + 1); }
    else rows.push(btn([el('span', { class: S.problems.some(p => p.path === path) ? 'bad' : '' }, k), state[path] && el('span', { class: 'dim' }, state[path])], () => open(path), { class: 'row' + (S.tab?.path === path ? ' on' : ''), title: path, ...pad })); } };
  walk(all, '', 0); return el('div', {}, rows);
}
const SIDES = {
  files: () => [el('div', { class: 'buttons' }, btn('New file', newFile)), tree()],
  search: () => {
    const field = el('input', { 'aria-label': 'Search in the project', placeholder: 'Search in the project' }); field.value = S.query; setTimeout(() => S.side === 'search' && !S.found && field.focus());
    const by = {}; for (const f of S.found?.found ?? []) (by[f.path] ??= []).push(f);
    return [el('form', { onsubmit: does(async e => { e.preventDefault(); S.query = field.value; S.found = await ask('search', S.project, S.query); side(); }) }, field), S.found && el('p', { class: 'dim' }, S.found.count ? `${S.found.count} places${S.found.count > S.found.found.length ? `, the first ${S.found.found.length} are shown` : ''}` : 'Nothing found'),
      ...Object.entries(by).map(([path, list]) => el('div', {}, el('p', {}, path), list.map(f => btn([el('span', {}, f.text), el('span', { class: 'dim' }, String(f.line))], () => open(path, f.line), { class: 'row' }))))];
  },
  git: () => {
    if (!S.git.git) return [el('p', { class: 'dim' }, 'This project has no Git history')];
    const g = S.git, text = el('input', { 'aria-label': 'What was done', placeholder: 'What was done', oninput: e => { S.message = e.target.value; } }); text.value = S.message; const on = f => !S.left.has(f.path);
    return [el('div', { class: 'buttons' }, g.remote && btn(g.behind ? `Pull ${g.behind}` : 'Pull', does(async () => { tell('Pulling'); tell(`Up to date: ${await ask('pull', S.project)}`); await after(); })), g.remote && btn(g.ahead ? `Push ${g.ahead}` : 'Push', push, { disabled: g.far && !g.ahead }), btn('History', does(async () => { S.log = S.log ? null : await ask('log', S.project); side(); }))),
      g.files.length ? el('form', { onsubmit: does(async e => { e.preventDefault(); const id = await ask('commit', S.project, S.message, g.files.filter(on).map(f => f.path)); S.message = ''; tell(`Committed as ${id}`); S.tabs.filter(t => t.kind === 'diff' && !t.dirty).forEach(t => drop(t, true)); tabs(); S.log = S.log && await ask('log', S.project); await git(); }), style: 'display:flex;flex-direction:column;gap:8px' }, text, el('button', { class: 'main' }, `Commit ${g.files.filter(on).length} file${g.files.filter(on).length === 1 ? '' : 's'}`)) : el('p', { class: 'dim' }, 'Nothing has changed since the last commit'),
      ...g.files.map(f => { const tick = el('input', { type: 'checkbox', 'aria-label': `Take ${f.path} with`, onchange: () => { on(f) ? S.left.add(f.path) : S.left.delete(f.path); side(); } }); tick.checked = on(f); return el('div', { class: 'row' }, tick, btn(last(f.path), () => diff(f.path), { title: f.path, style: 'padding:0;min-height:24px;overflow:hidden;text-overflow:ellipsis' }), el('span', { class: 'dim' }, f.state), btn('↶', does(async () => { if (await box(`Put ${last(f.path)} back as it was?`, [], 'Yes', 'The version from now goes to the Recycle Bin.')) { await ask('put_back', S.project, f.path); await after(f.path); } }), { title: 'Put it back as it was', 'aria-label': `Put ${f.path} back`, style: 'padding:0 6px;min-height:24px;margin:0' })); }),
      ...(S.log ? [head('History'), g.ahead || !g.far ? btn('Take back the last commit, keep the files', does(async () => { tell(`Took back: ${await ask('undo_commit', S.project)}`); S.log = await ask('log', S.project); await git(); })) : null, ...S.log.map(c => btn([el('span', {}, c.what), el('span', { class: 'dim' }, `${c.at}, ${c.id}`)], () => old(c), { class: 'row two', title: c.what }))] : [])];
  },
  github: () => {
    const h = S.hub, bring = btn('Bring in another repository', does(async () => { tell('Asking GitHub'); const list = await ask('repositories'); tell(''); pick('Which repository?', list.map(n => [n, does(async () => { tell(`Fetching ${n}`); const id = await ask('clone', n); S.projects = await ask('projects'); tell(''); await choose(id); })])); }));
    if (!h) return [el('p', { class: 'dim' }, 'Asking GitHub')]; if (h.no) return [el('p', {}, h.no), el('div', { class: 'buttons' }, bring)];
    const add = (kind, name) => btn(`New ${name}`, does(async () => { const v = await box(`New ${name} in ${h.name}`, [['Title'], ['Text', '', true]], h.public ? 'Publish it for everyone' : 'Make it', h.public ? 'This repository is public, so anyone can read it.' : 'Only people with access can read it.'); if (v) { await ask('open_new', S.project, kind, ...v); tell('Done'); hub(); } }));
    return [head(h.name), el('p', { class: 'dim' }, h.public ? 'Public' : 'Private'), el('div', { class: 'buttons' }, add('issue', 'issue'), add('pr', 'pull request'), bring), head('Issues'), ...(h.issues.length ? h.issues.map(i => el('p', {}, `#${i.number} ${i.title}`)) : [el('p', { class: 'dim' }, 'None open')]), head('Pull requests'), ...(h.pulls.length ? h.pulls.map(i => el('p', {}, `#${i.number} ${i.title}`)) : [el('p', { class: 'dim' }, 'None open')])];
  },
  agent: () => {
    if (!here()?.agents) return [el('p', { class: 'dim' }, 'Agents only work in projects that are active on the dashboard')];
    const j = S.job;
    if (j) { const busy = ['waiting', 'running', 'paused', 'needs_you'].includes(j.state), seen = j.files.filter(f => !j.ok?.has(f.path));
      return [head('The builder'), el('p', {}, busy ? (j.step || 'Starting') : j.answer || j.state), busy && btn('Stop', does(async () => { await ask('stop_job', j.id); }), { style: 'border-color:var(--line)' }), j.own && el('p', { class: 'dim' }, 'It works on a copy of Corvigilium. You see the change in the main window before it goes in.'),
        ...(busy || j.own ? [] : [head('What it changed'), !j.files.length && el('p', { class: 'dim' }, 'Nothing'), ...j.files.map(f => el('div', { class: 'row' }, btn(last(f.path), () => compare(f.path, f.before, f.now, { of: `job ${j.id}`, mark: f.mark, can: f.mark !== null, made: f, heads: ['Before the builder', 'Now'] }), { title: f.path, style: 'padding:0;min-height:24px;overflow:hidden;text-overflow:ellipsis' }), j.ok?.has(f.path) ? el('span', { class: 'good' }, 'accepted') : btn('Accept', () => { (j.ok ??= new Set()).add(f.path); side(); }, { style: 'min-height:24px;padding:0 8px' }))),
          el('div', { class: 'buttons' }, seen.length > 0 && btn('Accept all', () => { j.ok = new Set(j.files.map(f => f.path)); side(); }), !seen.length && j.files.length > 0 && S.git.git && btn('Commit it', () => { S.side = 'git'; S.left = new Set(S.git.files.map(f => f.path).filter(p => !j.ok.has(p))); S.message = S.goal.slice(0, 90); side(); }, { class: 'main' }), btn('Next change', () => { S.job = S.plan = null; S.goal = ''; side(); }))])]; }
    const goal = el('textarea', { 'aria-label': 'What should change', placeholder: 'What should change?', oninput: e => { S.goal = e.target.value; } }); goal.value = S.goal;
    if (!S.plan) return [head('Let an agent change it'), goal, btn('Make a plan', does(async e => { e.target.disabled = true; tell('Thinking of a plan'); try { S.plan = await ask('plan', S.project, S.goal); tell(''); } finally { side(); } }), { class: 'main' }), el('p', { class: 'dim' }, 'You see the plan before anything is changed, and every change after.')];
    const steps = el('textarea', { 'aria-label': 'The plan', style: 'min-height:220px' }); steps.value = S.plan.steps.join('\n');
    return [head('The plan'), el('p', {}, S.goal), steps, el('p', { class: 'dim' }, `One step on each line. Change what you want. It stays on this PC, with ${S.plan.model.replace(/^ollama:/, '')}.`), el('div', { class: 'buttons' }, btn('Start', does(async e => { const b = e.target; b.disabled = true; let id; try { id = await ask('begin', S.project, S.goal, steps.value.split('\n').map(x => x.trim()).filter(Boolean)); } catch (x) { b.disabled = false; throw x; } S.job = await ask('made', id); side(); watch(id); }), { class: 'main' }), btn('Back', () => { S.plan = null; side(); }))];
  },
};
const old = does(async c => { const names = await ask('commit_files', S.project, c.id); const go = does(async path => { const d = await ask('commit_change', S.project, c.id, path); compare(path, d.before, d.now, { of: c.id, can: false, heads: ['Before', c.what] }); }); names.length === 1 ? go(names[0]) : pick(c.what, names.map(n => [n, () => go(n)])); });
const hub = does(async () => { const at = S.project; try { S.hub = await ask('github', at); } catch (e) { S.hub = { no: e.message }; } if (S.project === at && S.side === 'github') side(); });
const push = does(async () => { tell('Pushing'); await ask('push', S.project); tell('Pushed to GitHub'); await git(); });
const git = does(async () => { const at = S.project, g = await ask('status', at); if (S.project !== at) return; S.git = { files: [], ...g }; $('branch').hidden = !g.git; $('branch').textContent = g.git ? `⎇ ${g.branch}` : ''; if (!(S.side === 'agent' || S.side === 'search')) side(); });
async function after(path) { S.files = await ask('files', S.project); await git(); for (const t of S.tabs.filter(t => t.kind === 'file' && !t.dirty)) { if (!S.files.includes(t.path)) { drop(t); continue; } const r = await ask('read', S.project, t.path); if (r.mark !== t.mark) { t.mark = r.mark; t.view.dispatch({ changes: { from: 0, to: t.view.state.doc.length, insert: r.text } }); dirty(t, false); } } for (const t of S.tabs.filter(t => t.kind === 'diff' && t.path === path)) drop(t); await check(); }
async function watch(id) { while (S.job?.id === id) { const j = await ask('made', id); if (S.job?.id !== id) return; const was = S.job; S.job = { ...j, ok: was.ok }; if (was.state !== j.state || was.step !== j.step || !was.answer !== !j.answer) if (S.side === 'agent') side(); if (!['waiting', 'running', 'paused', 'needs_you'].includes(j.state)) { await after(); return; } await new Promise(r => setTimeout(r, 1500)); } }
const newFile = does(async () => { const v = await box('New file', [['Name, with folders if you want']], 'Make it'); if (v?.[0].trim()) { const path = v[0].trim().replaceAll('\\', '/'); if (S.files.some(f => f.toLowerCase() === path.toLowerCase())) throw new Error(`There is already a file called ${path}`); await ask('save', S.project, path, '', null); S.files = await ask('files', S.project); await git(); open(path); } });
const check = does(async () => { const at = S.project, p = await ask('problems', at); if (S.project !== at) return; S.problems = p; S.tabs.filter(t => t.kind === 'file').forEach(marks); low(); });

// --- under: the terminal and the problems ---
function low(which) {
  if (which !== undefined) S.low = S.low === which ? null : which;
  $('low').hidden = !S.low; if (!S.low) document.body.classList.remove('wide'); const n = S.problems.length;
  $('lowbar').replaceChildren(...['terminal', 'problems'].map(k => btn(k === 'terminal' ? 'Terminal' : `Problems${n ? ` ${n}` : ''}`, () => { S.low = k; low(); }, { 'aria-pressed': String(S.low === k) })), ...(S.low === 'terminal' && S.term ? termButtons() : []), btn('Close', () => low(null), { class: 'end' }));
  if (S.low === 'problems') $('lowview').replaceChildren(...(n ? S.problems.map(p => btn([el('span', {}, p.text), el('span', { class: 'dim' }, `${p.path}, line ${p.line}`)], () => open(p.path, p.line), { class: 'row' })) : [el('p', { class: 'dim' }, 'No problems found. Python, JSON, TOML and YAML are checked')]));
  if (S.low === 'terminal') { if (S.term) { if (!$('lowview').contains(S.term.place)) $('lowview').replaceChildren(S.term.place); S.term.t.fit(); S.term.t.term.focus(); } else startTerm(); }
}
const startTerm = does(async () => {
  const place = el('div', { style: 'height:100%' }), me = S.term = { place, id: 0, at: 0 }; $('lowview').replaceChildren(place); let line = Promise.resolve();
  me.t = P.terminal(place, text => { if (me.id) line = line.then(() => ask('term_write', me.id, text)).catch(() => {}); }, (w, h) => me.id && ask('term_size', me.id, w, h).catch(() => {}));
  try { me.id = await ask('term_open', S.project, me.t.term.cols, me.t.term.rows); } catch (e) { S.term = null; throw e; }
  me.t.term.focus(); low();
  follow(me); while (S.term === me) { const r = await ask('term_since', me.id, me.at); if (S.term !== me) return; if (r.text) me.t.term.write(r.text); me.at = r.at; if (!r.alive) { endTerm(); if (S.low === 'terminal') low('terminal'); return; } }
});
// Marks from the prompt (apps/terminal.py): where each command begins and ends, and whether it worked.
function follow(me) {
  const t = me.t.term; t.options.allowProposedApi = true; me.done = []; // for the red line at a command that failed
  let from = null;
  t.parser.registerOscHandler(133, words => {
    const [kind, how] = words.split(';'), at = () => t.registerMarker(0);
    if (kind === 'B') from = at();
    else if (kind === 'D' && from) { const one = { from, to: at(), bad: how === '1' }; from = null; if (one.to?.line > one.from.line || one.bad) { me.done.push(one); if (one.bad) t.registerDecoration({ marker: one.from, width: 1 })?.onRender(e => e.classList.add('failed')); } setTimeout(() => S.low === 'terminal' && low()); }
    return true;
  });
  t.attachCustomKeyEventHandler(e => { if (e.type === 'keydown' && e.ctrlKey && !e.altKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) { e.preventDefault(); jump(e.key === 'ArrowUp' ? -1 : 1); return false; } return true; });
}
const lines = (a, b) => { const buffer = S.term.t.term.buffer.active, out = []; for (let i = a; i < b; i++) { const l = buffer.getLine(i); if (!l) continue; const text = l.translateToString(true); if (l.isWrapped && out.length) out[out.length - 1] += text; else out.push(text); } return out.join('\n').trim(); };
const latest = () => S.term.done.filter(c => c.from.line >= 0 && c.to.line >= 0).at(-1);
function jump(way) { const t = S.term.t.term, now = t.buffer.active.viewportY, all = S.term.done.map(c => c.from.line).filter(n => n >= 0), to = way < 0 ? all.filter(n => n < now).at(-1) : all.find(n => n > now); if (to !== undefined) t.scrollToLine(to); else if (way > 0) t.scrollToBottom(); }
const chosen = () => S.term.t.term.getSelection().trim();
function termButtons() {
  const c = S.term.done && latest();
  return [c && btn('Copy the last answer', does(async () => { await navigator.clipboard.writeText(lines(c.from.line + 1, c.to.line)); tell('Copied'); })),
    btn('Explain', does(async e => {
      const text = chosen() || (c?.bad ? lines(c.from.line, c.to.line) : ''); if (!text) return tell('Mark the lines you want explained first');
      const b = e.target; b.disabled = true; tell('Reading the lines'); let r; try { r = await ask('explain', text); } finally { b.disabled = false; } tell('');
      $('box').replaceChildren(el('h2', {}, 'What went wrong'), el('p', {}, r.wrong), el('p', {}, r.fix), r.command && el('pre', {}, r.command), el('p', { class: 'dim' }, 'From a model on this PC, so check it. Nothing was run.'), el('div', { class: 'buttons' }, r.command && btn('Copy the command', does(async () => { await navigator.clipboard.writeText(r.command); tell('Copied'); })), btn('Close', () => $('box').close()))); $('box').onclose = null; $('box').showModal();
    }), { title: 'A model on this PC reads the lines you marked, or the last command that failed. Nothing else is sent' }),
    btn('Restart it', () => { endTerm(); low(); }), btn(document.body.classList.contains('wide') ? 'Smaller' : 'Larger', () => wide(!document.body.classList.contains('wide')))].filter(Boolean);
}
function wide(on) { document.body.classList.toggle('wide', on); low(); }
window.openTerminal = () => { S.low = 'terminal'; wide(true); };
function endTerm() { const t = S.term; S.term = null; if (t) { if (t.id) ask('term_close', t.id).catch(() => {}); t.t.term.dispose(); } }

// --- the palette ---
const fits = (words, text) => { const t = text.toLowerCase(); return words.toLowerCase().split(/\s+/).filter(Boolean).every(w => t.includes(w)); };
function pick(title, list, free) {
  const field = el('input', { 'aria-label': title, placeholder: title }), found = el('div', { id: 'found' }); let at = 0, now = [];
  const draw = () => { now = [...list.filter(([n]) => fits(field.value, n)), ...(free && field.value.trim() ? free(field.value.trim()) : [])].slice(0, 60); at = Math.max(0, Math.min(at, now.length - 1)); found.replaceChildren(...now.map(([n], i) => btn(el('span', {}, n), () => go(i), { class: 'row' + (i === at ? ' on' : '') }))); found.children[at]?.scrollIntoView({ block: 'nearest' }); };
  const go = i => { const w = now[i]?.[1]; $('box').close(); w?.(); };
  field.oninput = () => { at = 0; draw(); }; field.onkeydown = e => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at += e.key === 'ArrowDown' ? 1 : -1; draw(); } else if (e.key === 'Enter') { e.preventDefault(); go(at); } };
  $('box').replaceChildren(field, found); $('box').onclose = null; draw(); $('box').showModal(); field.focus();
}
const branches = () => pick('Switch to a branch, or write the name of a new one', S.git.branches.filter(b => b !== S.git.branch).map(b => [b, does(async () => { await ask('switch', S.project, b); await after(); tell(`On ${b}`); })]), name => S.git.branches.includes(name) ? [] : [[`Make the branch ${name}`, does(async () => { await ask('switch', S.project, name, true); await git(); tell(`On ${name}`); })]]);
const palette = () => pick('Find a file or a command', [
  ['Save', () => save(S.tab)], ['New file', newFile], ...(S.tab?.kind === 'file' ? [['Rename this file', does(async () => { const t = S.tab, v = await box('New name', [['Name', t.path]], 'Rename'); if (v?.[0].trim() && v[0] !== t.path) { if (t.dirty) { await save(t); if (t.dirty) return; } await ask('rename', S.project, t.path, v[0].trim()); drop(t); await after(); open(v[0].trim()); } })], ['Put this file in the Recycle Bin', does(async () => { const t = S.tab; if (await box(`Put ${last(t.path)} in the Recycle Bin?`, [], 'Yes')) { await ask('remove', S.project, t.path); drop(t); await after(); } })], ['Show what changed in this file', () => diff(S.tab.path)], ['Find in this file', () => P.openSearchPanel(S.tab.view)]] : []),
  ['Terminal', () => low('terminal')], ['Problems', () => low('problems')], ...Object.keys(NAMES).map(k => [NAMES[k], () => { S.side = k; side(); if (k === 'github') hub(); }]), ...(S.git.git ? [['Switch branch', () => setTimeout(branches)], ['Push', push]] : []),
  ...S.projects.filter(p => p.id !== S.project).map(p => [`Project: ${p.name}`, () => choose(p.id)]), ...S.files.map(f => [f, () => open(f)])]);

const choose = does(async id => {
  if (S.tabs.some(t => t.dirty) && !await box('Some files aren\'t saved', [], 'Go on without saving')) { $('project').value = S.project; return; }
  for (const t of [...S.tabs]) drop(t, true); endTerm();
  Object.assign(S, { project: id, files: [], open: new Set(), git: { git: false, files: [] }, problems: [], left: new Set(), found: null, hub: null, plan: null, job: null, log: null, goal: '', message: '', low: null });
  $('project').replaceChildren(...S.projects.map(p => el('option', { value: p.id }, p.name))); $('project').value = id; low(); tabs(); side();
  S.files = await ask('files', id); side(); await git(); if (S.side === 'github') hub(); check(); try { localStorage.setItem('project', id); } catch { }
});
$('project').onchange = e => choose(e.target.value); $('branch').onclick = branches; $('palette').onclick = palette;
document.addEventListener('keydown', e => { if (!e.ctrlKey || e.altKey) return; const k = e.key.toLowerCase(); if (k === 'k' || k === 'p') { e.preventDefault(); e.stopPropagation(); if (!$('box').open) palette(); } else if (k === 's') { e.preventDefault(); e.stopPropagation(); save(S.tab); } else if (k === 'w' && S.tab && !$('low').contains(e.target)) { e.preventDefault(); shut(S.tab); } else if (k === 'f' && e.shiftKey) { e.preventDefault(); S.side = 'search'; S.found = null; side(); } }, true);
addEventListener('resize', () => S.low === 'terminal' && S.term?.t?.fit()); addEventListener('focus', () => S.project && git());
let begun = false;
async function begin() { if (begun) return; begun = true; S.projects = await ask('projects'); if (!S.projects.length) return tell('No project has a folder of code'); let was = null; try { was = localStorage.getItem('project'); } catch { } await choose(S.projects.some(p => p.id === was) ? was : S.projects[0].id); window.isReady = true; if (location.hash === '#terminal') openTerminal(); }
window.addEventListener('pywebviewready', does(begin)); if (window.pywebview?.api) does(begin)();
