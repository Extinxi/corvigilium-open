// Text from notes and models is only ever put in with textContent, never as HTML.
window.problems = [];
addEventListener('error', e => problems.push(e.message));
addEventListener('unhandledrejection', e => problems.push(String(e.reason)));
const $ = id => document.getElementById(id);
const make = (tag, text, cls = '') => Object.assign(document.createElement(tag), { textContent: text, className: cls });
let last = 0, fresh = 0, said = 0, busy = false, nameOn = false, local = false;

async function ask(name, ...args) {
  const r = await pywebview.api[name](...args);
  if (!r.ok) throw new Error(r.say);
  return r.data;
}

function line(who, text) {
  const p = make('p', text, who);
  $('lines').append(p);
  p.scrollIntoView({ block: 'end' });
  return p;
}

async function say(text, how = 'hear') {
  busy = true;
  line('you', text);
  const waiting = line('quiet', '…');
  try {
    const r = await ask(how, text);
    said = r.number || said;
    waiting.className = ''; waiting.textContent = r.text || 'Done';
    for (const c of r.choices || []) {
      const b = make('button', c);
      b.onclick = () => say(r.whole ? c : r.lead ? `${r.lead} ${c}` : /^use |^switch /i.test(text) ? `use ${c}` : `${text.split(' ')[0]} ${c}`);
      $('lines').append(b, make('br', ''));
    }
    if (r.needs_claude) {
      const b = make('button', 'Ask Claude');
      b.onclick = () => { b.remove(); say(text, 'ask_claude'); };
      $('lines').append(b);
    }
    if (r.ask) today();
    if (r.show && r.show.model) models();
    if (r.show && r.show.page === 'calendar') days();
    if (r.show && r.show.page === 'commands') commands();
    if (r.show && r.show.project) project(r.show.project);
  } catch (e) { waiting.textContent = e.message; }
  busy = false;
}

// What was said by voice, also while the window was away.
async function lines() {
  const list = await ask('talk');
  $('lines').replaceChildren();
  list.forEach(t => line(t.who === 'you' ? 'you' : '', t.text));
}

async function today(again) {
  const t = await ask('today', !!again), box = $('today');
  box.replaceChildren();
  for (const a of t.asks) {
    box.append(make('p', a.question, 'waits'));
    for (const [word, yes] of [['Yes, do it', true], ['Not now', false]]) {
      const b = make('button', word);
      b.style.marginRight = '18px';
      b.onclick = () => ask('answer', a.id, yes).then(r => r && line('', r)).catch(e => line('quiet', e.message)).finally(() => today());
      box.append(b);
    }
  }
  t.waits.forEach(f => box.append(make('p', f.text, 'waits')));
  t.news.forEach(f => box.append(make('p', f.text)));
  for (const j of t.jobs) {
    box.append(make('p', `${j.goal}: ${j.state}`));
    if (!j.can_undo) continue;
    const b = make('button', 'Undo its changes');
    b.onclick = () => ask('undo_job', j.id).then(r => line('', `Put back ${r.back.length} files` + (r.left.length ? `. Left alone, because they were changed later: ${r.left.join(', ')}` : '')))
      .catch(e => line('quiet', e.message)).finally(() => today());
    box.append(b);
  }
  t.not_checked.forEach(n => box.append(make('p', `${n.source}: ${n.why}`, 'quiet')));
}

async function days() {
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const a = new Date(), b = new Date(); b.setDate(b.getDate() + 14);
  const list = await ask('days', iso(a), iso(b));
  $('days').replaceChildren(...(list.length ? list.map(e => make('p',
    `${new Date(e.starts.slice(0, 10) + 'T12:00').toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })} ${e.starts.slice(11)} ${e.title}`))
    : [make('p', 'Nothing in the calendar', 'quiet')]));
  $('shared').replaceChildren(...(await ask('shared_calendars')).map(c => {
    const b = make('button', `Remove ${c.name}` + (c.problem ? `. ${c.problem}` : ''), 'quiet');
    b.onclick = () => ask('share_remove', c.name).then(days);
    return b;
  }));
}

function homes(list) {
  $('projects').replaceChildren(...list.map(h => {
    const b = make('button', h.name + (h.needs ? `  ${h.needs}` : '') + (h.failed ? '  failed' : ''), h.lit ? '' : 'quiet');
    b.onclick = () => project(h.id);
    return b;
  }));
}

async function project(id) {
  try {
    const p = await ask('project', id);
    line('you', p.name);
    line('', `${p.state}, ${p.notes.length} notes` + (p.events.length ? `\nLast: ${p.events.slice(0, 3).map(e => e.text).join('; ')}` : ''));
    if (/^(active|paused)$/.test(p.state) && p.folder !== '.') {
      const b = make('button', p.state === 'paused' ? 'Unpause' : 'Pause');
      b.onclick = () => { b.disabled = true; ask('pause', id, p.state !== 'paused').then(t => { line('', t); today(); }).catch(e => line('quiet', e.message)); };
      $('lines').append(b, make('br', ''));
    }
  } catch (e) { line('quiet', e.message); }
}

async function commands() {
  for (const g of await ask('commands')) {
    line('you', g.name);
    line('', g.say.map(s => s.text + (s.tried ? '' : ' (not tried yet, write it the first time)') + (s.about ? `. ${s.about}` : '')).join('\n'));
  }
}

async function models() {
  const m = await ask('models');
  $('model').textContent = (m.chosen || 'no model chosen').replace(/^\w+:/, '');
  $('models').replaceChildren(...m.problems.map(p => make('p', p, 'quiet')), ...m.models.map(x => {
    const b = make('button', x.name + (x.note ? `, ${x.note}` : '') + (x.why_not ? `, ${x.why_not[0].toLowerCase()}${x.why_not.slice(1)}` : ''),
      x.id === m.chosen ? 'on' : x.ready ? '' : 'quiet');
    b.onclick = () => (x.ready || x.logo !== 'claude' ? ask('choose_model', x.id) : signIn(x.id)).then(models).then(wake).catch(e => line('quiet', e.message));
    return b;
  }));
}

function wake() {
  const name = $('model').textContent;
  const slow = setTimeout(() => { $('model').textContent = `${name}, waking up`; }, 700);
  ask('wake').catch(() => {}).finally(() => { clearTimeout(slow); models(); });
}

async function signIn(id) {
  line('', await ask('sign_in'));
  await ask('choose_model', id);
}

async function news() {
  if (!document.hidden) {
    try {
      const n = await ask('newer', last);
      if (n.said !== said && !busy && n.voice.state !== 'thinking') { if (said) { await lines(); days(); } said = n.said; }
      $('hold').textContent = { listening: 'Listening', thinking: 'Thinking', speaking: 'Speaking' }[n.voice.state] || 'Hold to talk';
      $('hold').disabled = n.voice.state === 'off';
      nameOn = n.voice.name;
      $('name').textContent = `Listen for its name: ${nameOn ? 'on' : 'off'}`;
      $('restart').textContent = n.update ? 'Restart to update' : 'Restart';
      local = n.local_only;
      $('local').textContent = `Local only: ${local ? 'on' : 'off'}`;
      if (n.events.length || n.fresh !== fresh) {
        homes(await ask('homes')); await today(); await days();
        fresh = n.fresh;
        if (n.events.length) last = n.events.at(-1).id;
      }
    } catch (e) { /* the next look may go well */ }
  }
  setTimeout(news, 1000);
}

let held = false, sharing = false;
const letGo = () => { if (held) { held = false; ask('talk_stop').then(r => { if (r && r.ask) today(); }).catch(e => line('quiet', e.message)); } };
$('hold').onpointerdown = e => { held = true; $('hold').setPointerCapture(e.pointerId); $('hold').textContent = 'Listening'; ask('talk_start').catch(e => { held = false; line('quiet', e.message); }); };
$('hold').onpointerup = $('hold').onpointercancel = letGo;
$('name').onclick = () => ask('talk_name', !nameOn).catch(e => line('quiet', e.message));
$('local').onclick = () => ask('local_only', !local).catch(e => line('quiet', e.message));
$('save').onclick = () => ask('calendar_save').then(p => p && line('', `Saved in ${p}`)).catch(e => line('quiet', e.message));
// The link goes in the same field as everything else, but never to Corvus and never into the talk.
$('share').onclick = () => { $('say').placeholder = 'Paste the calendar link that ends in .ics'; sharing = true; $('say').focus(); };
$('commands').onclick = () => commands().catch(e => line('quiet', e.message));
$('restart').onclick = () => { $('restart').disabled = true; ask('restart').catch(e => { $('restart').disabled = false; line('quiet', e.message); }); };
$('dots').onclick = () => ask('set_look', 'dots').then(() => location.replace('page/index.html')).catch(e => line('quiet', e.message));
$('stop').onclick = () => ask('stop');
document.querySelector('form').onsubmit = e => {
  e.preventDefault();
  const text = $('say').value.trim();
  $('say').value = '';
  if (sharing) {
    sharing = false; $('say').placeholder = 'Write to Corvus';
    if (text) ask('share_add', '', text).then(n => { line('', `${n} entries are in the calendar`); days(); }).catch(e => line('quiet', e.message));
  } else if (text) say(text);
};
setInterval(() => $('clock').textContent = new Date().toLocaleTimeString('nb-NO', { hour: '2-digit', minute: '2-digit' }), 1000);
document.querySelectorAll('[data-win]').forEach(b => { b.onclick = () => ask('window_do', b.dataset.win).catch(e => line('quiet', e.message)); }); // the window has no title bar
addEventListener('focus', () => window.isReady && (models().then(wake), days(), today()));
addEventListener('pywebviewready', async () => {
  try {
    const b = await ask('begin');
    last = b.last; fresh = b.fresh;
    homes(b.homes);
    b.talk.forEach(t => line(t.who === 'you' ? 'you' : '', t.text));
    await Promise.all([today(), days(), models()]);
    window.isReady = true;
    if (document.hasFocus()) wake();
    news();
    $('say').focus();
  } catch (e) { problems.push(e.message); line('quiet', e.message); }
});
