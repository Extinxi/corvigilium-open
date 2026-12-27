// The window. Every word that comes from a note, a model, a calendar or a file goes through `html`, which makes it harmless, or through textContent.
let START;
{
const $ = i => document.getElementById(i);
class Safe { constructor(t) { this.t = t; } toString() { return this.t; } }
const raw = t => new Safe(t), esc = s => String(s).replace(/[&<>"'`]/g, c => `&#${c.charCodeAt(0)};`);
const flat = v => v instanceof Safe ? v.t : Array.isArray(v) ? v.map(flat).join('') : v === false || v === null || v === undefined ? '' : esc(v);
const html = (s, ...v) => raw(s.reduce((a, b, i) => a + flat(v[i - 1]) + b));
const put = (el, safe) => { el.innerHTML = flat(safe); };

const cv = $('c'), ren = new T.WebGLRenderer({ canvas: cv, antialias: true }), voice = { you: 0, he: 0, think: 0 };
let slow = 0, sharp = 1, W, H, inUni = false, uni = 0, run = false, last = 0, clockT = 0, dayI = 0, month = 0, week = false;
let state = 'off', busy = false, held = false, lastEvent = BEGIN.last, fresh = BEGIN.fresh, saidN = 0, spokenN = null, nameOn = false, version = '', local = false, dayId = null;
let Today = { asks: [], waits: [], news: [], jobs: [], not_checked: [] }, Days = [], Models = { models: [], chosen: null, problems: [] }, Work = BEGIN.working, Crew = [], Project = null, answerNow = null, goalFor = null, bad = 0;
const ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone;
const hm = d => new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: ZONE }).format(d);

// ---- signs
const icon = { term: '<path d="M4 5.5h16v13H4zM7.5 9.500l3 2.500-3 2.500M12.5 15h4"/>', orbit: '<path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM4 16c-2-3 14-11 16-8s-14 11-16 8z"/>', jump: '<path d="M12 16V4M7 9l5-5 5 5M6 20h12"/>', film: '<path d="M4 6h16v12H4zM8 6v12M16 6v12M4 10h4M4 14h4M16 10h4M16 14h4"/>', mic: '<path d="M12 4a3 3 0 0 0-3 3v4a3 3 0 0 0 6 0V7a3 3 0 0 0-3-3zM6 11a6 6 0 0 0 12 0M12 17v3"/>', lock: '<path d="M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6z"/>', down: '<path d="M6 9l6 6 6-6"/>', up: '<path d="M6 15l6-6 6 6"/>', back: '<path d="M15 6l-6 6 6 6"/>', next: '<path d="M9 6l6 6-6 6"/>', close: '<path d="M7 7l10 10M17 7L7 17"/>', bell: '<path d="M7 16v-5a5 5 0 0 1 10 0v5l1.5 2h-13zM10.5 20.5h3"/>', again: '<path d="M17 4l3 3-3 3M20 7H8a4 4 0 0 0-4 4M7 20l-3-3 3-3M4 17h12a4 4 0 0 0 4-4"/>', plus: '<path d="M12 6v12M6 12h12"/>', pad: '<path d="M8 8h8a5 5 0 0 1 5 5.5c-.3 3-2.8 3.6-4.6 1.5H7.6C5.8 17.1 3.3 16.5 3 13.5A5 5 0 0 1 8 8zM8 10.5v3M6.5 12h3M15.5 11h.01M17.5 13h.01"/>', play: '<path d="M4 6h16v12H4zM10.5 9.5v5l4-2.5z"/>', cap: '<path d="M3 10l9-4 9 4-9 4zM7 12v4c3 2 7 2 10 0v-4M21 10v5"/>', grid: '<path d="M5 5h5v5H5zM14 5h5v5h-5zM5 14h5v5H5zM14 14h5v5h-5z"/>', date: '<path d="M5 6h14v13H5zM5 10h14M9 4v3M15 4v3"/>', mail: '<path d="M4 6h16v12H4zM4 7l8 6 8-6"/>', moon: '<path d="M19 14.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 9.5 9.5z"/>', cube: '<path d="M12 4l7 4v8l-7 4-7-4V8zM5 8l7 4 7-4M12 12v8"/>', math: '<path d="M4 13h2.5l2.5 6 4-14h7M14 11l5 6M19 11l-5 6"/>', code: '<path d="M8 8l-4 4 4 4M16 8l4 4-4 4M13.5 6l-3 12"/>', leaf: '<path d="M5 19c0-9 5-14 14-14 0 9-5 13-11 13M5 19l7-7"/>', pen: '<path d="M5 19l1-4L16 5l3 3L9 18zM14 7l3 3"/>', chip: '<path d="M7 7h10v10H7zM10 4v3M14 4v3M10 17v3M14 17v3M4 10h3M4 14h3M17 10h3M17 14h3"/>', undo: '<path d="M8 5L4 9l4 4M4 9h10a5 5 0 0 1 0 10H8"/>', orbit: '<path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM4 16c-2-3 14-11 16-8s-14 11-16 8z"/>', card: '<path d="M4 6h16v12H4zM9 9.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zM6.5 15.5c.6-2 4.4-2 5 0M14.5 10h3M14.5 13h3"/>', key: '<path d="M8 11a4 4 0 1 0 0 .01M12 11h8v3M16.5 11v2.5"/>', tool: '<path d="M14 6l4 4M12 8l4-4 4 4-4 4zM13 9l-9 9 2 2 9-9"/>', chart: '<path d="M5 19V11M10 19V6M15 19v-9M20 19V8"/>', check: '<path d="M5 12.5l4.5 4.5L19 7"/>', find: '<path d="M10.5 5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11zM15 15l4.5 4.5"/>', shield: '<path d="M12 4l7 2.5V12c0 4-3 6.5-7 8-4-1.5-7-4-7-8V6.5z"/>', hand: '<path d="M7 4l11 8-5 1-2 5z"/>', web: '<path d="M12 6a1.5 1.5 0 1 0 0-.01M5.5 17a1.5 1.5 0 1 0 0-.01M18.5 17a1.5 1.5 0 1 0 0-.01M11 8l-4.5 7.5M13 8l4.5 7.5M7.5 17h9"/>', book: '<path d="M5 5h6a2 2 0 0 1 1 1v13a2 2 0 0 0-1-1H5zM19 5h-6a2 2 0 0 0-1 1v13a2 2 0 0 1 1-1h6z"/>', bolt: '<path d="M13 4L6 13.5h5L10 20l8-10h-5.500z"/>', words: '<path d="M4 5.5h16v10.500h-9L7 19.500V16H4zM8 9h8M8 12.300h5"/>', list: '<path d="M9 7h11M9 12h11M9 17h11M4.500 7h.01M4.500 12h.01M4.500 17h.01"/>', set: '<path d="M4 8h8M18 8h2M4 16h2M12 16h8M15 5.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5zM9 13.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5z"/>', stop: '<path d="M8 8h8v8H8z"/>' };
const EYE = raw(`<svg class="i" viewBox="32 56 460 400" aria-hidden="true"><g fill="currentColor" stroke="none"><path d="${LOGO}"/><circle cx="232" cy="256" r="50"/></g></svg>`);
const ic = n => n === 'eye' ? EYE : SYMBOLS[n] ? raw(`<svg class="i" viewBox="${SYMBOLS[n].box.join(' ')}" aria-hidden="true"><g${SYMBOLS[n].solid ? ' fill="currentColor" stroke="none" fill-rule="evenodd"' : ''}>${SYMBOLS[n].paths.map(d => `<path d="${esc(d)}"/>`).join('')}</g></svg>`) : raw(`<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${icon[n] ?? icon.grid}</svg>`);
const sym = (at, i, n, on) => html`<button class="sym" ${raw(at)} title="${n}" aria-label="${n}"${on === undefined ? '' : raw(` aria-pressed="${!!on}"`)}>${ic(i)}</button>`;

// ---- days. 0 is today on this PC.
const isoOf = ms => new Intl.DateTimeFormat('en-CA', { timeZone: ZONE }).format(ms);
let day0; const setDay = () => { const p = isoOf(Date.now()).split('-').map(Number); day0 = Date.UTC(p[0], p[1] - 1, p[2]); }; setDay();
const dOf = i => new Date(day0 + i * 864e5), iso = i => dOf(i).toISOString().slice(0, 10), nOf = s => Math.round((Date.UTC(+s.slice(0, 4), s.slice(5, 7) - 1, +s.slice(8, 10)) - day0) / 864e5);
const fmt = (i, o) => new Intl.DateTimeFormat('en-GB', { ...o, timeZone: 'UTC' }).format(dOf(i)), mon = i => (dOf(i).getUTCDay() + 6) % 7, inDays = n => n === 0 ? 'today' : n === 1 ? 'tomorrow' : `in ${n} days`;
const weekNo = i => { const t = dOf(i - mon(i) + 3), y = Date.UTC(t.getUTCFullYear(), 0, 4); return 1 + Math.round(((t - y) / 864e5 - 3 + (new Date(y).getUTCDay() + 6) % 7) / 7); };
const from = e => nOf(e.starts), at = e => e.starts.slice(11, 16), on = i => Days.filter(e => { const a = from(e), z = e.ends ? nOf(e.ends) - (e.all_day || e.ends.slice(11, 16) === '00:00' ? 1 : 0) : a; return i >= a && i <= Math.max(a, z); });
const quiet = e => note(e.message);

function clock() { const t = Math.floor(Date.now() / 6e4) * 6e4, s = 0; return html`<div data-clk><b>${hm(t)}</b></div>`; }
const tick = () => document.querySelectorAll('[data-clk]').forEach(b => { const n = hm(Math.floor(Date.now() / 6e4) * 6e4), c = b.firstChild; if (c.firstChild.data !== n) c.firstChild.data = n; });
const dateLine = () => html`<button class="date" data-cal>${ic('date')}${fmt(0, { weekday: 'long', day: 'numeric', month: 'long' })}</button>`;

// ---- the dashboard
function dash() {
  if (document.activeElement?.closest?.('#add') && document.activeElement.value) return; // never take a sentence away while it is being written
  const loud = e => home(homeId(e.project))?.state !== 'paused', soon = Days.find(e => from(e) > 0 && e.source !== 'holiday' && loud(e));
  put($('note'), html`${clock()}${dateLine()}${on(0).filter(loud).map(e => html`<button class="t" data-cal="0"><span>${at(e) || ic('date')}</span>${e.title}</button>`)}<form id="add">${ic('plus')}<input aria-label="Add to today" title="Start with a time if it has one" placeholder="Write it down" autocomplete="off"></form>${soon && html`<button class="due" data-cal="${from(soon)}">${soon.title} ${inDays(from(soon))}</button>`}<button class="date" data-term title="Your own PowerShell, inside Corvigilium">${ic('term')}PowerShell</button>`);
  put($('need'), html`${Today.asks.map(asking)}
${todo().slice(0, 4).map(g => html`<div class="n">${g.h ? html`<button class="who" data-h="${g.h}">${ic(home(g.h).icon)}${g.name}</button>` : html`<b class="who">${g.name}</b>`}<ul>${g.lines.slice(0, 2).map(x => html`<li title="${x}">${x}</li>`)}</ul></div>`)}
<div class="now">${Work.map(j => html`<button class="w" data-h="${homeId(j.project)}">${ic(PEOPLE[j.agent]?.[1] ?? 'eye')}<b>${nameOf(j.agent)}</b>${home(homeId(j.project))?.name}</button>`)}</div>
${Today.jobs.map(j => html`<div class="n"><b class="who">${j.goal}</b><p>${j.says ?? j.state}</p>${j.can_undo && html`<button class="go" data-undo="${j.id}">Undo its changes</button>`}</div>`)}
${Today.waits.length + Today.news.length > 0 && html`<button class="link" data-sheet="news">${ic('list')}See all of it</button>`}`);
}
// What is worth doing, one short group for each project. Paused and finished projects are already left out by the app.
const short = f => { const t = [`${f.name}, next: `, `${f.name} has `, `${f.name} `].reduce((t, a) => t.startsWith(a) ? t.slice(a.length) : t, f.text); return t[0].toUpperCase() + t.slice(1); };
function todo(every) { const G = new Map(); for (const f of [...Today.waits, ...Today.news.filter(f => every || f.text.startsWith(`${f.name}, next: `))]) { const n = f.name || f.source, h = f.project && home(homeId(f.project)); if (!G.has(n)) G.set(n, { name: n, h: h ? h.id : null, lines: [] }); G.get(n).lines.push(short(f)); } return [...G.values()]; }
const nameOf = a => HUB.agents.find(x => x.id === a)?.name ?? (a === 'corvus' ? 'Corvus' : a);
const asking = a => html`<div class="n">${home(homeId(a.project)) && html`<button class="who" data-h="${homeId(a.project)}">${home(homeId(a.project)).name}</button>`}<p>${a.question}</p>${a.own && html`<button class="go" data-change="${a.id}">See the change</button> `}<button class="go" data-yes="${a.id}">Yes, do it</button> <button class="go" data-no="${a.id}">Not now</button></div>`;

// ---- the page of a project
function where() {
  const h = home(LOOK.sel), el = $('page'); el.hidden = !h; if (!h) return;
  if (el.contains(document.activeElement) && document.activeElement.value) return;
  const top = html`${crumbs()}<h1>${ic(h.icon)}${h.name}</h1>`;
  if (h.id === 'calendar') return put(el, html`${top}<p>${on(0).length ? on(0).map(e => `${at(e)} ${e.title}`.trim()).join(', ') : 'Nothing planned today.'}</p><div class="syms row"><button class="go" data-cal>Open the calendar</button></div>`);
  if (h.id === 'beds') { const w = HUB.agents.find(a => a.id === LOOK.who); return put(el, html`${top}${HUB.crews.map(g => html`<h2>${g.name}</h2><p>${g.means}.</p><div class="dir">${HUB.agents.filter(a => a.group === g.id).map(a => html`<button data-who="${a.id}" aria-pressed="${a === w}">${ic(a.icon)}<b>${a.name}</b><span>${a.at ? home(a.at).name : 'free'}</span></button>`)}</div>`)}${w && !w.at && html`<p class="ask">Where should the ${w.name.toLowerCase()} work?</p><div class="syms">${HUB.homes.filter(x => x.project && x.state !== 'paused').map(x => sym(`data-send="${esc(x.id)}"`, x.icon, x.name))}</div>`}`); }
  const p = Project?.id === h.project ? Project : null, here = HUB.agents.filter(a => a.at === h.id), idle = HUB.agents.filter(a => !a.at), asks = Today.asks.filter(a => a.project === h.project);
  const broke = h.fail ? p?.events.find(e => e.type === 'job_failed') : null, past = (p?.events ?? []).filter(e => e !== broke).slice(0, 4);
  const wake = goalFor?.home === h.id ? HUB.agents.find(a => a.id === goalFor.agent) : null;
  put(el, html`${top}<p class="path">${[h.state[0].toUpperCase() + h.state.slice(1), p && `${p.notes.length} ${p.notes.length === 1 ? 'note' : 'notes'}`, p && (p.code || (p.folder && p.folder !== '.' ? `${p.vault} / ${p.folder}` : `VAULTS / ${p.vault}`))].filter(Boolean).join(', ')}</p>${h.rooms.length > 0 && html`<p class="path rm">${h.rooms.join(', ')}</p>`}${h.fail ? html`<p class="bad">${broke?.text ?? 'A job failed here'}</p>` : ''}
${asks.map(asking)}
${p?.days.slice(0, 3).map(e => html`<button class="t" data-cal="${from(e)}"><span>${fmt(from(e), { day: 'numeric', month: 'short' })}</span>${e.title}</button>`)}
${here.length > 0 && html`<div class="dir">${here.map(a => html`<button data-job="${a.job}">${ic(a.icon)}<b>${a.name}</b><span>${a.goal}</span></button>`)}</div>`}
${past.length > 0 && html`<ul class="last">${past.map(e => html`<li>${e.text}<span>${when(e.at)}</span></li>`)}</ul>`}
${idle.length > 0 && h.project !== 'p-0001' && h.state !== 'paused' && html`<p class="path">Wake someone to work here</p><div class="syms">${idle.map(a => sym(`data-wake="${esc(a.id)}"`, a.icon, a.name, a === wake))}</div>`}
${wake && html`<form id="goal"><input aria-label="What should the ${wake.name.toLowerCase()} do?" placeholder="What should the ${wake.name.toLowerCase()} do?" autocomplete="off"></form>`}
<div class="syms row">${p && p.notes.length > 0 && sym('data-sheet="notes"', 'list', 'All its notes')}${/^(active|paused)$/.test(h.state) && h.project !== 'p-0001' && html`<button class="go" data-pause="${h.project}" title="${h.state === 'paused' ? 'You hear about it again' : 'Nothing is said about it until you unpause it'}">${h.state === 'paused' ? 'Unpause' : 'Pause'}</button>`}</div>`);
  if (wake) $('goal').firstChild.focus({ preventScroll: true });
}
const when = t => { const n = nOf(isoOf(new Date(t))); return n === 0 ? hm(new Date(t)) : n === -1 ? 'yesterday' : fmt(n, { day: 'numeric', month: 'short' }); };

// ---- the calendar: month or week, one line to add, Monday first
async function loadDays(first = -7, end = 60) { const got = await ask('days', iso(first), iso(end)); Days = got; }
const range = () => { const d = dOf(0), first = Math.round((Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + month, 1) - day0) / 864e5), start = week ? dayI - mon(dayI) : first - mon(first); return { first, start, rows: week ? 1 : 6 }; };
let calDays = [];
async function cal() { const { start, rows } = range(); try { calDays = await ask('days', iso(start), iso(start + rows * 7 - 1)); } catch (e) { calDays = []; quiet(e); } drawCal(); }
function drawCal() {
  const { first, start, rows } = range(), mo = dOf(first).getUTCMonth(), keep = Days; Days = calDays; const L = on(dayI), lines = [html`<div class="wk"></div>${['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(d => html`<div class="hd">${d}</div>`)}`];
  for (let r = 0; r < rows; r++) { lines.push(html`<div class="wk">${weekNo(start + r * 7)}</div>`); for (let c = 0; c < 7; c++) { const i = start + r * 7 + c, all = on(i), d = dOf(i); lines.push(html`<button class="day${i === dayI ? ' sel' : ''}${i === 0 ? ' today' : ''}${!week && d.getUTCMonth() !== mo ? ' out' : ''}" data-day="${i}" aria-label="${fmt(i, { day: 'numeric', month: 'long' })}, ${all.length} planned"><u>${d.getUTCDate()}</u>${all.slice(0, week ? 6 : 2).map(e => html`<s>${week && at(e) ? at(e) + ' ' : ''}${e.title}</s>`)}${!week && all.length > 2 && html`<s>${all.length - 2} more</s>`}</button>`); } }
  Days = keep;
  const more = e => [e.project && home(homeId(e.project))?.name, e.repeats && 'repeats', e.remind_minutes !== null && e.remind_minutes !== undefined && `Reminder ${e.remind_minutes} min before`, e.place, e.source === 'note' && 'From your school notes', e.source === 'holiday' && 'Holiday'].filter(Boolean).join(', ');
  put($('cal'), html`<div class="top"><button data-mo="-1" aria-label="Back">${ic('back')}</button><h1>${week ? 'Week ' + weekNo(dayI) : fmt(first, { month: 'long', year: 'numeric' })}</h1><button data-mo="1" aria-label="Forward">${ic('next')}</button><button class="link" data-mo="0">Today</button><div class="seg"><button data-wk="" aria-pressed="${!week}">Month</button><button data-wk="1" aria-pressed="${week}">Week</button></div><button data-x aria-label="Close" class="x">${ic('close')}</button></div><div class="cols"><div class="grid ${week ? 'week' : ''}">${lines}</div><div class="agenda"><h2>${fmt(dayI, { weekday: 'long', day: 'numeric', month: 'long' })}</h2><ul>${L.length ? L.map((e, i) => html`<li><button data-ev="${i}" aria-expanded="${dayId === i}"><span>${at(e) ? at(e) + (e.ends ? '–' + e.ends.slice(11, 16) : '') : 'All day'}</span><b>${e.title}</b><em>${more(e)}</em></button>${e.repeats && ic('again')}${e.remind_minutes !== null && e.remind_minutes !== undefined && ic('bell')}</li>${dayId === i && (e.source === 'own' ? html`<li class="do">${e.repeats && html`<button class="link" data-gone="this">Remove this day</button>`}<button class="link" data-gone="all">${e.repeats ? 'Remove all of them' : 'Remove'}</button></li>` : html`<li class="none">${e.source === 'note' ? 'Change it in the school note, or tell Corvus.' : e.source === 'holiday' ? '' : 'It belongs to a shared calendar.'}</li>`)}`) : html`<li class="none">Nothing planned.</li>`}</ul><p class="path" id="calsay"></p><form id="plan"><input aria-label="Add to this day" title="Start with a time if it has one" placeholder="Write it down" autocomplete="off"></form></div></div>`);
  $('cal').on_ = L;
}
const openCal = i => { shut(); dayI = i; dayId = null; const a = dOf(0), b = dOf(i); month = (b.getUTCFullYear() - a.getUTCFullYear()) * 12 + b.getUTCMonth() - a.getUTCMonth(); $('cal').hidden = false; document.body.classList.add('cal'); return cal().then(() => $('cal').querySelector('.sel')?.focus({ preventScroll: true })); };
const unsaved = () => $('wtext') && $('wtext').value !== Made.content;
const leave = () => { if (unsaved() && !leave.told) { leave.told = true; setTimeout(() => { leave.told = false; }, 6000); return note('Your changes aren\'t saved yet. Close once more to leave without them'); } shut(); };
const shut = () => { $('cal').hidden = $('sheet').hidden = true; sheet.what = null; document.body.classList.remove('cal'); };
// "10 dentist", "10:30-11 dentist" or only words
function plan(q, d) {
  const m = q.match(/^(\d{1,2})(?:[:.](\d\d))?(?:\s*[-–]\s*(\d{1,2})(?:[:.](\d\d))?)?\s+(.+)/), z = (a, b) => a && +a < 24 && +(b ?? 0) < 60 ? `${iso(d)}T${a.padStart(2, '0')}:${b ?? '00'}` : null, a = m && z(m[1], m[2]), b = a && z(m[3], m[4]);
  return ask('day_add', a ? m[5] : q, a || iso(d), b && b > a ? b : null);
}

// ---- the other sheets: the talk, everything you can say, notes, settings
const KIND = { word: 'Word', powerpoint: 'PowerPoint', excel: 'Excel', page: 'Page' }; let Made = null;
const talkLines = L => L.length ? L.map(t => html`<div class="line ${t.who === 'you' ? 'me' : ''}">${t.who === 'you' ? html`<p>${t.text}</p>` : md(t.text)}</div>`) : html`<p class="path">Nothing found.</p>`;
async function sheet(what, more) {
  const el = $('sheet'), top = n => html`<div class="top"><h1>${n}</h1><button data-x aria-label="Close" class="x">${ic('close')}</button></div>`; let body;
  if (what === 'talk') { const L = await ask('talk'); body = html`${top('What was said')}<form id="find"><input aria-label="Search in the talk" placeholder="Search in the talk" autocomplete="off"></form><div class="long" id="talklog">${talkLines(L)}</div>`; }
  else if (what === 'commands') { const L = await ask('commands'); body = html`${top('Everything you can say')}<div class="long two">${L.map(g => html`<div class="g"><h2>${g.name}</h2>${g.say.map(s => html`<button data-put="${s.text}" title="${s.about}">${s.text}${!s.tried && html`<em>not tried on this PC yet</em>`}</button>`)}</div>`)}</div>`; }
  else if (what === 'news') body = html`${top('Today')}<div class="long">${todo(true).map(g => html`<h2>${g.name}</h2>${g.lines.map(x => html`<p>${x}</p>`)}`)}${Today.not_checked.map(n => html`<p class="path">${n.source}: ${n.why}</p>`)}</div><div class="row"><button class="go" data-look>Look again</button></div>`;
  else if (what === 'notes') body = html`${top(home(LOOK.sel).name)}<div class="long dir">${Project.notes.map((n, i) => html`<button data-open="${i}">${ic('book')}<b>${n.title}</b><span>${n.path.split('/').slice(0, -1).join(' / ')}</span></button>`)}</div>`;
  else if (what === 'change') { const c = await ask('change', more); body = html`${top('The change to Corvigilium')}${c.checked && html`<p class="path">The checker says: ${c.checked}</p>`}<div class="long"><pre>${c.diff.split('\n').map(l => html`<span class="${l[0] === '+' ? 'in' : l[0] === '-' ? 'out' : ''}">${l || ' '}</span>`)}</pre></div><div class="row"><button class="go" data-yes="${more}">Yes, put it in</button><button class="go" data-no="${more}">No</button></div>`; }
  else if (what === 'read') { const n = await ask('note', more.vault, more.path); body = html`${top(more.title)}<p class="path">${n.vault} / ${n.path}</p><div class="long read">${n.text.replace(/^---\r?\n[^]*?\n---\r?\n/, '').trim()}</div>`; }
  else if (what === 'models') {
    const M = await ask('memory'), open = typeof more === 'string' && more; body = html`${top('Models')}<div class="long">${[...groups()].map(([logo, L]) => html`${logo !== 'auto' && html`<h2>${MAKERS[logo] ?? logo}</h2>`}${L.map(m => html`<div class="mod"><button data-about="${m.id}" aria-expanded="${m.id === open}" aria-pressed="${m.id === Models.chosen}"><b>${called(m)}</b></button>${m.id === open && html`<p>${m.best}</p><p class="can${m.fits === false ? ' no' : ''}">${can(m)}</p>${m.id !== 'auto' && html`<button class="flip" data-learns="${m.id}" role="switch" aria-checked="${!M.quiet.includes(m.id)}"${M.grows ? '' : raw(' disabled')}><b>Adds to the memory</b><span></span></button>`}${m.id !== Models.chosen && html`<div class="row"><button class="go" data-pick="${m.id}">Use this one</button></div>`}`}</div>`)}`)}<p class="path">Click a model to see what it is good for. Speeds were measured on this PC.</p></div>`; }
  else if (what === 'memory') { const M = await ask('memory'); body = html`${top('What Corvus remembers')}<div class="long">${M.lines.length ? M.lines.map(x => html`<p>${x}</p>`) : html`<p class="path">Nothing yet. Say “remember that …”, or just talk.</p>`}${M.path && html`<p class="path">Change it in the note ${M.vault} / ${M.path}</p>`}</div>`; }
  else if (what === 'jobs') { const A = await ask('agents'), open = j => /^(waiting|running|paused|needs_you)$/.test(j.state), on = A.jobs.filter(open), loc = on.filter(j => j.local && j.says === 'running').length;
    const one = j => html`<div class="deed"><b>${nameOf(j.agent)}</b><p>${j.line}</p><span>${[home(homeId(j.project))?.name, `${j.model.split(':').slice(1).join(':')}, ${j.local ? 'on this PC' : 'with your Claude plan'}`, j.team && `Part of: ${j.team}`].filter(Boolean).join(' · ')}</span>${open(j) ? html`<div class="row">${j.held ? html`<button class="go" data-jobdo="go" data-job="${j.id}">Go on</button>` : j.state !== 'needs_you' && html`<button class="go" data-jobdo="pause" data-job="${j.id}">Pause</button>`}<button class="go" data-jobdo="stop" data-job="${j.id}">Stop</button></div><form id="tell" data-job="${j.id}"><input aria-label="Say something to the ${j.agent}" placeholder="Say something to the ${j.agent}" autocomplete="off"></form>` : j.answer && html`<p class="path">${j.answer.slice(0, 400)}</p>`}</div>`;
    body = html`${top('Agents')}<p class="path">Up to three at a time. Those on this PC share the graphics card${loc > 1 ? `, so the ${loc} running now take turns` : ', so they wait for each other when it is full'}.</p><div class="long">${on.length ? on.map(one) : html`<p class="path">Nobody is working right now. Say what should be done, and in which project.</p>`}${A.jobs.some(j => !open(j)) && html`<h2>Finished</h2>`}${A.jobs.filter(j => !open(j)).slice(0, 12).map(one)}</div>`; }
  else if (what === 'works') { const L = await ask('works'); body = html`${top('What I made')}<div class="long">${L.length ? L.map(w => html`<button class="flip" data-work="${w.id}"><b>${w.name}</b><span>${KIND[w.kind]}${w.versions > 1 ? `, ${w.versions} versions` : ''}${w.place ? `, ${w.place}` : ''}</span></button>`) : html`<p class="path">Nothing yet. Ask for a document, a presentation, a spreadsheet, a chart or a small app.</p>`}</div>`; }
  else if (what === 'work') { const W = await ask('work', more.id, more.n ?? null), last = W.versions.at(-1).n; Made = W;
    body = html`${top(W.name)}<div class="row"><button class="go" data-sheet="works">All of them</button>${W.versions.length > 1 && html`${W.n > 1 && html`<button class="go" data-work="${W.id}" data-n="${W.n - 1}">Older</button>`}${W.n < last && html`<button class="go" data-work="${W.id}" data-n="${W.n + 1}">Newer</button>`}<span class="path">Version ${W.n} of ${last}</span>`}${W.kind === 'page' && html`<button class="go" data-wedit>${more.edit ? 'Look at it' : 'Edit'}</button>${W.n < last && html`<button class="go" data-wback>Use this version</button>`}`}<button class="go" data-wsave>${W.kind === 'page' ? 'Save as a file' : 'Where is it?'}</button></div>
${more.edit ? html`<textarea id="wtext" aria-label="The page's code" spellcheck="false">${W.content}</textarea><div class="row"><button class="go" data-wkeep>Keep the change</button></div>` : W.kind === 'page' ? html`<iframe id="wpage" title="${W.name}" sandbox="allow-scripts" referrerpolicy="no-referrer"></iframe>` : html`<div class="long pages">${W.pictures.length ? W.pictures.map((p, i) => html`<img src="${p}" alt="Page ${i + 1}">`) : html`<p class="path">There are no pictures of this version.</p>`}</div>`}`; }
  else if (what === 'local') { const T = await ask('local_table'), HOW = { code: 'Yes, without a model', model: 'Yes', cloud: 'Better with Claude' }; body = html`${top('What works on this PC')}<div class="long"><p class="path">Tested ${T.tested}. Where no result stands, it is built and passes its own tests, but isn't measured with a real model.</p><table class="local"><tr><th></th><th>Works locally</th><th>Model</th><th>Result</th><th>Limits</th></tr>${T.rows.map(r => html`<tr><td>${r.what}</td><td>${r.missing ? 'Not now, its model is missing' : HOW[r.how]}</td><td>${r.model}</td><td>${r.result}</td><td>${r.limits}</td></tr>`)}</table></div>`; }
  else if (what === 'record') { const R = await ask('record', +more || 0); body = html`${top('What I did')}<div class="row"><button class="go" data-back="${R.back + 1}">Earlier</button>${R.back > 0 && html`<button class="go" data-back="${R.back - 1}">Later</button>`}</div><h2>${R.day}</h2><div class="long">${R.rows.length ? R.rows.map(r => html`<div class="deed"><b>${r.at.slice(11)}</b><p>${r.what}</p><span>${[r.why && `You said: ${r.why}`, r.model && `by ${r.model.split(':').slice(1).join(':')}`, r.kind === 'left the PC' && 'went out on the internet', r.undone && 'undone'].filter(Boolean).join(' · ')}</span>${r.undo && html`<button class="go" data-${raw(r.kind === 'job' ? 'undo' : 'takeback')}="${r.number}">Undo</button>`}</div>`) : html`<p class="path">Nothing on this day.</p>`}</div>`; }
  else if (what === 'better') { const B = await ask('how_well'), pct = x => x.count ? Math.round(100 * x.ok / x.count) + ' %' : '', nm = m => m === 'command' ? 'Without a model' : m.split(':').slice(1).join(':'); body = html`${top('How well it works')}<div class="long"><h2>The last 30 days</h2>${B.all.count ? html`<table><tr><th></th><th>Requests</th><th>Went well</th><th>Middle time</th></tr>${B.models.map(m => html`<tr><td>${nm(m.model)}</td><td>${m.count}</td><td>${pct(m)}</td><td>${m.middle} s</td></tr>`)}</table>` : html`<p class="path">Nothing to count yet.</p>`}<h2>What still fails this week</h2>${B.list.length ? B.list.map((g, i) => html`<div class="deed"><b>${g.count} ×</b><p>${i + 1}. ${g.title}</p><span>${g.say.map(s => `“${s}”`).join(' · ')}</span><span>What helps: ${g.fix}${g.test && `. Tested with ${g.test}`}</span>${g.kind !== 'yours' && html`<button class="go" data-put="fix number ${i + 1} on the list">Let an agent try</button>`}</div>`) : html`<p class="path">Nothing.</p>`}${Object.keys(B.tested).length > 0 && html`<h2>Tested on typical requests</h2><table><tr><th></th><th>Requests</th><th>Middle time</th><th>Done unasked</th></tr>${Object.entries(B.tested).map(([m, t]) => html`<tr><td>${m}</td><td>${t.good} of ${t.count}</td><td>${t.middle} s</td><td>${t.unasked}</td></tr>`)}</table>${Object.values(B.tested).some(t => t.takes_over) && html`<p class="path">Using the mouse in a window: ${Object.entries(B.tested).filter(([, t]) => t.takes_over).map(([m, t]) => `${m} ${t.takes_over}`).join(', ')} tasks.</p>`}`}</div>`; }
  else if (what === 'connect') { const C = await ask('connectors'); body = html`${top('Connectors')}<div class="long"><p class="path">An outside program that Corvus may use. Each one is off until you turn it on. Add only what you trust: it runs on your PC with your rights.</p>${C.map(c => html`<h2>${c.name}</h2><button class="flip" data-con="${c.on ? 'off' : 'on'}" data-of="${c.name}" role="switch" aria-checked="${c.on}"><b>${c.on ? 'On' : 'Off'}</b><span>${c.where}</span></button>${c.on && c.tools.map(t => t.looks ? html`<div class="flip tip"><b>${t.name}</b><span>${t.about} Only looks.</span></div>` : html`<button class="flip" data-con="${t.may ? 'not' : 'may'}" data-of="${c.name}" data-tool="${t.name}" role="switch" aria-checked="${t.may}"><b>${t.name}, without asking</b><span>${t.about}</span></button>`)}<button class="flip" data-con="remove" data-of="${c.name}"><b>Remove ${c.name}</b><span></span></button>`)}<h2>Add one</h2><form id="connect"><input aria-label="Name and address or command" placeholder="Name = its address, or the command that starts it" autocomplete="off"></form></div>`; }
  else if (what === 'set') { const H = await ask('helps_settings'), A = await ask('always_settings'), M = await ask('memory'), L = await ask('shared_calendars'), W = await ask('screen_settings'), flip = (at, n, about, on) => html`<button class="flip" ${raw(at)} role="switch" aria-checked="${!!on}"><b>${n}</b><span>${about}</span></button>`; body = html`${top('Settings')}<div class="long"><div class="flip tip"><b>The big C</b><span>Click it, or scroll down, for your universe. Hold it to talk, or hold Right Ctrl anywhere.</span></div>${flip('data-name', 'Listen for its name', 'Say “Corvus” without holding anything. Everything stays on this PC.', nameOn)}${flip(`data-grows="${M.grows ? 0 : 1}"`, 'Memory grows', 'Corvus keeps lasting things you tell it, and all models read them. Off: it only reads.', M.grows)}<button class="flip" data-sheet="memory"><b>See what it remembers</b><span></span></button><button class="flip" data-sheet="models"><b>Models</b><span>Click one to see what it is good for and whether this PC can handle it.</span></button>${flip('data-local', 'Local only', 'Nothing Corvus does itself leaves the PC. Claude and searches are off.', local)}
${W.there && html`<h2>Your screen</h2>${flip(`data-watch="${W.on ? 0 : 1}"`, 'See the window in front', `Corvus knows what “this” is. It keeps the text for ${W.hours} hours on this PC, and never pictures, passwords or private windows.`, W.on)}${flip(`data-shows="${W.claude ? 0 : 1}"`, 'Claude may see it too', 'Only for what you ask Claude. Off: it stays on this PC.', W.claude)}<button class="flip" data-unsee><b>Delete what it has seen</b><span>${W.rows ? `${W.rows} windows from the last day` : 'Nothing is kept now'}</span></button>`}
<h2>Helping</h2>${flip(`data-helps="morning" data-to="${H.morning ? '' : 1}"`, 'A morning overview', 'The first time you use the PC in a day: today, deadlines, what I finished.', H.morning)}${flip(`data-helps="evening" data-to="${H.evening ? '' : 1}"`, 'An evening overview', 'What was done, and what is still open.', H.evening)}<button class="flip" data-helps="most" data-to="${(H.most + 1) % 6}"><b>Interruptions a day: ${H.most}</b><span>At most, and only for something with a time limit. Never in a game or a call. Click to change.</span></button>${H.off.map(k => html`<button class="flip" data-helps="again" data-to="${k.kind}"><b>Suggest again: ${k.name.toLowerCase()}</b><span>You said “never this” twice.</span></button>`)}${H.watches.map(w => html`<button class="flip" data-helps="stop watching" data-to="${w.id}"><b>Stop watching: ${w.what}</b><span>${w.until}</span></button>`)}${H.offers.map(o => html`<div class="flip tip"><b>${o.text}</b><span class="three"><button data-offer="${o.id}" data-word="good">Good</button><button data-offer="${o.id}" data-word="not now">Not now</button><button data-offer="${o.id}" data-word="never">Never this</button></span></div>`)}
<h2>Always there</h2>${flip(`data-always="starts" data-to="${A.starts ? '' : 1}"`, 'Start with Windows', 'Only the sign by the clock. The window opens when you ask for it.', A.starts)}<button class="flip" data-sheet="record"><b>What did you do today?</b><span>Everything it did, why, by which model, and undo.</span></button><button class="flip" data-sheet="local"><b>What works on this PC</b><span>Without Claude: which model, how well, and the limits.</span></button><button class="flip" data-sheet="works"><b>What I made</b><span>Documents, pages and small apps, with older versions.</span></button><button class="flip" data-code="1"><b>Code</b><span>Your projects in a window of their own: files, search, changes, GitHub and a terminal.</span></button><button class="flip" data-sheet="jobs"><b>Agents</b><span>Who is working on what. Pause, stop or say something to one.</span></button><button class="flip" data-sheet="better"><b>How well does it work?</b><span>Real numbers, and what still fails.</span></button><button class="flip" data-always="now"><b>Make a backup now</b><span>${A.problem || (A.last ? `The last one is from ${A.last}, ${A.mb} MB, and was tested` : 'There is none yet')}</span></button><button class="flip" data-always="folder"><b>Where backups go</b><span>${A.folder}</span></button><button class="flip" data-sheet="connect"><b>Connectors</b><span>Outside programs that Corvus may use.</span></button>
<h2>Calendars</h2>${L.map(c => html`<button class="flip" data-unshare="${c.name}"><b>Remove ${c.name}</b><span>${c.problem || 'A shared calendar'}</span></button>`)}<form id="share"><input aria-label="A calendar link" placeholder="Paste a calendar link that ends in .ics" autocomplete="off"></form><button class="flip" data-save><b>Save my calendar as a file</b><span></span></button><h2>Look</h2><button class="flip" data-plain><b>Use the plain page</b><span>The same app without the moving dots. It is easier on the PC.</span></button><h2>The app</h2><button class="flip" data-end="restart"><b>Restart</b><span>Version ${version}</span></button><button class="flip" data-end="quit"><b>Quit</b><span>The X only hides the app, so it can remind you and hear you.</span></button></div>`; }
  const again = sheet.what === what; if (!again) shut(); sheet.what = what; put(el, body); el.hidden = false; el.className = what; document.body.classList.add('cal'); if ($('wpage')) $('wpage').srcdoc = Made.page; if (what === 'talk') $('talklog').scrollTop = 1e9;
  if (!again) el.querySelector('.x').focus({ preventScroll: true });
}

// ---- models. Every mark is framed around its own middle, so they all look equally big and sit on one line.
const mark = logo => { if (logo === 'auto') return raw('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12h5c4 0 3-6 8-6h4M8 12c4 0 3 6 8 6h4M17.5 3L21 6l-3.5 3M17.5 15l3.5 3-3.5 3"/></svg>'); const f = FRAME[logo], art = ICONS[logo === 'openai' ? 'codex' : logo]; if (!f || !art) return raw('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="8"/></svg>'); const [x, y, z, l] = f; return raw(`<svg viewBox="${x - z / 2} ${y - z / 2} ${z} ${z}" fill="currentColor" fill-rule="evenodd" aria-hidden="true"${l ? ` stroke="currentColor" stroke-width="${l}" stroke-linejoin="round"` : ''}>${art}</svg>`); };
let picking = null, wakingUp = false, lastBy = '';
const groups = () => { const g = new Map(); for (const m of Models.models) g.set(m.logo, [...(g.get(m.logo) ?? []), m]); return g; }, chosen = () => Models.models.find(m => m.id === Models.chosen), able = L => L.some(m => m.ready);
const called = m => m.label ? m.version === 'Newest' ? `${m.label}, the newest` : m.label : m.name.replace(/^.*\//, '').replace(/-GGUF\b/i, '');  // without the address it was fetched from
const about = m => [m.where === 'local' ? 'on this PC' : m.why_not, m.note].filter(Boolean).join(', ');
const can = m => m.id === 'auto' ? 'Uses what this PC can handle' : m.where !== 'local' ? 'Runs at Claude, so it needs the internet' : [m.fits === false ? (m.note || 'slower').replace(/^./, x => x.toUpperCase()) : m.fits ? 'Runs well on this PC' : 'On this PC', m.speed && `about ${Math.round(m.speed * 45)} words a minute`, `${m.size_gb} GB`, m.sees && 'sees pictures'].filter(Boolean).join(', ');
const stay = m => { if (!m) return put($('stay'), html`<b>${Models.problems[0] ?? 'No model chosen'}</b>`); if (m.id === 'auto') return put($('stay'), html`<b>Auto</b>${lastBy ? 'used ' + lastBy : 'picks the best model'}`); put($('stay'), html`${m.where === 'local' && ic('lock')}<b>${called(m)}</b>${m === chosen() && wakingUp ? 'waking up' : about(m)}`); };
function models() {
  const G = groups(), now = chosen(); put($('models'), [...G].map(([logo, L]) => html`<button data-m="${logo}" class="${able(L) ? '' : 'off'}" aria-pressed="${logo === now?.logo}" aria-expanded="${logo === picking}" aria-label="${MAKERS[logo] ?? logo}" title="${logo === 'auto' ? 'Auto' : MAKERS[logo] ?? logo}">${mark(logo)}</button>`)); stay(now);
  const L = G.get(picking), el = $('pick'); el.hidden = !L; $('stay').style.visibility = L ? 'hidden' : ''; if (L) put(el, html`<h2>${MAKERS[picking] ?? picking}</h2>${L[0].family ? html`${[...new Set(L.map(m => m.family))].map(f => html`<div class="fam" role="group" aria-label="${f}"><b>${f}</b><div>${L.filter(m => m.family === f).map(m => html`<button data-pick="${m.id}" aria-pressed="${m === now}" aria-label="${called(m)}">${m.version}</button>`)}</div></div>`)}${!able(L) && html`<p>Choose one to sign in</p>`}` : L.map(m => html`<button data-pick="${m.id}" aria-pressed="${m === now}"><b>${called(m)}</b><span>${m.ready ? about(m) : m.why_not}</span>${m === now && ic('check')}</button>`)}`);
}
async function loadModels() { Models = await ask('models'); models(); }
async function wakeModel() { const t = setTimeout(() => { wakingUp = true; stay(chosen()); }, 700); try { await ask('wake'); } catch { } clearTimeout(t); wakingUp = false; await loadModels().catch(() => {}); }
async function choose(id) {
  clearTimeout(hoverT); const m = Models.models.find(m => m.id === id); picking = null;
  try { if (!m.ready && m.logo === 'claude') { note(await ask('sign_in')); } await ask('choose_model', id); } catch (e) { quiet(e); }
  await loadModels(); if (sheet.what === 'models') sheet('models', id).catch(quiet); wakeModel();
}
// Resting the mouse on a maker opens its versions. The list waits a moment before it closes, so the way down to it isn't a race.
let hoverT = 0; const hoverOn = (logo, wait) => { clearTimeout(hoverT); hoverT = setTimeout(() => { if (picking === logo) return; picking = logo; models(); }, wait); };
$('models').onpointerover = e => { const b = e.target.closest('button'); if (b && e.pointerType === 'mouse') { const L = groups().get(b.dataset.m); stay(L.find(m => m === chosen()) ?? L.find(m => m.ready) ?? L[0]); hoverOn(b.dataset.m, picking ? 90 : 160); } };
$('models').onpointerleave = e => { stay(chosen()); if (e.pointerType === 'mouse') hoverOn(null, 450); };
$('pick').onpointerenter = () => clearTimeout(hoverT); $('pick').onpointerleave = e => { if (e.pointerType === 'mouse' && !$('pick').contains(document.activeElement)) hoverOn(null, 450); };

const all = () => { dash(); place(); where(); if (inUni) fill(); };

// ---- what is going on
// Who is seen in the universe: each agent, one more for each further job of the same kind, and the helpers that read right now.
const cast = () => { const own = new Set(HUB.agents.map(a => a.job)), team = j => j?.team ? `team ${j.team}` : '';
  return [...HUB.agents.map(a => ({ id: a.id, name: a.name, at: a.at, goal: a.goal || '', shape: signs(a.icon), group: a.group, of: HUB.crews.find(g => g.id === a.group)?.name ?? '', team: team(Work.find(j => j.job === a.job)) })),
    ...Work.filter(j => !own.has(j.job) && home(homeId(j.project))).map(j => { const a = HUB.agents.find(a => a.id === j.agent); return a && { id: `${a.id} ${j.job}`, name: a.name, at: homeId(j.project), goal: j.goal, shape: signs(a.icon), group: a.group, team: team(j) }; }).filter(Boolean),
    ...Crew.map((c, i) => ({ id: `reader ${i}`, name: c.works ? 'Reads now' : 'Waits to read', at: null, goal: c.part, shape: signs('find'), group: 'readers', reads: true, dim: !c.works }))]; };
function people() { for (const a of HUB.agents) { const j = Work.find(j => j.agent === a.id && home(homeId(j.project))); a.at = j ? homeId(j.project) : null; a.job = j?.job; a.goal = j?.goal; } }
function live(list) { for (const h of list) { const id = homeId(h.id); let old = home(id); if (!old) { old = homeOf(h); if (!building(old.b)) continue; HUB.homes.push(old); } Object.assign(old, liveOf(h)); } }
async function look() { const b = await ask('begin'); live(b.homes); Work = b.working; people(); fresh = b.fresh; await Promise.all([loadToday(), loadDays()]); if (Project) await loadProject(Project.id).catch(() => {}); all(); }
async function loadToday(again) { Today = await ask('today', !!again); }
async function loadProject(id) { const p = await ask('project', id); if (home(LOOK.sel)?.project === id) Project = p; }

const out = () => { if (!inUni) level([]); else if (!Uni.up()) space(false); };

// ---- the universe. Its file is loaded the first time it is opened, and it is neither moved nor drawn while it is closed.
let uniFile = null;
const signs = i => Room.shape(i, pathsOf(i), solid(i), boxOf(i));
function fill() {
  const T_ = new Map(todo(true).filter(g => g.h).map(g => [g.h, g.lines])), leaf = h => ({ id: h.id, name: h.name, means: h.means, icon: h.icon, kids: [], state: h.state, open: true, shape: signs(h.icon), tasks: [...Today.asks.filter(a => homeId(a.project) === h.id).map(a => a.question), ...(T_.get(h.id) ?? [])] });
  const tree = x => x.b && x.project ? leaf(x) : { id: x.id, name: x.name, means: x.means, icon: x.icon, shape: signs(x.icon), kids: kids(x.id).filter(k => k.project || named(k.id)).map(tree).filter(k => k.open || k.kids.length) };
  const [hub, ...rest] = [...HUB.buildings].sort((a, b) => (b.id === 'hub') - (a.id === 'hub')).map(tree); hub.kids.push(...rest.filter(b => b.kids.length)); const fresh = Uni.build(hub, cast()); Uni.card(); return fresh;
}
async function space(v, id) {
  if (v) { uniFile ??= script('spatium.js').then(() => Uni.begin({ html, put, ic })); await uniFile; shut(); fill(); Uni.size(); }
  if (v === inUni) { if (v && id) Uni.visit(id); return; } inUni = v; document.body.classList.toggle('space', v); if (v) { $('q').blur(); Uni.visit(id ?? 'hub', !uni); } else Uni.still(); showReply(); wake();
}
document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (picking && !e.target.closest('#models,#pick')) { picking = null; models(); } if (e.target.id === 'dash' && !inUni) { aim(e); if (Room.over(ray)) space(true).catch(quiet); } if (!b) return; const d = b.dataset, h = home(LOOK.sel);
  if (d.crew && moved >= 6 && e.detail) { } else if (d.crew) { const a = HUB.agents.find(a => a.id === d.crew); if (!a || a.at) sheet('jobs').catch(quiet); else { $('q').value = `ask the ${a.id} to `; $('q').focus(); } }
  else if (d.trail) level(trail.slice(0, +d.trail));
  else if (d.star) { if (moved < 6 || !e.detail) { away(); Uni.visit(d.star); } } else if (d.land) { space(false); page(d.land); } else if (b.id === 'fly') space(true).catch(quiet);
  else if (b.id === 'brand') { shut(); space(false); level([]); } else if (d.win) ask('window_do', d.win).catch(quiet); else if (b.id === 'stop') { ask('stop').catch(quiet); } else if (b.id === 'update') { b.disabled = true; ask('restart').catch(e => { b.disabled = false; quiet(e); }); }
  else if ('x' in d) leave(); else if (d.sheet) (sheet.what === d.sheet ? shut() : sheet(d.sheet).catch(quiet));
  else if ('cal' in d) openCal(+d.cal || 0); else if (d.day) { dayI = +d.day; dayId = null; drawCal(); document.querySelector('.day.sel')?.focus({ preventScroll: true }); }
  else if (d.mo) { const n = +d.mo; dayId = null; if (!n) { dayI = 0; month = 0; } else if (week) dayI += n * 7; else { month += n; const t = new Date(day0); dayI = month ? Math.round((Date.UTC(t.getUTCFullYear(), t.getUTCMonth() + month, 1) - day0) / 864e5) : 0; } cal(); } else if ('wk' in d) { week = !!d.wk; dayId = null; if (!week) openCal(dayI); else cal(); }
  else if (d.ev) { dayId = dayId === +d.ev ? null : +d.ev; drawCal(); } else if (d.gone) { const x = $('cal').on_[dayId]; dayId = null; ask('day_remove', x.uid, d.gone === 'this' ? x.original : null).then(refreshDays).then(() => put($('calsay'), html`Removed ${x.title}. <button class="link" data-dayundo>Undo</button>`)).catch(quiet); }
  else if ('copy' in d) { const ok = copy(answerNow?.text ?? ''); b.textContent = ok ? 'Copied' : 'It could not be copied'; setTimeout(() => { if (b.isConnected) b.textContent = 'Copy'; }, 1800); } else if ('again' in d) say(answerNow.asked);
  else if (d.code) SHOW.code();
  else if (d.jobdo) { b.disabled = true; ask('job_do', d.jobdo, +d.job).then(() => look()).then(() => sheet('jobs')).catch(quiet); }
  else if (d.work) sheet('work', { id: +d.work, n: +d.n || null }).catch(quiet); else if ('wedit' in d) (unsaved() ? ask('work_edit', Made.id, $('wtext').value).then(() => sheet('work', { id: Made.id })) : sheet('work', { id: Made.id, n: Made.n, edit: !$('wtext') })).catch(quiet);
  else if ('wkeep' in d || 'wback' in d) ask('work_edit', Made.id, 'wkeep' in d ? $('wtext').value : Made.content).then(() => sheet('work', { id: Made.id })).catch(quiet); else if ('wsave' in d) ask('work_save', Made.id, Made.n).then(p => note(p)).catch(quiet);
  else if ('dayundo' in d) ask('day_undo').then(refreshDays).catch(quiet);
  else if (d.change) sheet('change', +d.change).catch(quiet);
  else if (d.yes || d.no) { b.disabled = true; if (sheet.what === 'change') shut(); ask('answer', +(d.yes || d.no), !!d.yes).then(r => { if (r) reply({ text: r }); }).catch(quiet).finally(() => look().catch(quiet)); }
  else if (d.undo) { b.disabled = true; ask('undo_job', +d.undo).then(r => { note(`Put back ${r.back.length} file${r.back.length === 1 ? '' : 's'}` + (r.left.length ? `. Left alone, because they were changed later: ${r.left.join(', ')}` : '')); if (sheet.what === 'record') return sheet('record'); }).catch(quiet).finally(() => look().catch(quiet)); }
  else if (d.h) page(d.h);
  else if (d.m) { clearTimeout(hoverT); picking = picking === d.m && !b.matches(':hover') ? null : d.m; models(); document.querySelector(`#models [aria-expanded=true]`)?.focus({ preventScroll: true }); } else if (d.pick) choose(d.pick);
  else if (d.wake) { goalFor = goalFor?.agent === d.wake ? null : { home: h.id, agent: d.wake }; where(); }
  else if (d.send) { const agent = LOOK.who; page(d.send); goalFor = { home: d.send, agent }; where(); }
  else if (d.who) { const a = HUB.agents.find(a => a.id === d.who); if (a.at) page(a.at); else { LOOK.who = LOOK.who === a.id ? null : a.id; where(); } }
  else if (d.pause) { b.disabled = true; ask('pause', d.pause, home(homeId(d.pause)).state !== 'paused').then(note).catch(quiet).finally(() => look().catch(quiet)); }
  else if (d.job) sheet('jobs').catch(quiet);
  else if (d.open) sheet('read', Project.notes[+d.open]).catch(quiet);
  else if (d.put) { shut(); const at = d.put.indexOf('{'); $('q').value = d.put; $('q').focus(); if (at >= 0) $('q').setSelectionRange(at, d.put.indexOf('}') + 1); }
  else if (d.choice) { const r = answerNow, c = r.choices[+d.choice]; say(r.whole ? c : r.lead ? `${r.lead} ${c}` : /^use |^switch /i.test(r.asked) ? `use ${c}` : `${r.asked.split(' ')[0]} ${c}`); }
  else if ('claude' in d) say(answerNow.asked, 'ask_claude');
  else if ('hide' in d) { answerNow = null; $('said').textContent = ''; showReply(); }
  else if (d.end) ask(d.end).catch(quiet); else if (d.learns) ask('memory_set', b.getAttribute('aria-checked') !== 'true', d.learns).then(() => sheet('models', d.learns)).catch(quiet); else if (d.about) sheet('models', b.getAttribute('aria-expanded') === 'true' ? '' : d.about).catch(quiet); else if (d.grows) ask('memory_set', d.grows === '1').then(() => sheet('set')).catch(quiet);
  else if ('name' in d) ask('talk_name', !nameOn).then(() => { nameOn = !nameOn; return sheet('set'); }).catch(quiet); else if ('local' in d) ask('local_only', !local).then(() => { local = !local; return sheet('set'); }).catch(quiet);
  else if (d.watch) ask('screen_set', 'watch', d.watch === '1').then(() => sheet('set')).catch(quiet); else if (d.shows) ask('screen_set', 'claude', d.shows === '1').then(() => sheet('set')).catch(quiet); else if ('unsee' in d) sure(b) && ask('screen_set', 'delete').then(() => sheet('set')).catch(quiet);
  else if (d.helps) ask('helps_set', d.helps, /^\d+$/.test(d.to) && !['morning', 'evening'].includes(d.helps) ? +d.to : d.helps === 'again' ? d.to : !!d.to).then(() => sheet('set')).catch(quiet); else if (d.offer) ask('offer_answer', +d.offer, d.word).then(t => { note(t); return sheet('set'); }).catch(quiet);
  else if (d.always) { b.disabled = true; if (d.always === 'now') b.querySelector('span').textContent = 'Making it and trying it out'; ask('always_set', d.always, !!d.to).then(() => sheet('set')).catch(e => { b.disabled = false; quiet(e); }); } else if (d.back) sheet('record', d.back).catch(quiet); else if (d.takeback) { b.disabled = true; ask('record_undo', +d.takeback).then(t => { note(t); return sheet('record'); }).then(refreshDays).catch(quiet); }
  else if (d.con === 'remove' && !sure(b)) { } else if (d.con) { b.disabled = true; ask('connector_set', d.con, d.of, null, d.tool ?? '').then(() => sheet('connect')).catch(e => { b.disabled = false; quiet(e); }); }
  else if (d.unshare) sure(b) && ask('share_remove', d.unshare).then(() => sheet('set')).then(loadDays).then(dash).catch(quiet); else if ('save' in d) ask('calendar_save').then(p => p && (b.querySelector('span').textContent = `Saved in ${p}`)).catch(quiet);
  else if ('term' in d) SHOW.terminal(); else if ('plain' in d) ask('set_look', 'plain').then(plain).catch(quiet); else if ('look' in d) { b.disabled = true; loadToday(true).then(() => { dash(); return sheet('news'); }).catch(quiet); }
  wake();
});
const refreshDays = () => Promise.all([loadDays(), $('cal').hidden ? null : cal()]).then(dash);
document.addEventListener('submit', e => {
  e.preventDefault(); const i = e.target.querySelector('input:not([type=file])'), q = i.value.trim(); const id = e.target.id; if (!q && id !== 'find' && !(id === 'ask' && Files.length)) return;
  if (id === 'ask' && Files.some(f => f.busy)) return note('One moment, a file is still being read'); if (id === 'ask' && busy && !/^\W*stop\W*$/i.test(q)) { $('hint').textContent = 'One moment, or press stop'; return; }
  const quiet = e => { if (!i.value) i.value = q; note(e.message); }; if (id !== 'find') i.value = ''; // what was written comes back when it didn't work
  if (id === 'add') plan(q, 0).then(refreshDays).then(() => $('add').querySelector('input').focus()).catch(quiet);
  else if (id === 'plan') plan(q, dayI).then(refreshDays).then(() => $('plan').firstChild.focus()).catch(quiet);
  else if (id === 'share') ask('share_add', '', q).then(n => { note(`${n} entries are in the calendar`); return Promise.all([sheet('set'), refreshDays()]); }).catch(quiet);
  else if (id === 'connect') { const [n, ...how] = q.split('='); ask('connector_set', 'add', n.trim(), how.join('=').trim()).then(() => sheet('connect')).catch(e => { i.value = q; quiet(e); }); }
  else if (id === 'find') (q ? ask('talk_find', q).then(L => put($('talklog'), html`<p class="path">${L.length} with “${q}”</p>${talkLines(L)}`)) : ask('talk').then(L => { put($('talklog'), html`${talkLines(L)}`); $('talklog').scrollTop = 1e9; })).catch(quiet);
  else if (id === 'tell') ask('job_do', 'tell', +e.target.dataset.job, q).then(note).catch(quiet);
  else if (id === 'goal') { const g = goalFor; ask('order', g.agent, home(g.home).project, q).then(() => { goalFor = null; return look(); }).catch(quiet); }
  else say(q);
});

// ---- talking
const SHOW = { universe: () => space(true), calendar: () => refreshDays().then(() => openCal(0)), commands: () => sheet('commands'), today: () => { shut(); space(false); level([]); return look(); }, dashboard: () => { shut(); space(false); level([]); }, set: () => sheet('set'), models: () => sheet('models'), memory: () => sheet('memory'), talk: () => sheet('talk'), record: () => sheet('record'), jobs: () => sheet('jobs'), works: () => sheet('works'), code: () => ask('code_open').catch(quiet), terminal: () => ask('code_open', true).catch(quiet), better: () => sheet('better'), back: () => $('cal').hidden && $('sheet').hidden ? out() : shut() };
async function follow(r) {
  if (r.by && r.by !== 'command') { lastBy = r.by.split(':').slice(1).join(':'); if (Models.chosen === 'auto') stay(chosen()); }
  if (r.ask) await look(); const s = r.show; if (!s) return;
  if (inUni && (s.level || s.project)) return Uni.visit(s.level ? (s.level === 'corvus' ? 'hub' : s.level) : homeId(s.project));
  if (s.level) { const id = s.level === 'corvus' ? 'hub' : s.level, up = []; for (let g = named(id); g; g = named(g.parent ?? g.b)) up.unshift(g.id); shut(); level(up); }
  if (s.window) await ask('window_do', s.window); if (s.page) await SHOW[s.page]?.(); if (s.model) await loadModels(); if (s.read) await sheet('read', s.read); if (s.work) await sheet('work', { id: s.work }); if (s.project && home(homeId(s.project))) { shut(); page(homeId(s.project)); } if ('local_only' in s) local = s.local_only;
}
function reply(r) { answerNow = r; if (r.number) saidN = Math.max(saidN, r.number); if (r.asked) $('said').textContent = r.asked; showReply(true); follow(r).catch(quiet); }
const away = () => { if (!busy && answerNow) { answerNow = null; showReply(); } }; // an old answer doesn't follow along
let toastT = 0; // over an open sheet or calendar, where the middle of the dashboard can't be seen
const note = text => { if ($('cal').hidden && $('sheet').hidden) { answerNow = { text }; showReply(true); return; } $('toast').textContent = text; $('toast').hidden = false; clearTimeout(toastT); toastT = setTimeout(() => { $('toast').hidden = true; }, 3000 + text.length * 60); };
$('toast').onclick = () => { $('toast').hidden = true; };
// what can't be taken back asks for a second press on the same button
const sure = b => { if (b.dataset.sure) return true; const t = b.querySelector('b') ?? b, was = t.textContent; b.dataset.sure = 1; t.textContent = 'Press again to be sure'; setTimeout(() => { delete b.dataset.sure; if (t.isConnected) t.textContent = was; }, 4000); return false; };
// On the dashboard the answer is in the middle. In the universe it is a small box above the field.
// ---- the few marks that models write: headings, lists, tables, code, bold. Everything is escaped by html``
const inline = t => t.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/).map(x => /^\*\*.+\*\*$/.test(x) ? html`<b>${x.slice(2, -2)}</b>` : /^`.+`$/.test(x) ? html`<code>${x.slice(1, -1)}</code>` : x);
function md(text) {
  const out = [], L = text.split('\n'); let i = 0; const cells = x => x.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
  while (i < L.length) {
    const x = L[i]; let m;
    if (/^\s*```/.test(x)) { const c = []; i++; while (i < L.length && !/^\s*```/.test(L[i])) c.push(L[i++]); i++; out.push(html`<pre><code>${c.join('\n')}</code></pre>`); }
    else if (m = x.match(/^#{1,4} +(.+)/)) { out.push(html`<h3>${inline(m[1])}</h3>`); i++; }
    else if (/^\s*\|.*\|/.test(x) && /^[\s|:-]+$/.test(L[i + 1] ?? '')) { const head = cells(x), rows = []; i += 2; while (i < L.length && /^\s*\|/.test(L[i])) rows.push(cells(L[i++])); out.push(html`<table><tr>${head.map(c => html`<th>${inline(c)}</th>`)}</tr>${rows.map(r => html`<tr>${r.map(c => html`<td>${inline(c)}</td>`)}</tr>`)}</table>`); }
    else if (/^\s*(?:[-*•]|\d+[.)]) +/.test(x)) { const n = /^\s*\d/.test(x), start = n ? parseInt(x) : 1, c = []; while (i < L.length && (n ? /^\s*\d+[.)] +/ : /^\s*[-*•] +/).test(L[i])) c.push(L[i++].replace(/^\s*(?:[-*•]|\d+[.)]) +/, '')); const li = c.map(t => html`<li>${inline(t)}</li>`); out.push(n ? html`<ol start="${start}">${li}</ol>` : html`<ul>${li}</ul>`); }
    else if (!x.trim()) i++;
    else { const c = []; while (i < L.length && L[i].trim() && (!c.length || !/^\s*(?:```|#{1,4} |[-*•] |\d+[.)] |\|)/.test(L[i]))) c.push(L[i++]); out.push(html`<p>${inline(c.join('\n'))}</p>`); }
  }
  return out;
}
const MARKS = /\*\*|`|^\s*(?:#{1,4} |[-*•] |\d+[.)] |\|)/m;
function copy(text) { const t = document.createElement('textarea'); t.value = text; document.body.append(t); t.select(); const ok = document.execCommand('copy'); t.remove(); return ok; }
function showReply(grow) {
  const r = answerNow, box = $('reply'), words = r && (grow && r.text.length < 400 && !MARKS.test(r.text) ? html`<p>${r.text.split(/(?<=\s)/).map((w, i) => html`<i style="animation-delay:${Math.min(i * .05, 2.5).toFixed(2)}s">${w}</i>`)}</p>` : md(r.text || 'Done'));
  const more = r && html`${(r.choices ?? []).length > 0 && html`<div class="row">${r.choices.map((c, i) => html`<button class="go" data-choice="${i}">${c}</button>`)}</div>`}${r.needs_claude && html`<div class="row"><button class="go" data-claude>Ask Claude</button></div>`}${r.why && html`<div class="source">Auto used ${r.by.split(':').slice(1).join(':')}: ${r.why}</div>`}${r.source && html`<div class="source">${r.source}</div>`}${r.by && r.by !== 'command' && !r.ask && html`<div class="tools"><button class="link" data-copy>Copy</button>${r.asked && html`<button class="link" data-again>Try again</button>`}</div>`}`;
  put($('answer'), r && !inUni ? html`<div class="a">${words}</div>${more}` : ''); $('answer').classList.toggle('long', !!r && (r.text.length > 260 || MARKS.test(r.text)));
  box.hidden = !(r && inUni); put(box, r && inUni ? html`<div class="x">${sym('data-hide', 'close', 'Close')}</div><div class="a">${words}</div>${more}` : ''); wake();
}
// ---- files that go with the next message: paste, drag and drop, or the button
let Files = [], lastAsked = '';
const showFiles = () => { $('files').hidden = !Files.length; put($('files'), html`${Files.map((f, i) => html`<div class="file${f.ok === false ? ' bad' : ''}" title="${f.missing?.join('. ') || (f.text ?? '').slice(0, 300)}">${f.pic && html`<img src="${f.pic}" alt="">`}<b>${f.name}</b><span>${f.busy ? 'Reading' : f.ok === false ? f.missing?.[0] || 'It could not be read' : f.missing?.length ? 'Partly read' : f.kind}</span>${!f.busy && html`<button type="button" data-flocal="${i}" aria-pressed="${!!f.local_only}" title="Local only files never go to Claude">${f.local_only ? 'Local only' : 'May go to Claude'}</button><button type="button" data-fdrop="${i}" aria-label="Remove ${f.name}">${ic('close')}</button>`}</div>`)}`); };
async function addFiles(list) {
  for (const x of [...list].slice(0, 10)) {
    if (x.size > 4e7) { note(`${x.name} is larger than 40 MB, so I can't take it here`); continue; }
    const f = { name: x.name || 'picture.png', busy: true }; Files.push(f); showFiles();
    try { const url = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(x); });
      Object.assign(f, await ask('file_add', f.name, url.slice(url.indexOf(',') + 1), false), { busy: false }); if (f.kind === 'image' && x.size < 8e6) f.pic = url;
    } catch (e) { Files = Files.filter(y => y !== f); quiet(e); }
    showFiles();
  }
}
$('q').addEventListener('keydown', e => { if (e.key === 'ArrowUp' && !$('q').value && lastAsked) { e.preventDefault(); $('q').value = lastAsked; } }); // the last message, to change it
$('clip').onclick = () => $('file').click(); $('file').onchange = e => { addFiles(e.target.files); e.target.value = ''; };
document.addEventListener('paste', e => { if (e.clipboardData.files.length) { e.preventDefault(); addFiles(e.clipboardData.files); } });
document.addEventListener('dragover', e => { if ([...e.dataTransfer.types].includes('Files')) { e.preventDefault(); $('ask').classList.add('over'); } });
document.addEventListener('dragleave', e => { if (!e.relatedTarget) $('ask').classList.remove('over'); });
document.addEventListener('drop', e => { if (![...e.dataTransfer.types].includes('Files')) return; e.preventDefault(); $('ask').classList.remove('over'); addFiles(e.dataTransfer.files); });
$('files').onclick = e => { const b = e.target.closest('button'); if (!b) return; const i = +(b.dataset.flocal ?? b.dataset.fdrop), f = Files[i];
  if (b.dataset.fdrop) { Files.splice(i, 1); showFiles(); ask('file_drop', f.id).catch(quiet); } else ask('file_local', f.id, !f.local_only).then(v => { f.local_only = v; showFiles(); }).catch(quiet); };
async function say(text, how = 'hear') {
  if (Files.some(f => f.busy)) return note('One moment, a file is still being read');
  const sent = how === 'hear' ? Files.map(f => f.id) : []; if (sent.length) { Files = []; showFiles(); }
  lastAsked = text; shut(); busy = true; answerNow = null; $('said').textContent = text; showReply(); face();
  try { reply({ ...await (sent.length ? ask(how, text, sent) : ask(how, text)), asked: text }); } catch (e) { quiet(e); }
  busy = false; face();
}
const face = () => { const s = busy ? 'thinking' : state; const now_ = busy || s === 'thinking' || s === 'speaking'; $('stop').hidden = !(now_ || Work.length); $('stop').title = !Work.length ? 'Stop this answer' : now_ ? 'Stop this answer and all agents' : 'Stop all agents'; $('stop').setAttribute('aria-label', $('stop').title); $('hint').textContent = { listening: 'Listening', thinking: 'Thinking', speaking: '' }[s] ?? ''; $('talk').classList.toggle('on', s === 'listening'); wake(); };
const hold = v => { if (held === v) return; held = v; if (v) { $('said').textContent = ''; answerNow = null; showReply(); state = 'listening'; face(); ask('talk_start').catch(e => { held = false; state = 'ready'; face(); quiet(e); }); } else { busy = true; state = 'thinking'; face(); ask('talk_stop').then(r => { if (r) reply({ ...r, asked: r.heard }); }).catch(quiet).finally(() => { busy = false; state = 'ready'; face(); }); } };
const K = $('talk'); K.onpointerdown = e => { K.setPointerCapture(e.pointerId); hold(true); }; K.onpointerup = K.onpointercancel = K.onblur = () => hold(false); K.onkeydown = e => { if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) { e.preventDefault(); hold(true); } }; K.onkeyup = () => hold(false);

// ---- news from the app, once a second
async function news() {
  if (!document.hidden) try {
    const n = await ask('newer', lastEvent); nameOn = n.voice.name; if (JSON.stringify(n.crew) !== JSON.stringify(Crew)) { Crew = n.crew; if (inUni) fill(); } $('update').hidden = !n.update; $('sees').hidden = !n.sees; $('hears').hidden = !n.voice.hears; version = n.version; if (busy) { if (n.step) $('hint').textContent = n.step; if (n.writing) { put($('answer'), html`<div class="a">${md(n.writing)}</div>`); $('answer').classList.toggle('long', n.writing.length > 260 || MARKS.test(n.writing)); } } local = n.local_only; bad = 0;
    if (!held && !busy && state !== n.voice.state) { state = n.voice.state; face(); }
    if (n.voice.so_far && !busy) { answerNow = null; $('said').textContent = n.voice.so_far; showReply(); } // the words while they are said
    if (n.spoken && spokenN !== null && n.spoken.n !== spokenN && !busy) reply({ ...n.spoken.reply, asked: n.spoken.heard }); // said with the key, or by its name
    else if (n.said > saidN && saidN && !busy && !held) { const t = (await ask('talk')).at(-1); if (t?.who === 'corvus') note(t.text); refreshDays(); }
    spokenN = n.spoken?.n ?? 0; saidN = Math.max(saidN, n.said);
    if (n.events.length) lastEvent = n.events.at(-1).id;
    if (n.events.length || n.fresh !== fresh) { fresh = n.fresh; await look(); }
    if (sheet.what === 'jobs' && n.events.length && !document.querySelector('#sheet #tell input')?.value) await sheet('jobs');
    if (sheet.what === 'talk' && n.said !== sheet.said) { const first = sheet.said === undefined; sheet.said = n.said; if (!first && !$('find')?.querySelector('input').value) put($('talklog'), html`${talkLines(await ask('talk'))}`); }
    if (isoOf(Date.now()) !== iso(0)) { setDay(); await look(); }
  } catch { bad++; }
  setTimeout(news, busy || held || state === 'listening' || state === 'speaking' ? 300 : 1000);
}

// ---- touch
const ray = new T.Raycaster(), fingers = new Map(); let moved = 0, faceHold = false, pressing = 0, pinch = 0, opening = false;
const aim = e => { LOOK.ptr.set(e.clientX / W * 2 - 1, 1 - e.clientY / H * 2); ray.setFromCamera(LOOK.ptr, Room.cam); LOOK.ray = ray; LOOK.at = LOOK.t; };
cv.oncontextmenu = e => e.preventDefault();
$('stars').onpointerdown = e => { fingers.set(e.pointerId, [e.clientX, e.clientY]); moved = 0; }; // a name can also be where a drag begins
cv.onpointerdown = e => { aim(e); fingers.set(e.pointerId, [e.clientX, e.clientY]); moved = 0; try { cv.setPointerCapture(e.pointerId); } catch { } if (!inUni && e.button === 0 && Room.over(ray)) { faceHold = true; pressing = setTimeout(() => { pressing = 0; hold(true); }, 220); } };
addEventListener('pointermove', e => { aim(e); const f = fingers.get(e.pointerId); if (f) { const dx = e.clientX - f[0], dy = e.clientY - f[1]; moved += Math.abs(dx) + Math.abs(dy); fingers.set(e.pointerId, [e.clientX, e.clientY]); if (inUni) { if (fingers.size > 1) { const [a, b] = [...fingers.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch) Uni.zoom(pinch / d); pinch = d; } else if (moved > 5) e.buttons & 2 || e.shiftKey ? Uni.pan(dx, dy) : Uni.turn(dx, dy); } } else if (inUni) cv.style.cursor = e.target === cv && Uni.pick(e.clientX, e.clientY) ? 'pointer' : 'grab'; else cv.style.cursor = Room.over(ray) ? 'pointer' : ''; wake(); });
const lift = e => { fingers.delete(e.pointerId); pinch = 0; if (faceHold) { faceHold = false; if (!pressing) return hold(false); clearTimeout(pressing); pressing = 0; if (e.type === 'pointerup' && moved < 12) space(true).catch(quiet); return; } // a click opens the universe, holding talks
  if (inUni) { if (moved < 6 && e.type === 'pointerup') { const id = Uni.pick(e.clientX, e.clientY); if (id) Uni.visit(id); } return; } }; cv.onpointerup = cv.onpointercancel = lift; $('stars').onpointerup = $('stars').onpointercancel = e => { fingers.delete(e.pointerId); pinch = 0; }; addEventListener('pointerup', e => { if (inUni) { fingers.delete(e.pointerId); pinch = 0; } });
addEventListener('wheel', e => { if (e.target.closest?.('#sheet,#cal,#need,#answer,.where,#pick,#reply')) return; if (inUni) Uni.zoom(1 + Math.max(-60, Math.min(60, e.deltaY)) * .0022); else if (e.deltaY > 0 && !LOOK.phone && !opening) { opening = true; space(true).catch(quiet).finally(() => { opening = false; }); } wake(); }, { passive: true });
const flies = e => inUni && !e.ctrlKey && !e.altKey && !e.metaKey && !e.target.closest?.('input,textarea'); addEventListener('keydown', e => { if (flies(e) && Uni.key(e.code, true)) wake(); }); addEventListener('keyup', e => { if (inUni) Uni.key(e.code, false); }); addEventListener('blur', () => { if (inUni) Uni.still(); });
addEventListener('keydown', e => { if (e.key === 'Escape') { if (picking) { picking = null; models(); } else if (!$('cal').hidden || !$('sheet').hidden) leave(); else if (inUni) { if (!Uni.up()) space(false); } else if (LOOK.sel) out(); } });

// ---- a project's page on the dashboard. `trail` is its way in: subject, then groups. Those are places in the universe, and only there.
let trail = []; const boxOf = i => SYMBOLS[i]?.box, pathsOf = i => SYMBOLS[i]?.paths ?? [...(icon[i] ?? icon.grid).matchAll(/ d="([^"]+)"/g)].map(m => m[1]), solid = i => SYMBOLS[i]?.solid ?? /stroke="none"/.test(icon[i] ?? '');
const named = id => building(id) ?? HUB.groups.find(g => g.id === id), way = h => { const w = []; for (let g = named(h.group); g; g = named(g.parent)) w.unshift(g.id); return [h.b, ...w]; }, under = id => HUB.homes.filter(h => way(h).includes(id));
const kids = id => !id ? HUB.buildings : [...HUB.homes.filter(h => way(h).at(-1) === id), ...HUB.groups.filter(g => (g.parent ?? g.b) === id && under(g.id).length)];
function level(t) { const id = t.filter(named).at(-1); trail = []; LOOK.sel = null; goalFor = null; away(); place(); where(); wake(); if (id) space(true, id).catch(quiet); }
function page(id) {
  const h = home(id); if (id !== LOOK.sel) goalFor = null; LOOK.who = null; LOOK.sel = h ? id : null; if (h) { trail = way(h); away(); } place(); where(); wake();
  if (h?.project && Project?.id !== h.project) { Project = null; loadProject(h.project).then(where).catch(quiet); }
}
const crumbs = () => html`<nav class="crumbs"><button class="link" data-trail="0">${ic('back')}Dashboard</button>${trail.map((id, i) => html`<button class="link" data-trail="${i + 1}">${named(id).name}</button>`)}</nav>`;
const place = () => { document.body.classList.toggle('page', !!LOOK.sel); Room.go(LOOK.sel ? 'page' : 'home'); };

function size() { W = innerWidth; H = innerHeight; const ph = LOOK.phone = W < 700; LOOK.W = W; LOOK.H = H; LOOK.dpr = Math.min(devicePixelRatio, 1.75) * sharp; ren.setPixelRatio(LOOK.dpr); ren.setSize(W, H, false); Room.size(); if (inUni) Uni.size(); wake(); }
const part = x => Math.max(0, Math.min(1, x));
function step(dt) {
  LOOK.t += dt; LOOK.mo = still.matches ? 0 : 1; brush(dt); const t = LOOK.t, beat = .55 + .45 * Math.abs(Math.sin(t * 7.3) * Math.sin(t * 3.1 + 1)), e = ease(dt, 7), s_ = busy && !held ? 'thinking' : state;
  voice.you += ((s_ === 'listening' ? beat : 0) - voice.you) * e; voice.he += ((s_ === 'speaking' ? beat : 0) - voice.he) * e; voice.think += ((s_ === 'thinking' ? 1 : 0) - voice.think) * e;
  if ((clockT += dt) > 5) { clockT = 0; tick(); }
  if (inUni ? uni < 1 : uni > 0) { uni = Math.max(0, Math.min(1, uni + (inUni ? dt : -dt) / (LOOK.mo ? 1.5 : .01))); const o = part(1 - uni * 3); $('dash').style.opacity = o; $('dash').style.visibility = uni > .4 ? 'hidden' : ''; $('space').hidden = uni < .5; $('space').style.opacity = part(uni * 2 - 1); }
  if (uni >= .5) Uni.step(dt, part(uni * 2 - 1));
  else { Room.work = Work.length ? 1 : 0; Room.step(dt, voice, part(uni * 2)); }
}
function render() {
  if (uni >= .5) return ren.render(Uni.scene, Uni.cam);
  ren.render(Room.scene, Room.cam);
}
// The local models use the same graphics card, so the picture gets out of their way: 60 pictures a second while the owner is here,
// 20 while an answer is made, 10 when another window is in front, and none when this one can't be seen.
// If the pictures still take too long, they get fewer dots. They get them back when it has gone well for ten seconds,
// but only a few times, so a PC on the edge doesn't go back and forth.
let wrong = 0, waited = 0, easy = 0, raises = 3;
const calm = () => inUni ? uni === 1 && !Uni.flying && !fingers.size && LOOK.t - (LOOK.at ?? -9) > 2.5 : !held && state !== 'speaking' && state !== 'listening' && !Room.flying && LOOK.t - (LOOK.at ?? -9) > 2.5;
const gapWanted = () => !document.hasFocus() ? 100 : busy || state === 'thinking' ? 50 : calm() ? 33 : 0;
function loop(n) {
  if (document.hidden || window.STOP) { run = false; return; }
  requestAnimationFrame(loop); const want = gapWanted(), gap = n - last; if (gap < want - 4) return;
  if (!want && !waited && gap > 0 && gap < 400) {
    slow += (gap - slow) * .03; easy = slow < 14 ? easy + gap : 0;
    if (slow > 26 && sharp > .55) { sharp -= .15; slow = 16; easy = 0; size(); }
    else if (easy > 10000 && sharp < 1 && raises) { raises--; sharp = Math.min(1, sharp + .15); easy = 0; size(); }
  }
  waited = want;
  last = n; try { step(Math.max(0, Math.min(.12, gap / 1000))); render(); wrong = 0; } catch (e) { problems.push(e.message); if (++wrong > 5) { window.STOP = true; plain(); } }
}
function wake() { if (!run && !window.STOP) { run = true; last = performance.now(); requestAnimationFrame(loop); } }
addEventListener('resize', () => size()); document.addEventListener('visibilitychange', () => { if (!document.hidden) { wake(); refreshDays().catch(() => {}); } });
cv.addEventListener('webglcontextlost', e => { e.preventDefault(); location.reload(); });
addEventListener('focus', () => window.isReady && loadModels().then(wakeModel).catch(() => {}));

put(K, EYE); for (const [k, d] of [['min', 'M1 6.5h10'], ['max', 'M1.5 1.5h9v9h-9z'], ['close', 'M1.5 1.5l9 9M10.5 1.5l-9 9']]) put(document.querySelector(`[data-win=${k}]`), html`<svg class="i" viewBox="0 0 12 12" aria-hidden="true"><path d="${d}"/></svg>`); put($('stop'), ic('stop'));
put($('menu'), html`${sym('data-sheet="talk"', 'words', 'What was said')}${sym('data-sheet="commands"', 'list', 'Everything you can say')}${sym('data-sheet="set"', 'set', 'Settings')}`);
people(); size(); all(); wake(); face();
START = Promise.all([loadToday(), loadDays(), loadModels()]).then(() => { all(); news(); if (document.hasFocus()) wakeModel(); $('q').focus({ preventScroll: true }); });
window.APP = { work(w, c) { const old = [Work, Crew]; [Work, Crew] = [w ?? Work, c ?? Crew]; people(); if (inUni) fill(); return old; }, look, step, render, visit: page, openCal, space, sheet, reply, say, voice, ren, run(s) { for (let i = 0; i < s / .05; i++) step(.05); render(); } };
}
