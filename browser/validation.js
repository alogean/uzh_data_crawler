/* The Validation tab: the tags of a run compared with a catalogue filled in by hand.
   Reads validation/validation.json, written by benchmarks/catalogue_validation.py. */
(() => {
'use strict';
const A = window.App, { $, esc, S, I } = A;
const FIELDS = ['organisation', 'theme', 'level', 'subject', 'format'];
const KEY = { organisation: 'o', theme: 't', level: 'l', subject: 's', format: 'f' };
const GLYPH = { e: '✓', p: '≈', w: '✕' };
const STATUS_ORDER = ['tagged', 'not_found', 'external', 'empty', 'out_of_scope', 'robots', 'blocked_auth', 'absent', 'failed'];
const SKIPPED = ['owner', 'contact_person', 'logic', 'priority', 'review_frequency', 'chunking_enabled', 'page_offset'];
const RANK = { w: 0, p: 1, e: 2, '': 3 };
const V = { color: 'status', q: '', status: '', scope: '', topic: '', verdict: '', sort: 'id', dir: 1, shown: 60, open: new Set() };
let D = null, LOADED = false, WIRED = false;

const M = () => window.I18N.VAL[S.lang];
const num = (x, digits) => window.I18N.VALN[S.lang](x, digits);
const verdict = (r, f) => r.v ? r.v[KEY[f]] : '';
const fieldLevel = d => d.fields.level_BA_MA;
const fieldOf = (d, f) => f === 'level' ? fieldLevel(d) : d.fields[f];
const topicKey = r => r.expert + ' / ' + r.topic;
const norm = s => A.norm(s);

/* ---------- pieces ---------- */
const head = (title, text) => `<div class="sec-title"><div><h2>${esc(title)}</h2>${text ? `<p>${esc(text)}</p>` : ''}</div></div>`;
const mark = (v, tip) => v ? `<span class="vd vd-${v}"${tip ? ` data-tip="${esc(tip)}"` : ''}><span aria-hidden="true">${GLYPH[v]}</span><span class="sr">${esc(M().verdicts[v].name)}</span></span>` : `<span class="vd vd-n"${tip ? ` data-tip="${esc(tip)}"` : ''}><span class="sr">${esc(M().none)}</span></span>`;
const chips = list => list && list.length ? list.map(x => `<span class="vterm">${esc(x)}</span>`).join('') : `<span class="vnone">${esc(M().noTerm)}</span>`;

function heroHTML(d) {
  const m = M();
  const segs = FIELDS.map(f => {
    const x = fieldOf(d, f), w = d.weights[f], name = m.fields[f].name;
    return `<div class="cseg${w < 10 ? ' narrow' : ''}" style="flex:${w} 1 0" data-tip="${esc(name)}: ${num(x.score, 1)} % · ${esc(m.pts(w * x.score / 100))} / ${w}"><span class="cs-name">${esc(name)}</span><span class="cs-track"><i style="width:${x.score}%"></i></span><span class="cs-w">${w}</span></div>`;
  }).join('');
  const rows = FIELDS.map(f => {
    const x = fieldOf(d, f), w = d.weights[f];
    return `<tr><th scope="row">${esc(m.fields[f].name)}</th><td>${w}</td><td>${num(x.score, 1)} %</td><td>${num(w * x.score / 100, 1)}</td></tr>`;
  }).join('');
  return `<header class="val-hero">
    <div class="vh-text"><h1>${esc(m.title)}</h1><p class="lede">${esc(m.lead(d))}</p></div>
    <div class="vh-note">
      <div class="vn-num"><span class="vn-label">${esc(m.noteLabel)}</span><p class="vn-big"><b>${num(d.note, 1)}</b><span>${esc(m.outOf)}</span></p><p class="vn-sub">${esc(m.noteSub(d))}</p>
        <ul class="vn-alt">${m.alt(d).map(([v, t]) => `<li><b>${esc(v)}</b> ${esc(t)}</li>`).join('')}</ul></div>
      <div class="vn-comp"><h3>${esc(m.compTitle)}</h3><p class="psub">${esc(m.compText)}</p>
        <div class="comp-bar" role="img" aria-label="${esc(m.compTitle)}: ${num(d.note, 1)} ${esc(m.outOf)}">${segs}</div>
        <table class="comp-table"><thead><tr><th scope="col">${esc(m.colField)}</th><th scope="col">${esc(m.colWeight)}</th><th scope="col">${esc(m.colScore)}</th><th scope="col">${esc(m.colPoints)}</th></tr></thead>
          <tbody>${rows}</tbody><tfoot><tr><th scope="row">${esc(m.noteLabel)}</th><td>100</td><td></td><td>${num(d.note, 1)}</td></tr></tfoot></table></div>
    </div></header>`;
}

function methodHTML(d) {
  const m = M();
  const steps = `<ol class="steps vsteps">${m.steps(d).map(s => `<li><p class="st-n">${esc(s.name)}</p><p class="st-f">${esc(s.figure)}</p><p class="st-u">${esc(s.unit)}</p><p class="st-t">${esc(s.text)}</p></li>`).join('')}</ol>`;
  const bridge = `<div class="bridge"><div class="br-row br-head"><span>${esc(m.bridgeLeft)}</span><span></span><span>${esc(m.bridgeRight)}</span><span></span></div>`
    + FIELDS.map(f => { const x = m.fields[f]; return `<div class="br-row"><div class="br-a">${x.left.split(', ').map(c => `<code>${esc(c)}</code>`).join('')}</div><div class="br-mid"><span>${esc(x.how)}</span></div><div class="br-b"><b>${esc(x.name)}</b><span>${esc(x.right)}</span></div><div class="br-w">${esc(m.weight(d.weights[f]))}</div></div>`; }).join('')
    + `<div class="br-row br-skip"><div class="br-a">${SKIPPED.map(c => `<code>${esc(c)}</code>`).join('')}</div><div class="br-none">${esc(m.skipped)}</div></div></div>`;
  const verdicts = `<div class="vcards">${['e', 'p', 'w'].map(v => `<div class="vcard">${mark(v)}<div><b>${esc(m.verdicts[v].name)}</b><p>${esc(m.verdicts[v].text)}</p></div></div>`).join('')}</div>`;
  return head(m.methodTitle, m.methodText) + steps + head(m.bridgeTitle, m.bridgeText) + bridge + head(m.verdictTitle) + verdicts;
}

function squareClass(r) {
  if (V.color === 'status') return 'st-' + r.status;
  const v = verdict(r, V.color); return v ? 'vd-' + v : 'vd-n';
}
function waffleHTML(d) {
  const m = M();
  const squares = d.rows.map(r => {
    const st = m.statuses[r.status] || [r.status];
    const tip = V.color === 'status' ? st[0] : (verdict(r, V.color) ? m.verdicts[verdict(r, V.color)].name : m.none);
    return `<button type="button" class="wsq ${squareClass(r)}" data-v-row="${r.id}" data-tip="${esc(r.name)} · ${esc(tip)}" aria-label="${esc(r.name)}: ${esc(tip)}"></button>`;
  }).join('');
  let legend;
  if (V.color === 'status') {
    legend = STATUS_ORDER.filter(k => d.coverage[k]).map(k => `<button type="button" class="wleg" data-v-status="${k}"><i class="wsq st-${k}"></i><span><b>${esc(m.statuses[k][0])}</b><small>${esc(m.statuses[k][1])}</small></span><em>${num(d.coverage[k])}</em></button>`).join('');
  } else {
    const c = { e: 0, p: 0, w: 0, '': 0 }; for (const r of d.rows) c[verdict(r, V.color)]++;
    legend = ['e', 'p', 'w'].map(v => `<button type="button" class="wleg" data-v-verdict="${KEY[V.color]}:${v}"><i class="wsq vd-${v}"></i><span><b>${esc(m.verdicts[v].name)}</b></span><em>${num(c[v])}</em></button>`).join('')
      + `<div class="wleg"><i class="wsq vd-n"></i><span><b>${esc(m.none)}</b></span><em>${num(c[''])}</em></div>`;
  }
  return `<div class="waffle" id="v-waffle">${squares}</div><div class="wlegend">${legend}</div>`;
}
function coverageHTML(d) {
  const m = M();
  const options = [['status', m.colorStatus], ...FIELDS.map(f => [f, m.fields[f].name])];
  return `<div class="sec-title"><div><h2>${esc(m.covTitle)}</h2><p>${esc(m.covText(d))}</p></div>
    <div class="heat-ctrl"><span>${esc(m.colorBy)}</span><label class="selwrap"><span class="sr">${esc(m.colorBy)}</span><select id="v-color">${options.map(([v, l]) => `<option value="${v}"${v === V.color ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select></label></div></div>
    <div class="panel wpanel" id="v-cover">${waffleHTML(d)}</div>`;
}

function stack(x, attrs, label, sub) {
  const m = M(), parts = [['e', x.exact], ['p', x.partial], ['w', x.wrong]].filter(([, n]) => n);
  const bar = parts.map(([v, n]) => `<i class="vd-${v}" style="flex:${n} 1 0" data-tip="${esc(label)} · ${esc(m.verdicts[v].name)}: ${num(n)} (${num(n / x.n * 100, 0)} %)">${n / x.n > 0.07 ? `<span>${num(n)}</span>` : ''}</i>`).join('');
  return `<${attrs ? 'button type="button"' : 'div'} class="vbar" ${attrs || ''}><span class="vb-l"><b>${esc(label)}</b>${sub ? `<small>${esc(sub)}</small>` : ''}</span><span class="vb-t">${bar}</span><span class="vb-n">${num(x.n)}</span><span class="vb-s">${num(x.score, 1)}</span></${attrs ? 'button' : 'div'}>`;
}
function resultsHTML(d) {
  const m = M();
  const legend = `<div class="vlegend">${['e', 'p', 'w'].map(v => `<span>${mark(v)}${esc(m.verdicts[v].name)}</span>`).join('')}</div>`;
  const heads = `<div class="vbar vbar-head"><span></span><span></span><span class="vb-n">${esc(m.colRows)}</span><span class="vb-s">${esc(m.score)}</span></div>`;
  const fields = [
    stack(d.fields.organisation, '', m.fields.organisation.name, m.weight(d.weights.organisation)),
    stack(d.fields.theme, '', m.fields.theme.name, m.weight(d.weights.theme)),
    stack(d.fields.level_BA_MA, '', m.levelBA, m.weight(d.weights.level)),
    stack(d.fields.subject, '', m.fields.subject.name, m.weight(d.weights.subject)),
    stack(d.fields.format, '', m.fields.format.name, m.weight(d.weights.format)),
    stack(d.fields.level_Both, '', m.levelBoth, m.outside),
  ].join('');
  const scopes = d.by_scope.map(x => stack(x, `data-v-scope="${esc(x.key)}"`, x.key)).join('');
  const topics = [...d.by_topic].sort((a, b) => b.n - a.n).map(x => stack(x, `data-v-topic="${esc(x.expert + ' / ' + x.topic)}"`, x.topic, x.expert === x.topic ? '' : x.expert)).join('');
  const finds = `<div class="vfinds">${m.findings(d).map(f => `<div class="vfind"><h3>${esc(f.title)}</h3><p>${esc(f.text)}</p></div>`).join('')}</div>`;
  return `<div class="sec-title"><div><h2>${esc(m.resTitle)}</h2><p>${esc(m.resText)}</p></div>${legend}</div>
    <div class="panel vpanel">${heads}${fields}</div>
    <div class="vgrid"><div class="panel vpanel"><h3>${esc(m.byScope)}</h3><p class="psub">${esc(m.byHint)}</p>${heads}${scopes}</div>
      <div class="panel vpanel"><h3>${esc(m.byTopic)}</h3><p class="psub">${esc(m.byHint)}</p>${heads}${topics}</div></div>
    ${head(m.findTitle)}${finds}`;
}

function mappingHTML(d) {
  const m = M();
  const table = (rows, first) => `<div class="vt-wrap"><table class="vmap"><thead><tr><th scope="col">${esc(m.colCat)}</th><th scope="col">${esc(m.colRows)}</th><th scope="col">${esc(m.colExact)}</th><th scope="col">${esc(m.colPartial)}</th></tr></thead><tbody>${rows.map(r => `<tr><th scope="row">${first(r)}</th><td class="num">${num(r.rows)}</td><td>${chips(r.exact)}${r.rule ? `<p class="vrule">${esc(m.centralRule)}</p>` : ''}</td><td>${r.partial.length ? chips(r.partial) : '<span class="vnone">–</span>'}</td></tr>`).join('')}</tbody></table></div>`;
  return head(m.mapTitle, m.mapText)
    + `<details class="vdet" open><summary>${I('chev')}${esc(m.mapScope)}</summary>${table(d.mapping.scope, r => `<code>${esc(r.scope)}</code>`)}</details>`
    + `<details class="vdet"><summary>${I('chev')}${esc(m.mapTopic)}</summary>${table(d.mapping.topic, r => `<code>${esc(r.topic)}</code>${r.expert !== r.topic ? `<small>${esc(r.expert)}</small>` : ''}`)}</details>`
    + `<p class="model-note">${esc(m.termsLang)}</p>`
    + head(m.limitsTitle) + `<ul class="plist">${m.limits(d).map(x => `<li>${esc(x)}</li>`).join('')}</ul>`;
}

/* ---------- the table ---------- */
function filtered() {
  const q = norm(V.q).split(/\s+/).filter(Boolean);
  const [vf, vv] = V.verdict.split(':');
  const rows = D.rows.filter(r => {
    if (V.status && r.status !== V.status) return false;
    if (V.scope && r.scope !== V.scope) return false;
    if (V.topic && topicKey(r) !== V.topic) return false;
    if (V.verdict === 'any') { if (!r.v || !Object.values(r.v).some(v => v === 'p' || v === 'w')) return false; }
    else if (V.verdict && (!r.v || r.v[vf] !== vv)) return false;
    if (q.length) { r._s = r._s || norm([r.name, r.source, r.url, r.title, r.scope, r.expert, r.topic, ...(r.org || []), ...(r.themes || []), ...(r.levels || []), ...(r.types || [])].join(' ')); if (!q.every(w => r._s.includes(w))) return false; }
    return true;
  });
  const key = V.sort, get = KEY[key] ? r => RANK[verdict(r, key)] : key === 'id' ? r => r.id : key === 'topic' ? r => topicKey(r) : r => (r[key] || '').toString().toLowerCase();
  return rows.sort((a, b) => { const x = get(a), y = get(b); return (x < y ? -1 : x > y ? 1 : a.id - b.id) * V.dir; });
}
function detailHTML(r) {
  const m = M(), st = m.statuses[r.status] || [r.status, ''];
  const link = `<a class="btn" href="${esc(A.safeUrl(r.url))}" target="_blank" rel="noopener">${I('ext')}${esc(m.open)}</a>`;
  if (!r.v) return `<div class="vdetail"><p class="vwhy"><b>${esc(m.why)}</b> ${esc(st[0])} : ${esc(st[1])}${r.error ? ` <code>${esc(r.error)}</code>` : ''}</p><p class="vurl">${esc(r.url)}</p>${link}</div>`;
  const manual = { organisation: r.scope, theme: r.expert === r.topic ? r.topic : `${r.expert} / ${r.topic}`, level: r.level, subject: r.source || r.name, format: r.type };
  const found = { organisation: chips(r.org), theme: chips(r.themes), level: chips(r.levels), subject: `<span class="vtitle">${esc(r.title)}</span>`, format: `<code>${esc(r.format)}</code>` };
  const cells = FIELDS.map(f => { const v = verdict(r, f); return `<div class="vcmp"><div class="vc-h"><b>${esc(m.fields[f].name)}</b>${mark(v)}<span>${esc(v ? m.verdicts[v].name : m.none)}</span></div><dl><dt>${esc(m.dManual)}</dt><dd><code>${esc(manual[f])}</code></dd><dt>${esc(m.dFound)}</dt><dd>${found[f]}</dd></dl></div>`; }).join('');
  return `<div class="vdetail"><div class="vcmps">${cells}</div>
    <dl class="vextra"><div><dt>${esc(m.dTypes)}</dt><dd>${chips(r.types)}</dd></div><div><dt>${esc(m.dPublics)}</dt><dd>${chips(r.publics)}</dd></div></dl>
    <p class="vurl">${esc(r.url)}</p>${link}</div>`;
}
function tableHTML() {
  const m = M(), rows = filtered(), shown = rows.slice(0, V.shown);
  const th = (key, label, cls) => `<th scope="col"${cls ? ` class="${cls}"` : ''} aria-sort="${V.sort === key ? (V.dir > 0 ? 'ascending' : 'descending') : 'none'}"><button type="button" data-v-sort="${key}">${esc(label)}<span class="vsort" aria-hidden="true">${V.sort === key ? (V.dir > 0 ? '↑' : '↓') : ''}</span></button></th>`;
  const body = shown.map(r => {
    const st = (m.statuses[r.status] || [r.status])[0], open = V.open.has(r.id);
    const marks = FIELDS.map(f => `<td class="vc">${r.v ? mark(verdict(r, f), `${m.fields[f].name} : ${verdict(r, f) ? m.verdicts[verdict(r, f)].name : m.none}`) : ''}</td>`).join('');
    return `<tr class="vrow${open ? ' open' : ''}" data-v-toggle="${r.id}" tabindex="0" aria-expanded="${open}"><td class="num">${r.id}</td><td class="vname"><b>${esc(r.source || r.name)}</b><small>${esc(A.shortUrl ? A.shortUrl(r.url) : r.url)}</small></td><td><code>${esc(r.scope)}</code></td><td>${esc(r.level)}</td><td class="vtopic">${esc(r.topic)}${r.expert !== r.topic ? `<small>${esc(r.expert)}</small>` : ''}</td><td><span class="vstatus"><i class="wsq st-${r.status}"></i>${esc(st)}</span></td>${marks}</tr>`
      + (open ? `<tr class="vrow-d"><td colspan="11">${detailHTML(r)}</td></tr>` : '');
  }).join('');
  $('#v-count').textContent = m.count(rows.length, D.rows.length);
  $('#v-reset').hidden = !(V.q || V.status || V.scope || V.topic || V.verdict);
  $('#v-table').innerHTML = rows.length ? `<table class="vtable"><thead><tr>${th('id', '#', 'num')}${th('source', m.thName)}${th('scope', m.thScope)}${th('level', m.thLevel)}${th('topic', m.thTopic)}${th('status', m.thStatus)}${FIELDS.map(f => th(f, m.fields[f].name, 'vc')).join('')}</tr></thead><tbody>${body}</tbody></table>` : `<div class="empty"><b>${esc(m.noResult)}</b></div>`;
  $('#v-more').innerHTML = rows.length > V.shown ? `<button type="button" class="btn" data-v-more>${esc(m.more)} (${num(rows.length - V.shown)})</button>` : '';
}
function tableShell(d) {
  const m = M();
  const sel = (id, value, options) => `<label class="selwrap"><span class="sr">${esc(options[0][1])}</span><select id="${id}">${options.map(([v, l]) => `<option value="${esc(v)}"${v === value ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select></label>`;
  const topics = [...new Set(d.rows.map(topicKey))].sort();
  const verdicts = [['', m.vAll], ['any', m.vAny], ...FIELDS.flatMap(f => ['w', 'p'].map(v => [`${KEY[f]}:${v}`, m.vOf(m.fields[f].name, m.verdicts[v].name)]))];
  return head(m.tableTitle, m.tableText) + `<div class="vfilters" id="v-filters">
      <label class="search vsearch">${I('search')}<span class="sr">${esc(m.search)}</span><input id="v-q" type="search" autocomplete="off" spellcheck="false" placeholder="${esc(m.search)}" value="${esc(V.q)}"></label>
      ${sel('v-status', V.status, [['', m.allStatus], ...STATUS_ORDER.filter(k => d.coverage[k]).map(k => [k, m.statuses[k][0]])])}
      ${sel('v-scope', V.scope, [['', m.allScope], ...d.by_scope.map(x => [x.key, x.key])])}
      ${sel('v-topic', V.topic, [['', m.allTopic], ...topics.map(x => [x, x])])}
      ${sel('v-verdict', V.verdict, verdicts)}
    </div>
    <div class="vbarline"><span class="status" id="v-count" aria-live="polite"></span><button type="button" class="btn" id="v-reset" data-v-reset hidden>${esc(m.reset)}</button><button type="button" class="btn" data-v-csv>${I('down')}${esc(m.csv)}</button></div>
    <div class="vt-wrap" id="v-table"></div><div class="loadmore" id="v-more"></div>`;
}

function csv() {
  const m = M(), cols = ['id', 'name', 'data_source', 'url', 'scope', 'BA/MA', 'expert', 'topic', 'source_type', 'status', 'found_title', 'found_organisation', 'found_themes', 'found_study_level', 'found_document_type', ...FIELDS.map(f => 'verdict_' + f)];
  const word = { e: 'exact', p: 'partial', w: 'wrong', '': '' };
  const q = v => /[",\n;]/.test(v = String(v ?? '')) ? '"' + v.replace(/"/g, '""') + '"' : v;
  const lines = filtered().map(r => [r.id, r.name, r.source, r.url, r.scope, r.level, r.expert, r.topic, r.type, r.status, r.title, (r.org || []).join(' | '), (r.themes || []).join(' | '), (r.levels || []).join(' | '), (r.types || []).join(' | '), ...FIELDS.map(f => word[verdict(r, f)])].map(q).join(','));
  const blob = new Blob(['﻿' + [cols.join(','), ...lines].join('\n')], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'askuzh-validation.csv'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  void m;
}

/* ---------- events ---------- */
function toTable() { V.shown = 60; render(); requestAnimationFrame(() => $('#v-filters').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })); }
function wire(el) {
  el.addEventListener('click', e => {
    const t = e.target.closest('[data-v-row],[data-v-status],[data-v-verdict],[data-v-scope],[data-v-topic],[data-v-sort],[data-v-toggle],[data-v-more],[data-v-reset],[data-v-csv]');
    if (!t || e.target.closest('.vrow-d a')) return;
    const ds = t.dataset;
    if ('vRow' in ds) { Object.assign(V, { q: '', status: '', scope: '', topic: '', verdict: '', sort: 'id', dir: 1 }); V.open = new Set([+ds.vRow]); V.shown = Math.max(60, +ds.vRow + 5); render(); requestAnimationFrame(() => el.querySelector(`[data-v-toggle="${ds.vRow}"]`)?.scrollIntoView({ block: 'center' })); }
    else if ('vStatus' in ds) { V.status = V.status === ds.vStatus ? '' : ds.vStatus; V.verdict = ''; toTable(); }
    else if ('vVerdict' in ds) { V.verdict = ds.vVerdict; V.status = ''; toTable(); }
    else if ('vScope' in ds) { V.scope = ds.vScope; V.topic = ''; V.verdict = ''; toTable(); }
    else if ('vTopic' in ds) { V.topic = ds.vTopic; V.scope = ''; V.verdict = ''; toTable(); }
    else if ('vSort' in ds) { if (V.sort === ds.vSort) V.dir = -V.dir; else { V.sort = ds.vSort; V.dir = 1; } tableHTML(); }
    else if ('vToggle' in ds) { const id = +ds.vToggle; V.open.has(id) ? V.open.delete(id) : V.open.add(id); tableHTML(); }
    else if ('vMore' in ds) { V.shown += 100; tableHTML(); }
    else if ('vReset' in ds) { Object.assign(V, { q: '', status: '', scope: '', topic: '', verdict: '', shown: 60 }); render(); }
    else if ('vCsv' in ds) csv();
  });
  el.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.vrow')) { e.preventDefault(); e.target.click(); } });
  let timer = 0;
  el.addEventListener('input', e => { if (e.target.id === 'v-q') { clearTimeout(timer); timer = setTimeout(() => { V.q = e.target.value; V.shown = 60; tableHTML(); }, 140); } });
  el.addEventListener('change', e => {
    const id = e.target.id;
    if (id === 'v-color') { V.color = e.target.value; $('#v-cover').innerHTML = waffleHTML(D); return; }
    const key = { 'v-status': 'status', 'v-scope': 'scope', 'v-topic': 'topic', 'v-verdict': 'verdict' }[id];
    if (key) { V[key] = e.target.value; V.shown = 60; tableHTML(); }
  });
}

function render() {
  const el = $('#view-validation'), m = M();
  if (!D) {
    el.innerHTML = LOADED ? `<div class="empty"><b>${esc(m.noData)}</b>${esc(m.noDataHint)}<div><pre class="cmd" style="display:inline-block;margin-top:14px;text-align:left">python benchmarks/catalogue_validation.py --dest browser/validation</pre></div></div>` : '';
    return;
  }
  el.innerHTML = `<div class="val">${heroHTML(D)}${methodHTML(D)}${coverageHTML(D)}${resultsHTML(D)}${mappingHTML(D)}${tableShell(D)}</div>`;
  tableHTML();
}

A.views.validation = function () {
  const el = $('#view-validation');
  if (!WIRED) { wire(el); WIRED = true; }
  if (LOADED) return render();
  fetch('validation/validation.json').then(r => r.ok ? r.json() : null).catch(() => null).then(d => {
    D = d && d.kind === 'catalogue_validation' ? d : null; LOADED = true;
    if (S.tab === 'validation') render();
  });
};
})();
