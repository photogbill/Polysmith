// Polysmith's window: each area in its own section of the sidebar, nothing mixed (plan section 10). Every page shows
// what an operation returns and every button calls an operation, the same ones the connector calls.
import { $, $$, esc, read, startTray } from './core.js';
import { home, connect, settingsPage } from './pages_home.js';
import { assetsPage, thingsPage, peoplePage } from './pages_assets.js';
import { hairPage } from './pages_hair.js';
import { gatePage, runsPage, licencesPage, notesPage, operationsPage, guidePage } from './pages_gate.js';

const I = {   // small line icons for the sidebar
  home: '<path d="M3 11 12 4l9 7v9h-6v-6H9v6H3z"/>',
  connect: '<path d="M8 7V3M16 7V3M6 7h12v4a6 6 0 0 1-12 0zM12 17v4"/>',
  assets: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  people: '<circle cx="12" cy="7" r="4"/><path d="M4 21c1-4.5 4.5-7 8-7s7 2.5 8 7"/>',
  things: '<path d="M12 3 21 8v8l-9 5-9-5V8z"/><path d="M3 8l9 5 9-5M12 13v8"/>',
  hair: '<path d="M5 20c0-9 2-15 7-15s7 6 7 15"/><path d="M9 20c0-6 1-10 3-12M15 20c0-6-1-10-3-12"/>',
  gate: '<path d="M4 21V9l8-5 8 5v12"/><path d="M9 21v-7h6v7"/>',
  runs: '<path d="M4 6h16M4 12h10M4 18h13"/>',
  licences: '<path d="M7 3h8l4 4v14H7z"/><path d="M15 3v4h4M10 12h6M10 16h6"/>',
  notes: '<path d="M4 5h16v11H9l-5 4z"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1"/>',
  operations: '<path d="M8 6 3 12l5 6M16 6l5 6-5 6M14 4l-4 16"/>',
  guide: '<path d="M4 4h7a3 3 0 0 1 3 3v13a2 2 0 0 0-2-2H4zM20 4h-5a3 3 0 0 0-3 3"/>',
};
const NAV = [
  ['', [['home', 'Home'], ['connect', 'Connect']]],
  ['Make', [['assets', 'Assets'], ['people', 'People'], ['things', 'Things'], ['hair', 'Hair lab']]],
  ['Judge', [['gate', 'Gate']]],
  ['Records', [['runs', 'Runs'], ['licences', 'Licences'], ['notes', 'Notes']]],
  ['', [['settings', 'Settings'], ['operations', 'Operations'], ['guide', 'Guide']]],
];
const icon = k => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${I[k]}</svg>`;
$('#navlinks').innerHTML = NAV.map(([g, items]) => (g ? `<div class="grp">${g}</div>` : '<div style="height:8px"></div>') +
  items.map(([k, l]) => `<a class="nav" href="#${k}" data-s="${k}">${icon(k)}<span>${l}</span><span class="count" data-c="${k}" style="display:none"></span></a>`).join('')).join('');

const main = $('#main');
async function route() {
  const h = decodeURIComponent(location.hash.slice(1)) || 'home';
  const [sec, ...rest] = h.split('/');
  const arg = rest[0] || '', arg2 = rest.slice(1).join('/');
  $$('#side a.nav').forEach(a => a.classList.toggle('on', a.dataset.s === sec));
  main.scrollTop = 0;
  try {
    if (sec === 'connect') await connect(main, arg);
    else if (sec === 'assets') await assetsPage(main);
    else if (sec === 'people') await peoplePage(main, arg, arg2);
    else if (sec === 'things') await thingsPage(main, arg);
    else if (sec === 'hair') await hairPage(main, arg, arg2);
    else if (sec === 'gate') await gatePage(main, arg);
    else if (sec === 'runs') await runsPage(main, arg);
    else if (sec === 'licences') await licencesPage(main);
    else if (sec === 'notes') await notesPage(main);
    else if (sec === 'settings') await settingsPage(main);
    else if (sec === 'operations') await operationsPage(main, arg);
    else if (sec === 'guide') await guidePage(main, rest.join('/'));
    else if (sec === 'asset-any') {        // a link that knows only the id: go to its own lane
      const c = (await read('asset.cards', { n: 500 })).cards.find(x => x.id === arg);
      location.replace('#' + (c ? (c.lane === 'hair' ? 'hair/' : c.lane === 'people' ? 'people/' : 'things/') + arg : 'assets'));
    } else await home(main);
  } catch (e) {
    console.error(e);
    main.innerHTML = `<div class="page"><div class="empty"><b>This page stopped</b>${esc(e.message || e)}</div></div>`;
  }
}
window.addEventListener('hashchange', route);

async function counts() {     // the small numbers beside Home and Gate: what waits for a look
  try {
    const s = await read('status');
    const w = (s.waiting_for_a_look || []).length;
    for (const k of ['home', 'gate']) { const c = $(`[data-c="${k}"]`); c.textContent = w; c.style.display = w ? '' : 'none'; c.classList.add('hot'); }
  } catch { /* the service is busy */ }
}
fetch('/api/who').then(r => r.json()).then(w => { $('#who').textContent = w.who; }).catch(() => {});
route(); counts(); startTray();
window.addEventListener('hashchange', () => { if (/^#(home|gate)?$/.test(location.hash.split('/')[0])) counts(); });
