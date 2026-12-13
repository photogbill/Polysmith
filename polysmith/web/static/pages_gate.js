// The Gate (walls of stills by set, pass and fail, before and after, and the look given on each), Runs, Licences,
// Notes, every Operation, and the Guide.
import { esc, $, $$, read, call, runOp, toast, page, gallery, bindGallery, stateChip, tree, fileUrl, when, failBox, ops,
  opForm, bindOpForm, lightbox } from './core.js';

// ---------------------------------------------------------------- one gate run, and the look given on it
export function runCard(r, defects) {
  const st = r.state || '';
  const cls = st === 'passed' ? 'passed' : st === 'failed' ? 'failed' : st.startsWith('waiting') ? 'waiting' : '';
  const look = (r.looks || []).slice(-1)[0];
  const stills = r.stills || [];
  return `<div class="run ${cls}" data-run="${esc(r.run)}" data-asset="${esc(r.asset)}">
    <div class="top"><a class="nm" href="#${r.asset ? 'asset-any/' + esc(r.asset) : ''}">${esc(r.name || r.asset)}</a>
      ${stateChip(st === 'waiting for a look' ? 'waiting' : st)}<span class="chip">${esc(r.set)} set</span><span class="chip">light: ${esc(r.light)}</span>
      <span class="dim small">${esc(r.stage)} · ${when(r.at)} · ${esc(r.by || '')}${r.seconds ? ` · ${esc(r.seconds)} s in the engine` : ''}</span>
      <span style="margin-left:auto"></span>${st.startsWith('waiting') || st === 'passed' || st === 'failed' ? `<button class="sm ${st.startsWith('waiting') ? 'primary' : ''}" data-look>Give the look</button>` : ''}</div>
    ${(r.measurement_fails || []).length ? `<div class="bad small" style="margin-bottom:8px">measurements failed: ${esc(r.measurement_fails.join('; '))}</div>` : ''}
    ${look ? `<div style="margin-bottom:8px">${look.verdict === 'pass' ? '<span class="chip ok">look: pass</span>' : '<span class="chip bad">look: fail</span>'}
      ${(look.defects || []).map(d => `<span class="defect" title="${esc(d.note || '')}">${esc(d.name)} · ${esc(d.where?.still || d.where?.mark || '')}</span>`).join('')}
      <span class="dim small">${esc(look.by || '')} · ${when(look.at)}</span>${look.note ? `<div class="dim small">${esc(look.note)}</div>` : ''}</div>` : ''}
    ${gallery(stills, { big: stills.length <= 6, caption: f => f.split('/').pop().replace('.png', '') })}
    ${(r.parts || []).length ? `<details style="margin-top:8px"><summary class="dim small">each part alone, and unlit (${r.parts.length})</summary><div style="margin-top:8px">${gallery(r.parts)}</div></details>` : ''}
    ${(r.lines || []).length ? `<details style="margin-top:6px"><summary class="dim small">what the engine measured</summary><div class="lines small">${r.lines.map(l => `<div>${esc(l)}</div>`).join('')}</div></details>` : ''}
    <div class="lookform"></div></div>`;
}
export function bindRun(root, after) {
  bindGallery(root);
  $$('.run[data-run]', root).forEach(el => {
    const b = $('[data-look]', el); if (!b) return;
    b.onclick = async () => {
      const box = $('.lookform', el);
      if (box.innerHTML) { box.innerHTML = ''; return; }
      const sets = await read('gate.sets');
      const runs = (await read('gate.runs', { asset: el.dataset.asset, n: 20 })).runs.filter(r => r.run !== el.dataset.run);
      box.innerHTML = `<div class="panel" style="margin-top:12px;background:var(--panel2)">
        <div class="row" style="margin-top:0"><b>The look</b><div class="seg" data-g="v"><button data-v="pass">pass</button><button data-v="fail" class="on">fail</button></div>
        <span class="dim small">A look never overrules a failed measurement. A fail says what and where.</span></div>
        <div class="defs"></div><div class="row"><button class="sm" data-add>+ a defect</button></div>
        <label class="f" style="margin-top:6px">note<input data-note placeholder="what you saw, in words"></label>
        ${runs.length ? `<details style="margin-top:8px"><summary class="dim small">Is this one better than an earlier run? (asked twice, the order swapped)</summary>
          <div class="row"><select data-other>${runs.map(r => `<option value="${esc(r.run)}">${esc(r.run)} · ${esc(r.state)}</option>`).join('')}</select><button class="sm" data-cmp>Compare</button></div><div class="cmp"></div></details>` : ''}
        <div class="row"><button class="primary" data-send>Give the look</button></div></div>`;
      let verdict = 'fail', armed = null, compare = null;
      $$('[data-v]', box).forEach(x => x.onclick = () => { verdict = x.dataset.v; $$('[data-v]', box).forEach(y => y.classList.toggle('on', y === x)); });
      const addDef = () => {
        const d = document.createElement('div'); d.className = 'row';
        d.innerHTML = `<select data-dn>${sets.defects.map(n => `<option>${esc(n)}</option>`).join('')}</select>
          <button class="sm" data-arm>click a still to say where</button><span class="small dim" data-where>not placed</span><input data-dnote placeholder="note" style="flex:1">
          <button class="sm ghost danger" data-del>✕</button>`;
        $('.defs', box).appendChild(d);
        $('[data-arm]', d).onclick = () => { armed = d; toast('Click the place on a still.'); };
        $('[data-del]', d).onclick = () => d.remove();
      };
      addDef();
      $('[data-add]', box).onclick = addDef;
      $$('.gallery figure', el).forEach(f => f.addEventListener('click', ev => {
        if (!armed) return;
        ev.stopImmediatePropagation(); setTimeout(() => $('#lightbox').classList.remove('show'), 0);
        const img = $('img', f), r = img.getBoundingClientRect();
        const iw = img.naturalWidth, ih = img.naturalHeight, s = Math.min(r.width / iw, r.height / ih);
        const ox = (r.width - iw * s) / 2, oy = (r.height - ih * s) / 2;
        const x = Math.round((ev.clientX - r.left - ox) / s), y = Math.round((ev.clientY - r.top - oy) / s);
        const still = f.dataset.cap.split('/').pop().replace('.png', '');
        armed.dataset.still = still; armed.dataset.pt = JSON.stringify([x, y]);
        $('[data-where]', armed).textContent = `${still} at ${x}, ${y}`;
        $$('.pin', f).forEach(p => p.remove());
        f.insertAdjacentHTML('beforeend', `<span class="pin" style="left:${ev.clientX - r.left}px;top:${ev.clientY - r.top}px"></span>`);
        armed = null;
      }, true));
      const cmpBtn = $('[data-cmp]', box);
      if (cmpBtn) cmpBtn.onclick = async () => {
        const other = $('[data-other]', box).value, me = el.dataset.run;
        const all = (await read('gate.runs', { asset: el.dataset.asset, n: 40 })).runs;
        const A = all.find(r => r.run === me), B = all.find(r => r.run === other);
        const strip = r => `<div style="flex:1;min-width:0">${gallery((r.stills || []).slice(0, 4))}</div>`;
        const ask = (first, second, label) => `<div class="panel tight" style="margin-top:8px"><div class="dim small">${label}: which is better, left or right?</div>
          <div class="row" style="align-items:flex-start">${strip(first)}${strip(second)}</div>
          <div class="row"><button class="sm" data-ans="${label}|left">left</button><button class="sm" data-ans="${label}|right">right</button><button class="sm" data-ans="${label}|same">the same</button></div></div>`;
        $('.cmp', box).innerHTML = ask(A, B, 'first') + ask(B, A, 'second');
        bindGallery($('.cmp', box));
        compare = { a: me, b: other };
        $$('[data-ans]', box).forEach(x => x.onclick = () => {
          const [round, side] = x.dataset.ans.split('|');
          const pick = side === 'same' ? 'same' : round === 'first' ? (side === 'left' ? 'a' : 'b') : (side === 'left' ? 'b' : 'a');
          compare[round === 'first' ? 'answer_ab' : 'answer_ba'] = pick;
          $$(`[data-ans^="${round}|"]`, box).forEach(y => y.classList.toggle('on', y === x));
        });
      };
      $('[data-send]', box).onclick = async () => {
        const defects = verdict === 'pass' ? [] : $$('.defs .row', box).map(d => ({ name: $('[data-dn]', d).value,
          where: d.dataset.still ? { still: d.dataset.still, point: JSON.parse(d.dataset.pt) } : null, note: $('[data-dnote]', d).value.trim() }));
        if (defects.some(d => !d.where)) return toast('Say where each defect is: click a still.', 'bad');
        const input = { asset: el.dataset.asset, run: el.dataset.run, verdict, defects, note: $('[data-note]', box).value.trim() };
        if (compare && compare.answer_ab && compare.answer_ba) input.compare = compare;
        const ans = await runOp('gate.result', input, { quiet: true });
        if (ans.status === 'done') {
          toast(`Look given: ${esc(ans.result.state)}${ans.result.go_back_to?.length ? ' — go back to ' + esc(ans.result.go_back_to.join(', ')) : ''}${ans.result.comparison_counts === false ? ' (the two comparisons disagreed: it does not count)' : ''}`, ans.result.state === 'passed' ? 'ok' : '', 9000);
          after && after();
        } else toast(esc(ans.message), 'bad', 12000);
      };
    };
  });
}

// ---------------------------------------------------------------- the Gate
export async function gatePage(main, assetId) {
  main.innerHTML = `<div class="page">${page('The gate', 'the game engine judges every model; walls of stills by set, pass and fail, before and after')}<div class="dim">…</div></div>`;
  let sets; try { sets = await read('gate.sets'); sets.sets = (await read('gate.runs', { n: 1 })).sets; } catch (e) { return failBox(main, e); }
  let set = '', state = '';
  main.innerHTML = `<div class="page">${page('The gate', assetId ? `every run of <b>${esc(assetId)}</b> (<a href="#gate">all assets</a>)` : 'the game engine judges every model; walls of stills by set, pass and fail, before and after')}
    <div class="row"><div class="seg" id="sets"><button class="on" data-s="">every set</button>${sets.sets.map(s => `<button data-s="${esc(s)}">${esc(s)}</button>`).join('')}</div>
      <div class="seg" id="states">${['', 'waiting for a look', 'failed', 'passed'].map(s => `<button data-st="${esc(s)}" class="${!s ? 'on' : ''}">${s || 'any state'}</button>`).join('')}</div>
      <span class="dim small" style="margin-left:auto">light presets: ${esc(sets.lights.join(', '))}</span></div>
    <div class="wall" id="wall" style="margin-top:14px"></div></div>`;
  const draw = async () => {
    const w = $('#wall', main); w.innerHTML = '<div class="dim">…</div>';
    const input = { n: 30 }; if (set) input.set = set; if (state) input.state = state; if (assetId) input.asset = assetId;
    try {
      const g = await read('gate.runs', input);
      w.innerHTML = g.runs.map(r => runCard(r, g.defects)).join('') || '<div class="empty"><b>No runs here</b>gate.run sends a model through; its stills wait here for a look.</div>';
      bindRun(w, draw);
      $$('a.nm', w).forEach(a => a.onclick = async e => { e.preventDefault(); const c = (await read('asset.cards', { n: 500 })).cards.find(x => x.id === a.closest('.run').dataset.asset);
        location.hash = c ? (c.lane === 'hair' ? 'hair/' : c.lane === 'people' ? 'people/' : 'things/') + c.id : 'assets'; });
    } catch (e) { w.innerHTML = `<div class="bad">${esc(e.message)}</div>`; }
  };
  $$('#sets button', main).forEach(b => b.onclick = () => { set = b.dataset.s; $$('#sets button', main).forEach(x => x.classList.toggle('on', x === b)); draw(); });
  $$('#states button', main).forEach(b => b.onclick = () => { state = b.dataset.st; $$('#states button', main).forEach(x => x.classList.toggle('on', x === b)); draw(); });
  draw();
}

// ---------------------------------------------------------------- Runs
export async function runsPage(main, id) {
  if (id) {
    const r = await (await fetch('/api/run?id=' + encodeURIComponent(id))).json();
    main.innerHTML = `<div class="page">${page(`<a href="#runs" class="faint">Runs</a> <span class="faint">/</span> ${esc(id)}`, esc(r.folder || ''))}
      <div class="cols"><div class="panel"><h3>What ran</h3>${tree(r.command || {})}</div><div class="panel"><h3>How it ended</h3>${tree(r.result || {})}</div></div>
      <h2>What it said (the end of its output)</h2><pre>${esc(r.output_tail || '')}</pre>
      <h2>Its files</h2><div class="panel tight small mono">${(r.files || []).map(esc).join('<br>')}</div></div>`;
    return;
  }
  const a = await (await fetch('/api/runs?n=200')).json();
  main.innerHTML = `<div class="page">${page('Runs', 'every run: what ran, who ran it, how long it took, how it ended, and its whole output', '<input id="q" placeholder="find" style="width:220px">')}
    <div class="panel tight"><table id="t"><tr><th>when</th><th>what</th><th>who</th><th>result</th><th>seconds</th></tr></table></div></div>`;
  const draw = () => {
    const q = $('#q', main).value.toLowerCase();
    $('#t', main).innerHTML = '<tr><th>when</th><th>what</th><th>who</th><th>result</th><th>seconds</th></tr>' + a.runs.filter(r => !q || JSON.stringify(r).toLowerCase().includes(q)).map(r =>
      `<tr class="click" data-id="${esc(r.id)}"><td class="dim">${when(r.started) || esc(r.id.slice(0, 15))}</td><td>${esc(r.name || r.id)}</td><td class="dim">${esc(r.who || '')}</td>
      <td>${r.ok === false ? '<span class="chip bad">failed</span>' : r.ok ? `<span class="chip ok">${esc(r.status || 'ok')}</span>` : `<span class="chip">${esc(r.status || '?')}</span>`}</td><td class="dim">${esc(r.seconds ?? '')}</td></tr>`).join('');
    $$('tr.click', main).forEach(t => t.onclick = () => { location.hash = 'runs/' + t.dataset.id; });
  };
  $('#q', main).oninput = draw; draw();
}

// ---------------------------------------------------------------- Licences
export async function licencesPage(main) {
  let l; try { l = await read('licence.uses'); } catch (e) { return failBox(main, e); }
  const sm = l.summary;
  let f = '';
  main.innerHTML = `<div class="page">${page('Licences', 'every tool, model, template and method: its licence as read, where and when, and which assets it touched')}
    <div class="stats"><div class="stat"><div class="k">entries</div><div class="v">${sm.entries}</div></div>
      <div class="stat good"><div class="k">commercial-OK</div><div class="v">${sm.commercial_ok}</div></div>
      <div class="stat badish"><div class="k">not</div><div class="v">${sm.not}</div><div class="s">an asset that used one cannot be exported</div></div>
      <div class="stat waiting"><div class="k">unread</div><div class="v">${sm.unread}</div><div class="s">blocks export exactly as "not" does</div></div></div>
    ${l.used_but_not_in_the_ledger.length ? `<div class="panel" style="margin-top:14px"><span class="bad">Used by an asset but not in the ledger: ${esc(l.used_but_not_in_the_ledger.join(', '))}</span></div>` : ''}
    <div class="row" style="margin-top:16px"><div class="seg" id="fs">${[['', 'all'], ['ok', 'commercial-OK'], ['no', 'not'], ['unread', 'unread'], ['used', 'used by an asset']].map(([k, n]) => `<button data-f="${k}" class="${!k ? 'on' : ''}">${n}</button>`).join('')}</div>
      <input id="q" placeholder="find a tool" style="margin-left:auto;width:240px"></div>
    <div class="panel tight" style="margin-top:10px"><table id="t"></table></div></div>`;
  const draw = () => {
    const q = $('#q', main).value.toLowerCase();
    const rows = l.entries.filter(e => (!q || (e.key + ' ' + e.name + ' ' + e.licence).toLowerCase().includes(q)) &&
      (!f || (f === 'ok' ? e.commercial_ok === true : f === 'no' ? e.commercial_ok === false : f === 'unread' ? e.commercial_ok === 'unread' : e.assets.length)));
    $('#t', main).innerHTML = `<tr><th>tool</th><th>licence as read</th><th>commercial</th><th>assets</th></tr>` + rows.map(e => `<tr class="click" data-k="${esc(e.key)}">
      <td><b>${esc(e.name)}</b><div class="mono faint">${esc(e.key)}</div></td><td class="small">${esc(e.licence)}</td>
      <td>${e.commercial_ok === true ? '<span class="chip ok">yes</span>' : e.commercial_ok === false ? '<span class="chip bad">no</span>' : '<span class="chip wait">unread</span>'}</td>
      <td class="small">${e.assets.length ? esc(e.assets.length) : '<span class="faint">—</span>'}</td></tr>
      <tr class="more" data-for="${esc(e.key)}" style="display:none"><td colspan="4"><div class="kv">
        <div>role</div><div>${esc(e.role || '')}</div><div>read at</div><div>${/^https?:|^[a-z0-9.-]+\.[a-z]{2,}\//i.test(e.read_at || '') ? `<a href="${esc(/^https?:/.test(e.read_at) ? e.read_at : 'https://' + e.read_at)}" target="_blank" rel="noreferrer">${esc(e.read_at)}</a>` : esc(e.read_at || '')}</div>
        <div>read on</div><div>${esc(e.read_on || '')}</div><div>verdict</div><div>${esc(e.verdict || '')}</div>
        <div>conditions</div><div>${esc(e.conditions || '—')}</div><div>note</div><div>${esc(e.note || '—')}</div>
        <div>patent look</div><div>${esc(e.patent_look || '—')}</div><div>phases</div><div>${esc((e.phases || []).join(', '))}</div>
        <div>assets</div><div>${e.assets.map(a => `<span class="chip" style="margin:1px">${esc(a)}</span>`).join('') || '—'}</div></div></td></tr>`).join('');
    $$('tr.click', main).forEach(t => t.onclick = () => { const m = $(`tr.more[data-for="${CSS.escape(t.dataset.k)}"]`, main); m.style.display = m.style.display === 'none' ? '' : 'none'; });
  };
  $$('#fs button', main).forEach(b => b.onclick = () => { f = b.dataset.f; $$('#fs button', main).forEach(x => x.classList.toggle('on', x === b)); draw(); });
  $('#q', main).oninput = draw; draw();
}

// ---------------------------------------------------------------- Notes
export async function notesPage(main) {
  let n, cards; try { [n, cards] = await Promise.all([read('notes.list'), read('asset.cards', { n: 500 })]); } catch (e) { return failBox(main, e); }
  const by = {};
  for (const x of n.notes) (by[x.asset] = by[x.asset] || []).push(x);
  main.innerHTML = `<div class="page">${page('Notes', 'notes between a person and an assistant about an asset: a plain list by asset')}
    <div class="panel"><div class="row" style="margin-top:0"><select id="na">${cards.cards.map(c => `<option value="${esc(c.id)}">${esc(c.name)} (${esc(c.id)})</option>`).join('')}</select>
      <input id="nt" placeholder="a note" style="flex:1"><button class="primary" id="ngo">Add</button></div></div>
    ${Object.keys(by).length ? Object.entries(by).map(([a, list]) => `<h2>${esc(list[0].name || a)} <span class="faint mono" style="text-transform:none">${esc(a)}</span></h2>
      <div class="panel tight">${list.map(x => `<div class="lines"><div><span class="dim small">${when(x.at)} · ${esc(x.who)}</span><br>${esc(x.text)}</div></div>`).join('')}</div>`).join('')
      : '<div class="empty" style="margin-top:16px"><b>No notes yet</b>A note travels with its asset: whoever works on it next reads it there.</div>'}</div>`;
  $('#ngo', main).onclick = async () => {
    const text = $('#nt', main).value.trim(); if (!text) return;
    const ans = await runOp('asset.note', { asset: $('#na', main).value, text }, { quiet: true });
    if (ans.status === 'done') notesPage(main); else toast(esc(ans.message), 'bad');
  };
}

// ---------------------------------------------------------------- every operation
export async function operationsPage(main, which) {
  const cat = await ops();
  const groups = {};
  for (const o of Object.values(cat)) (groups[o.op.split('.')[0]] = groups[o.op.split('.')[0]] || []).push(o);
  main.innerHTML = `<div class="page">${page('Operations', 'every operation Polysmith has, with its exact input: the same list an assistant gets from polysmith_search',
    '<input id="q" placeholder="find an operation" style="width:260px">')}
    <div id="list"></div></div>`;
  const draw = () => {
    const q = $('#q', main).value.toLowerCase();
    $('#list', main).innerHTML = Object.entries(groups).map(([g, list]) => {
      const show = list.filter(o => !q || (o.op + ' ' + o.what).toLowerCase().includes(q));
      if (!show.length) return '';
      return `<h2>${esc(g)}</h2>${show.map(o => `<details class="opcard" ${which === o.op ? 'open' : ''}><summary><span class="nm">${esc(o.op)}</span><span class="what">${esc(o.what)}</span>
        ${o.kind === 'change' ? '<span class="chip">changes</span>' : '<span class="chip info">reads</span>'}${o.long ? '<span class="chip wait">a job</span>' : ''}</summary>
        <div class="inner">${opForm(o)}</div></details>`).join('')}`;
    }).join('');
    bindOpForm(main);
  };
  $('#q', main).oninput = draw; draw();
}

// ---------------------------------------------------------------- the Guide (README and docs, as written)
function md(text) {
  const lines = text.replace(/\r/g, '').split('\n'); let out = '', i = 0;
  const inline = s => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s.,;:)]|$)/g, '$1<i>$2</i>')
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, (m, t, u) => `<a href="${/^https?:/.test(u) ? u : '#guide/' + u.replace(/^\.?\/?/, '').replace(/^(?!docs\/|README|THIRD_PARTY)/, 'docs/')}" ${/^https?:/.test(u) ? 'target="_blank" rel="noreferrer"' : ''}>${t}</a>`);
  while (i < lines.length) {
    const l = lines[i];
    if (/^```/.test(l)) { let b = ''; i++; while (i < lines.length && !/^```/.test(lines[i])) b += lines[i++] + '\n'; i++; out += `<pre><code>${esc(b)}</code></pre>`; continue; }
    const h = /^(#{1,4})\s+(.*)/.exec(l); if (h) { out += `<h${h[1].length}>${inline(h[2].replace(/^"|"$/g, ''))}</h${h[1].length}>`; i++; continue; }
    if (/^\|/.test(l)) { const rows = []; while (i < lines.length && /^\|/.test(lines[i])) rows.push(lines[i++]);
      const cells = r => r.replace(/^\||\|$/g, '').split('|').map(c => c.trim());
      out += `<table><tr>${cells(rows[0]).map(c => `<th>${inline(c)}</th>`).join('')}</tr>${rows.slice(2).map(r => `<tr>${cells(r).map(c => `<td>${inline(c)}</td>`).join('')}</tr>`).join('')}</table>`; continue; }
    if (/^\s*[-*]\s+/.test(l)) { out += '<ul>'; while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) { let item = lines[i++].replace(/^\s*[-*]\s+/, '');
      while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*[-*]\s+/.test(lines[i])) item += ' ' + lines[i++].trim(); out += `<li>${inline(item)}</li>`; } out += '</ul>'; continue; }
    if (/^\s*\d+\.\s+/.test(l)) { out += '<ol>'; while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) { let item = lines[i++].replace(/^\s*\d+\.\s+/, '');
      while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*\d+\.\s+/.test(lines[i])) item += ' ' + lines[i++].trim(); out += `<li>${inline(item)}</li>`; } out += '</ol>'; continue; }
    if (/^>\s?/.test(l)) { let b = ''; while (i < lines.length && /^>\s?/.test(lines[i])) b += lines[i++].replace(/^>\s?/, '') + ' '; out += `<blockquote>${inline(b)}</blockquote>`; continue; }
    if (/^---+$/.test(l.trim())) { out += '<hr class="sep">'; i++; continue; }
    if (!l.trim()) { i++; continue; }
    let p = l; i++; while (i < lines.length && lines[i].trim() && !/^(#|\||```|\s*[-*]\s|\s*\d+\.\s|>)/.test(lines[i])) p += ' ' + lines[i++].trim();
    out += `<p>${inline(p)}</p>`;
  }
  return out;
}
export async function guidePage(main, name) {
  const d = await (await fetch('/api/doc?name=' + encodeURIComponent(name || 'README.md'))).json();
  const NAMES = { 'README.md': 'Start (README)', 'docs/START_PICTURE.md': 'A picture and a ComfyUI', 'docs/START_MODEL.md': 'A model, no ComfyUI',
    'docs/WORKFLOWS.md': 'Your own workflow', 'THIRD_PARTY_NOTICES.md': 'Third-party notices', 'docs/MAC.md': 'On a Mac' };
  const label = p => NAMES[p] || p.replace(/^docs\//, '').replace(/\.md$/, '').replace(/_/g, ' ').toLowerCase().replace(/^\w/, c => c.toUpperCase());
  main.innerHTML = `<div class="page">${page('Guide', 'the README and the pages in docs\\, as written')}
    <div class="guide-nav">${(d.pages || []).map(p => `<a class="btn ${p === d.name ? 'on' : ''}" href="#guide/${esc(p)}">${esc(label(p))}</a>`).join('')}</div>
    <div class="doc">${d.error ? `<div class="bad">${esc(d.error)}</div>` : md(d.text)}</div></div>`;
}
