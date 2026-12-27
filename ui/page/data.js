// Turns what the bridge says into what the dashboard and the universe show. Nothing here is made up: names, states and numbers come from the app.
const LOGO = 'M232 56 C 372 56 472 142 492 296 C 450 230 394 196 329.1 185.5 A120 120 0 1 0 329.1 326.5 L393.8 373.6 A200 200 0 1 1 232 56 Z';
const PEOPLE = { builder: ['#b98a68', 'tool'], analyst: ['#a8747f', 'chart'], librarian: ['#7785ab', 'book'], checker: ['#b3a064', 'check'], researcher: ['#6a9d94', 'find'], guard: ['#8d7ba6', 'shield'], operator: ['#8a8d96', 'hand'], helper: ['#8f9a6b', 'list'] };
// The symbols, names and groups come from VAULTS/vaults.json, the one place for them. Nothing here has its own copy.
let SYMBOLS = {};
const signOf = (s, or = 'grid') => /corvigilium-eye/.test(s ?? '') ? 'eye' : SYMBOLS[s] ? s : or;
const HUB = { buildings: [], groups: [], homes: [], agents: [] };

function fillHub(begin, agents) {
  SYMBOLS = begin.symbols;
  HUB.buildings = begin.buildings.map(b => ({ id: b.id === 'corvus' ? 'hub' : b.id, name: b.name, means: b.means, about: b.about || '', icon: signOf(b.symbol) }));
  HUB.groups = begin.groups.map(g => ({ id: g.id, name: g.name, b: g.building === 'corvus' ? 'hub' : g.building, parent: g.parent ?? null, icon: signOf(g.symbol) }));
  HUB.homes = [
    { id: 'calendar', name: 'Calendar', b: 'hub', icon: 'date' },
    { id: 'mail', name: 'Mail room', b: 'hub', icon: 'mail' },
    { id: 'beds', name: 'Agents', b: 'hub', icon: 'hand' }];
  begin.homes.forEach(h => HUB.homes.push(homeOf(h)));
  HUB.homes = HUB.homes.filter(h => building(h.b));
  HUB.agents = agents.agents.filter(a => a.id !== 'corvus').map(a => ({ id: a.id, name: a.id[0].toUpperCase() + a.id.slice(1), what: a.what, at: null, color: PEOPLE[a.id]?.[0] ?? '#8a8d96', icon: PEOPLE[a.id]?.[1] ?? 'hand' }));
}
// p-0001 is Corvus itself, and the page knows that one as "corvus".
const homeId = project => project === 'p-0001' ? 'corvus' : project;
function homeOf(h) {
  return { id: homeId(h.id), project: h.id, b: h.home.building === 'corvus' ? 'hub' : h.home.building, ...liveOf(h) };
}
const liveOf = h => ({ name: h.name, means: h.means, icon: signOf(h.symbol), group: h.group ?? null, state: h.state, rooms: h.rooms ?? [], dark: !h.lit && h.id !== 'p-0001', needs: h.needs, fail: h.failed ? 1 : 0 });

// how each mark has to be framed to look equally big and centred: [middle x, middle y, size, extra line width]
const FRAME = { claude: [12, 12, 26, 0], openai: [12, 12, 27, 0], gemini: [12, 12, 23.4, .5], qwen: [11.8, 12, 26.6, 0], gemma: [12, 12, 23, .55], deepseek: [12, 11.83, 24.6, 0] };
// the name of the AI, never of the company behind it
const MAKERS = { claude: 'Claude', openai: 'GPT', gemini: 'Gemini', qwen: 'Qwen', gemma: 'Gemma', deepseek: 'DeepSeek', meta: 'Llama', mistral: 'Mistral', microsoft: 'Phi', other: 'Others' };
const building = id => HUB.buildings.find(b => b.id === id), home = id => HUB.homes.find(h => h.id === id);
