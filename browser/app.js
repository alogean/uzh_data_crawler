/* askUZH catalogue: data loading, state, masthead, toolbar, the Catalogue tab and the document sheet.
   The other tabs (stats.js, taxo.js, docs.js, export.js) register themselves in App.views. */
(() => {
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const norm = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const cssVar = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const pct = (n, d) => d ? Math.round(n / d * 100) : 0;
const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* private window */ } } };
const ICONS = {
  x: '<path d="M4 4l8 8M12 4l-8 8"/>', chev: '<path d="M6 3.5l4.5 4.5L6 12.5"/>', left: '<path d="M10 3.5L5.5 8l4.5 4.5"/>', right: '<path d="M6 3.5l4.5 4.5L6 12.5"/>',
  ext: '<path d="M9 3h4v4M13 3L7.5 8.5M11 9.5V13H3V5h3.5"/>', copy: '<rect x="5.5" y="5.5" width="7.5" height="7.5" rx="1.5"/><path d="M10.5 5.5V4A1.5 1.5 0 009 2.5H4A1.5 1.5 0 002.5 4v5A1.5 1.5 0 004 10.5h1.5"/>',
  search: '<circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5L14 14"/>', sliders: '<path d="M2.5 4.5h7M12.5 4.5h1M2.5 11.5h1M6.5 11.5h7"/><circle cx="11" cy="4.5" r="1.5"/><circle cx="5" cy="11.5" r="1.5"/>',
  theme: '<circle cx="8" cy="8" r="5.5"/><path d="M8 2.5a5.5 5.5 0 000 11z" fill="currentColor"/>',
  down: '<path d="M8 2.5v8M4.5 7.5L8 11l3.5-3.5M3 13.5h10"/>',
  github: '<path stroke="none" fill="currentColor" d="M8 .2a8 8 0 00-2.5 15.6c.4.1.5-.2.5-.4v-1.4c-2.2.5-2.7-1-2.7-1-.4-.9-.9-1.2-.9-1.2-.7-.5.1-.5.1-.5.8.1 1.2.8 1.2.8.7 1.2 1.9.9 2.3.7.1-.5.3-.9.5-1.1-1.8-.2-3.6-.9-3.6-4 0-.9.3-1.6.8-2.1-.1-.2-.4-1 .1-2.1 0 0 .7-.2 2.2.8a7.5 7.5 0 014 0c1.5-1 2.2-.8 2.2-.8.4 1.1.2 1.9.1 2.1.5.6.8 1.3.8 2.1 0 3.1-1.9 3.7-3.7 3.9.3.3.6.8.6 1.5v2.2c0 .2.1.5.6.4A8 8 0 008 .2"/>',
};
const I = n => `<svg class="ic" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n]}</svg>`;

/* ---------- state ---------- */
const LANGS = ['fr', 'de', 'en'];
const TABS = ['catalogue', 'stats', 'taxonomy', 'validation', 'documentation', 'export'];
const S = {
  lang: 'fr', tab: 'catalogue', q: '', site: '', folder: '', nodes: new Set(), f: {}, sort: 'tax', shown: 60,
  openAx: new Set(), open: new Set(), fopen: new Set(), all: new Set(),
  colorAx: 'themes', statAx: 'themes', heat: 'site', tx: { src: 'run', axis: null, node: null },
};
const T = () => window.I18N.UI[S.lang];
const fmtN = n => Number(n).toLocaleString(window.I18N.LOCALE[S.lang]);
let RUN = null, REF = null, HIST = [], DOCS = [], N = 0;
let RT = { axes: [], node: new Map() }, RF = { axes: [], node: new Map() };
let TERMS = [], FILTERED = [], FSET = new Set(), CNT = new Map(), LIST = [], CUR = -1, LAST_FOCUS = null;

/* ---------- taxonomies ---------- */
function buildTree(axes, kind) {
  const out = { axes: [], node: new Map() };
  for (const a of axes || []) {
    const ax = { id: a.id, labels: a.labels || {}, definition: a.definition, roots: [], nodes: [], kind };
    for (const n of a.nodes || []) { const x = { ...n, axis: ax, children: [], kind }; out.node.set(n.id, x); ax.nodes.push(x); }
    for (const x of ax.nodes) {
      const p = x.parent ? out.node.get(x.parent) : null;
      if (p && p.axis === ax) { x.up = p; p.children.push(x); } else ax.roots.push(x);
    }
    const walk = (x, depth, root) => { x.depth = depth; x.root = root; x.size = 0; for (const c of x.children) x.size += 1 + walk(c, depth + 1, root); return x.size; };
    ax.roots.forEach(r => walk(r, 0, r));
    const weigh = x => { x.w = kind === 'run' ? (x.documents_below ?? x.documents ?? 0) : x.size + 1; x.children.forEach(weigh); };
    ax.roots.forEach(weigh);
    if (kind === 'run') { const sort = list => { list.sort((a, b) => b.w - a.w); list.forEach(x => sort(x.children)); }; sort(ax.roots); }
    ax.roots.forEach((r, i) => { r.rank = i; r.cv = i < 9 ? '0' + (i + 1) : '00'; });
    out.axes.push(ax);
  }
  return out;
}
/* Colour groups: the terms of an axis that get a colour. They are its first level, except on the reference
   organisation axis, whose single first-level term is the university: there each faculty and the central
   services get a colour, the rest of the university one more, and what the reference does not know is grey. */
function setGroups() {
  for (const ax of RT.axes) {
    ax.groups = ax.roots;
    for (const x of ax.nodes) x.grp = x.root;
    if (!ax.full) continue;
    const g = [...(RT.node.get('fakultaeten')?.children || []), RT.node.get('services_centraux')].filter(x => x && x.axis === ax);
    if (!g.length) continue;
    g.sort((a, b) => b.w - a.w);
    g.forEach((x, i) => { x.cv = i < 8 ? '0' + (i + 1) : '00'; x.rank = i; });
    ax.roots.forEach((r, i) => { r.cv = r.id === 'universitaet' ? '09' : '00'; r.rank = g.length + i; });
    const mark = (x, grp) => { x.grp = grp; x.children.forEach(c => mark(c, grp)); };
    g.forEach(x => mark(x, x));
    ax.groups = [...g, ...ax.roots];
  }
}
const lab = x => !x ? '' : (x.labels?.[S.lang] || x.labels?.fr || x.labels?.de || x.labels?.en || x.id);
const cv = x => x ? (x.grp || x.root).cv : '00';
const pathOf = x => { const p = []; for (let y = x; y; y = y.up) p.unshift(y); return p; };
const pathLab = x => pathOf(x).map(lab).join(' › ');
const axisOf = id => RT.axes.find(a => a.id === id);

/* The organisation axis of the catalogue is the reference one, whole: every unit of the university is there, with or
   without documents. Each organisation term of the run is replaced by the reference node that carries its id or one
   of its names; the terms the reference does not know are kept under one extra node. */
const OUTSIDE = { id: 'hors_reference', parent: null, origin: 'group', labels: { fr: 'Hors de la référence', de: 'Ausserhalb der Referenz', en: 'Not in the reference' } };
function mergeOrganisation() {
  const ref = REF?.axes?.find(a => a.id === 'organisation'), run = RUN?.axes?.find(a => a.id === 'organisation');
  if (!ref || !run) return;
  const active = ref.nodes.filter(n => n.status !== 'deprecated'), byId = new Map(active.map(n => [n.id, n])), byName = new Map();
  for (const field of ['labels', 'alt_labels']) for (const n of active) for (const v of Object.values(n[field] || {}).flat()) { const k = norm(v); if (k && !byName.has(k)) byName.set(k, n); }
  const to = new Map();
  for (const n of run.nodes) {
    let hit = byId.get(n.id);
    for (const v of [...Object.values(n.labels || {}), ...Object.values(n.alt_labels || {}).flat()]) { if (hit) break; hit = byName.get(norm(v)); }
    if (hit) to.set(n.id, hit.id);
  }
  const left = run.nodes.filter(n => !to.has(n.id)), leftIds = new Set(left.map(n => n.id));
  const nodes = [...active.map(n => ({ ...n, documents: 0, documents_below: 0 })),
    ...(left.length ? [{ ...OUTSIDE, documents: 0, documents_below: 0 }] : []),
    ...left.map(n => ({ ...n, parent: leftIds.has(n.parent) ? n.parent : OUTSIDE.id, documents: 0, documents_below: 0 }))];
  const at = new Map(nodes.map(n => [n.id, n])), old = new Set(run.nodes.map(n => n.id));
  for (const d of RUN.documents) {
    const mapped = [...new Set((d.nodes || []).map(id => (old.has(id) ? to.get(id) || id : id)))], seen = new Set();
    d.nodes = mapped;
    for (const id of mapped) { const n = at.get(id); if (!n) continue; n.documents++; for (let y = n; y; y = at.get(y.parent)) seen.add(y); }
    for (const n of seen) n.documents_below++;
  }
  for (const s of RUN.sites || []) if (to.has(s.unit)) s.unit = to.get(s.unit);
  RUN.axes[RUN.axes.indexOf(run)] = { ...run, labels: ref.labels || run.labels, definition: ref.definition, nodes, full: true };
}

/* ---------- attributes used as filters and in the statistics ---------- */
const sizeBand = c => c < 2000 ? '0' : c < 10000 ? '1' : c < 50000 ? '2' : '3';
const DIMS = {
  kind: { label: () => T().format, get: d => d.kind, fmt: v => T().kind[v] || v, order: ['html', 'pdf', 'word', 'excel', 'other'] },
  site: { label: () => T().site, get: d => d.site },
  depth: { label: () => T().depth, get: d => String(d.depth ?? ''), num: true },
  size: { label: () => T().size, get: d => sizeBand(d.chars || 0), fmt: v => T().sizeBands[+v], order: ['0', '1', '2', '3'] },
};
const val = (d, k) => DIMS[k].get(d);
const vlabel = (k, v) => v === '' ? T().noValue : (DIMS[k].fmt ? DIMS[k].fmt(v) : v);
function dimValues(k) {
  const m = new Map(); for (const d of DOCS) { const v = val(d, k); m.set(v, (m.get(v) || 0) + 1); }
  if (DIMS[k].order) return DIMS[k].order.filter(v => m.has(v));
  if (DIMS[k].num) return [...m.keys()].sort((a, b) => (a === '') - (b === '') || a - b);
  return [...m.keys()].sort((a, b) => m.get(b) - m.get(a));
}

/* ---------- filtering ---------- */
const inFolder = (d, f) => d.fp === f || d.fp.startsWith(f + '/');
function match(d, except) {
  for (const t of TERMS) if (!d._s.includes(t)) return false;
  if (S.site && except !== 'site') {
    if (d.site !== S.site) return false;
    if (S.folder && except !== 'folder' && !inFolder(d, S.folder)) return false;
  }
  if (except !== 'nodes') for (const n of S.nodes) if (!d.cl.has(n)) return false;
  for (const k in S.f) { if (k === except) continue; const set = S.f[k]; if (set.size && !set.has(val(d, k))) return false; }
  return true;
}
/* The term that colours a document: its first one, or on an axis with colour groups the first one inside a group. */
const prim = (d, ax) => { const l = d.ax[ax || S.colorAx]; return l && (l.find(x => x.grp && x.grp !== x.root) || l[0]); };
const SORTS = {
  tax: (x, y) => x._tk.localeCompare(y._tk) || x.T.localeCompare(y.T),
  title: (x, y) => x.T.localeCompare(y.T),
  site: (x, y) => x.site.localeCompare(y.site) || x.fp.localeCompare(y.fp) || x.T.localeCompare(y.T),
  size: (x, y) => (y.chars || 0) - (x.chars || 0),
};
function countNodes(list) {
  const m = new Map();
  for (const d of list) for (const id of d.cl) m.set(id, (m.get(id) || 0) + 1);
  return m;
}
/* T and X are the title and the first paragraph of a document in the language of the interface. */
const translated = () => !RUN || S.lang === RUN.lang || (RUN.langs || []).includes(S.lang);
const kwt = w => RUN?.keywords?.[S.lang]?.[w] || w;
function rekey() {
  for (const d of DOCS) { d.T = d.titles?.[S.lang] || d.title; d.X = d.excerpts?.[S.lang] || d.excerpt; }
  for (const d of DOCS) { const p = prim(d), g = p && (p.grp || p.root); d._tk = p ? String(g.rank).padStart(3, '0') + norm(g === p ? '' : lab(p)) : '999'; }
  MOS.order = [...DOCS].sort(SORTS.tax);
}
function update() {
  FILTERED = DOCS.filter(d => match(d)).sort(SORTS[S.sort]);
  FSET = new Set(FILTERED.map(d => d.i));
  CNT = countNodes(FILTERED);
  renderLegend(); drawMosaic(); renderToolbar(); renderActive();
}
function reset() { S.shown = 60; update(); }
function toggleNode(id, forceOn) {
  if (S.nodes.has(id) && !forceOn) S.nodes.delete(id);
  else { S.nodes.add(id); const x = RT.node.get(id); if (x) { S.openAx.add(x.axis.id); for (let y = x.up; y; y = y.up) S.open.add(y.id); } }
  reset();
}
function toggleFacet(k, v) {
  const set = S.f[k] || (S.f[k] = new Set());
  set.has(v) ? set.delete(v) : set.add(v);
  if (!set.size) delete S.f[k];
  reset();
}
function setSite(site) { S.site = S.site === site ? '' : site; S.folder = ''; S.fopen.clear(); reset(); }
function clearAll() { S.q = ''; TERMS = []; $('#q').value = ''; S.site = ''; S.folder = ''; S.nodes.clear(); S.f = {}; reset(); }
const hasFilters = () => !!(TERMS.length || S.site || S.nodes.size || Object.keys(S.f).length);
function hl(text) {
  const s = String(text || ''); if (!TERMS.length) return esc(s);
  const chars = [...s];
  const n = chars.map(c => { const x = norm(c); return x.length === 1 ? x : ' '; }).join('');
  const marks = new Uint8Array(chars.length);
  for (const t of TERMS) { let i = 0; while ((i = n.indexOf(t, i)) >= 0) { marks.fill(1, i, i + t.length); i += t.length; } }
  let out = '', on = false;
  chars.forEach((c, i) => { if (marks[i] && !on) { out += '<mark>'; on = true; } if (!marks[i] && on) { out += '</mark>'; on = false; } out += esc(c); });
  return out + (on ? '</mark>' : '');
}
const shortUrl = u => String(u || '').replace(/^https?:\/\/(www\.)?/, '').replace(/jcr:[0-9a-f-]{16,}/i, 'jcr:…');
const safeUrl = u => /^https?:\/\//.test(u || '') ? esc(u) : '#';
function topicHTML(d) {
  const p = prim(d);
  if (!p) return `<span class="topic none"><i class="sw" style="--c:var(--t00)"></i>${esc(T().noTerm)}</span>`;
  return `<span class="topic"><i class="sw" style="--c:var(--t${cv(p)})"></i><span><b>${esc(lab(p.grp || p.root))}</b>${p !== (p.grp || p.root) ? ` <span class="sep">›</span> ${esc(lab(p))}` : ''}</span></span>`;
}
function fmtDate(iso, withTime) {
  const t = Date.parse(iso || ''); if (isNaN(t)) return iso || '';
  return new Date(t).toLocaleString(window.I18N.LOCALE[S.lang], withTime ? { dateStyle: 'medium', timeStyle: 'short' } : { dateStyle: 'medium' });
}

/* ---------- masthead ---------- */
function renderStatic() {
  const t = T();
  document.documentElement.lang = S.lang; document.title = t.title;
  $('#langs').setAttribute('aria-label', t.language);
  $('#langs').innerHTML = LANGS.map(l => `<button type="button" data-lang="${l}" aria-pressed="${l === S.lang}">${l}</button>`).join('');
  $('#theme').setAttribute('aria-label', t.theme); $('#theme').dataset.tip = t.theme;
  $('#github').setAttribute('aria-label', t.github); $('#github').dataset.tip = t.github;
  $('#tabs').setAttribute('aria-label', t.views);
  $('#tabs').innerHTML = TABS.map(k => `<button type="button" class="tab" role="tab" id="tab-${k}" data-tab="${k}" aria-controls="view-${k}" aria-selected="${k === S.tab}">${esc(t.tabs[k])}</button>`).join('');
  $('#q').placeholder = t.search; $('#q-label').textContent = t.searchLabel;
  $('#facets').setAttribute('aria-label', t.facetsAria); $('#facets-title').textContent = t.filters;
  $('#facets-close').setAttribute('aria-label', t.closeFilters);
  $('#facet-toggle').innerHTML = I('sliders') + esc(t.facetToggle);
  $('#sort-label').textContent = t.sortLabel;
  $('#sort').innerHTML = [['tax', t.sortTax], ['title', t.sortTitle], ['site', t.sortSite], ['size', t.sortSize]].map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join('');
  $('#sort').value = S.sort;
  $('#d-prev').setAttribute('aria-label', t.prev); $('#d-next').setAttribute('aria-label', t.next); $('#d-close').setAttribute('aria-label', t.close);
  $('#h1').innerHTML = t.h1After ? `${esc(t.h1)} <span class="soft">askUZH</span>` : `<span class="soft">askUZH</span> ${esc(t.h1)}`;
  $('#eyebrow').textContent = [t.eyebrow(REF?.version || '–'), ...(RUN ? RUN.sites.map(s => s.site.replace(/\.uzh\.ch$/, '')) : [])].join(' · ');
  const figs = [];
  if (RUN) {
    $('#lede').textContent = t.lede({ docs: N, sites: RUN.sites.length, date: fmtDate(RUN.started_at), axes: RT.axes.length, nodes: RT.node.size });
    figs.push([fmtN(N), t.fDocs], [RUN.sites.length, t.fSites], [RT.axes.length, t.fAxes], [fmtN(RT.node.size), t.fTerms]);
    $('#mos-title').textContent = t.mosTitle; $('#mos-axis-label').textContent = t.mosAxis;
    $('#mos-axis').innerHTML = RT.axes.map(a => `<option value="${esc(a.id)}">${esc(lab(a))}</option>`).join('');
    $('#mos-axis').value = S.colorAx;
    $('#mos-note').innerHTML = `<i></i>${esc(t.mosNote)}`;
    $('#mosaic').setAttribute('aria-label', t.mosAria(N));
  } else $('#lede').textContent = t.ledeNoRun;
  if (REF) figs.push([fmtN(RF.node.size), t.fRef]);
  $('#figs').innerHTML = figs.map(([v, l]) => `<div><dt>${esc(l)}</dt><dd>${v}</dd></div>`).join('');
  $('#mosaic-box').hidden = !RUN;
  $('#search-box').hidden = !RUN; $('#count').hidden = !RUN;
}
function renderLegend() {
  if (!RUN) return;
  const ax = axisOf(S.colorAx), grouped = ax.groups !== ax.roots, own = new Map();
  if (grouped) for (const d of FILTERED) { const p = prim(d, ax.id); if (p) own.set(p.grp, (own.get(p.grp) || 0) + 1); }
  const count = r => grouped ? own.get(r) || 0 : CNT.get(r.id) || 0;
  $('#famlegend').innerHTML = ax.groups.filter(r => count(r) || S.nodes.has(r.id)).map(r =>
    `<button type="button" class="fambtn" data-node="${esc(r.id)}" aria-pressed="${S.nodes.has(r.id)}"><i class="sw" style="--c:var(--t${r.cv})"></i>${esc(grouped && r.id === 'universitaet' ? T().mosOther : lab(r))}<span class="n">${count(r)}</span></button>`).join('');
  $('#mos-status').textContent = FILTERED.length === N ? T().mosAll(N) : T().mosSome(FILTERED.length, N);
}
const MOS = { el: $('#mosaic'), rows: 1, pitch: 8, hover: -1, order: [] };
function drawMosaic() {
  const c = MOS.el, W = c.clientWidth; if (!W || !RUN) return;
  const n = MOS.order.length;
  const p0 = Math.max(7, Math.min(13, Math.sqrt(W * 118 / n)));
  const cols = Math.max(12, Math.floor(W / p0));
  const rows = Math.ceil(n / cols);
  const p = W / cols, H = Math.ceil(rows * p);
  MOS.rows = rows; MOS.pitch = p;
  const dpr = window.devicePixelRatio || 1;
  c.style.height = H + 'px';
  if (c.width !== Math.round(W * dpr) || c.height !== Math.round(H * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
  const ctx = c.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
  const col = {}; for (let i = 0; i <= 9; i++) col['0' + i] = cssVar('--t0' + i);
  const off = cssVar('--surface-3'), ink = cssVar('--ink');
  const s = Math.max(2, p - 1.8), rr = Math.min(2.4, s / 3.4);
  MOS.order.forEach((d, k) => {
    const x = Math.floor(k / rows) * p, y = (k % rows) * p;
    ctx.fillStyle = FSET.has(d.i) ? col[cv(prim(d))] : off;
    ctx.beginPath(); if (ctx.roundRect) ctx.roundRect(x, y, s, s, rr); else ctx.rect(x, y, s, s); ctx.fill();
  });
  if (MOS.hover >= 0) {
    const k = MOS.hover, x = Math.floor(k / rows) * p, y = (k % rows) * p;
    ctx.strokeStyle = ink; ctx.lineWidth = 1.6; ctx.strokeRect(x - 1.2, y - 1.2, s + 2.4, s + 2.4);
  }
}
function mosaicIndex(e) {
  const r = MOS.el.getBoundingClientRect();
  const cx = Math.floor((e.clientX - r.left) / MOS.pitch), cy = Math.floor((e.clientY - r.top) / MOS.pitch);
  if (cx < 0 || cy < 0 || cy >= MOS.rows) return -1;
  const k = cx * MOS.rows + cy;
  return k < MOS.order.length ? k : -1;
}
MOS.el.addEventListener('pointermove', e => {
  const k = mosaicIndex(e);
  if (k !== MOS.hover) { MOS.hover = k; drawMosaic(); }
  if (k < 0) { hideTip(); return; }
  const d = MOS.order[k], p = prim(d);
  showTip(`<b>${esc(d.T)}</b><span>${esc(p ? pathLab(p) : T().noTerm)}${FSET.has(d.i) ? '' : ' · ' + esc(T().outFilter)}</span>`, e);
});
MOS.el.addEventListener('pointerleave', () => { MOS.hover = -1; drawMosaic(); hideTip(); });
MOS.el.addEventListener('click', e => { const k = mosaicIndex(e); if (k >= 0) openDrawer(MOS.order[k].i, MOS.order.filter(d => FSET.has(d.i))); });

/* ---------- toolbar ---------- */
function renderToolbar() {
  const t = T();
  let h = '';
  const chip = (attrs, small, v) => `<button type="button" class="chip" ${attrs} title="${esc(t.removeFilter)}"><small>${esc(small)}</small><span class="cv">${esc(v)}</span>${I('x')}</button>`;
  if (S.q.trim()) h += chip('data-rm-k="q"', t.chipSearch, `«${S.q.trim()}»`);
  if (S.site) h += chip('data-rm-k="site"', t.chipSite, S.site);
  if (S.site && S.folder) h += chip('data-rm-k="folder"', t.chipFolder, S.folder);
  for (const id of S.nodes) { const x = RT.node.get(id); if (x) h += chip(`data-rm-k="node" data-rm-v="${esc(id)}"`, lab(x.axis), lab(x)); }
  for (const k in S.f) for (const v of S.f[k]) h += chip(`data-rm-k="${k}" data-rm-v="${esc(v)}"`, DIMS[k].label(), vlabel(k, v));
  $('#chips').innerHTML = h ? h + `<button type="button" class="linkbtn" data-clear>${esc(t.clear)}</button>` : '';
  $('#count').innerHTML = RUN ? t.countOf(FILTERED.length, N) : '';
  requestAnimationFrame(() => document.documentElement.style.setProperty('--toolbar-h', $('#toolbar').offsetHeight + 'px'));
}
function applyTab() {
  TABS.forEach(t => { $('#tab-' + t).setAttribute('aria-selected', String(t === S.tab)); $('#view-' + t).hidden = t !== S.tab; });
  const bar = $('#tabs'), on = $('#tab-' + S.tab);
  if (bar.scrollWidth > bar.clientWidth) bar.scrollLeft = on.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2;
}
const views = { catalogue() { renderFacets(); renderCards(); } };
function renderActive() { views[S.tab]?.(); }
function route() {
  const [tab, a, b] = decodeURIComponent(location.hash.slice(1)).split('/');
  if (tab === 'doc') {
    S.tab = 'catalogue'; applyTab(); renderActive();
    const d = DOCS.find(x => x.id === a); if (d) openDrawer(d.i, FILTERED.includes(d) ? FILTERED : [d], true);
    return;
  }
  closeDrawer(true);
  S.tab = TABS.includes(tab) ? tab : 'catalogue';
  if (S.tab === 'taxonomy' && (a === 'ref' || a === 'run')) { S.tx.src = a; S.tx.node = b || null; S.tx.axis = null; }
  applyTab(); renderActive();
}
function go(hash) { if (location.hash !== '#' + hash) location.hash = hash; else route(); }
addEventListener('hashchange', route);

/* ---------- catalogue: entry points, taxonomy tree, filters ---------- */
function facetCounts(k) {
  const m = new Map();
  for (const d of DOCS) { if (!match(d, k)) continue; const v = val(d, k); m.set(v, (m.get(v) || 0) + 1); }
  return m;
}
function facetGroup(k) {
  const cnt = facetCounts(k), sel = S.f[k], max = Math.max(1, ...cnt.values());
  return `<div class="fgrp"><div class="fh"><span>${esc(DIMS[k].label())}</span></div>` + dimValues(k).map(v => {
    const n = cnt.get(v) || 0, on = !!sel?.has(v);
    return `<button type="button" class="frow${n || on ? '' : ' zero'}" role="checkbox" aria-checked="${on}" data-fk="${k}" data-fv="${esc(v)}" style="--w:${n / max * 100}"><span class="cb"></span><span class="fl${v === '' ? ' nov' : ''}">${esc(vlabel(k, v))}</span><span class="n">${n}</span></button>`;
  }).join('') + '</div>';
}
function folderTree() {
  const root = { kids: new Map() };
  for (const d of DOCS) {
    if (!match(d, 'folder')) continue;
    let at = root, path = '';
    for (const part of d.folders || []) {
      path = path ? path + '/' + part : part;
      if (!at.kids.has(part)) at.kids.set(part, { name: part, path, kids: new Map(), n: 0 });
      at = at.kids.get(part); at.n++;
    }
  }
  const row = f => {
    const kids = [...f.kids.values()].sort((a, b) => a.name.localeCompare(b.name));
    const open = kids.length && (S.fopen.has(f.path) || (S.folder && S.folder.startsWith(f.path + '/')));
    return `<div class="trow">${kids.length ? `<button type="button" class="tx" data-fexp="${esc(f.path)}" aria-expanded="${!!open}" aria-label="${esc(f.name)} ${open ? T().collapse : T().expand}">${I('chev')}</button>` : `<span class="tx ph"></span>`}`
      + `<button type="button" class="tl" data-folder="${esc(f.path)}" aria-pressed="${S.folder === f.path}"><span class="tn">${esc(f.name)}</span><span class="n">${f.n}</span></button></div>`
      + (open ? `<div class="tsub">${kids.map(row).join('')}</div>` : '');
  };
  const top = [...root.kids.values()].sort((a, b) => a.name.localeCompare(b.name));
  return top.length ? `<div class="folders"><div class="fh"><span>${esc(T().folders)}</span></div>${top.map(row).join('')}</div>` : '';
}
function nodeRows(list, level) {
  const CAP = 12;
  const full = list[0]?.axis.full;
  const shown = list.filter(x => full || CNT.get(x.id) || S.nodes.has(x.id));
  const parentId = list[0]?.up?.id || 'ax:' + list[0]?.axis.id;
  const cut = S.all.has(parentId) ? shown : shown.slice(0, CAP);
  let h = '';
  for (const x of cut) {
    const n = CNT.get(x.id) || 0, kids = x.children.filter(c => full || CNT.get(c.id) || S.nodes.has(c.id)), open = S.open.has(x.id) && kids.length;
    h += `<div class="trow">${kids.length ? `<button type="button" class="tx" data-exp="${esc(x.id)}" aria-expanded="${!!open}" aria-label="${esc(lab(x))} ${open ? T().collapse : T().expand}">${I('chev')}</button>` : `<span class="tx ph"></span>`}`
      + `<button type="button" class="tl${n ? '' : ' zero'}" data-node="${esc(x.id)}" aria-pressed="${S.nodes.has(x.id)}">${level === 0 ? `<i class="sw" style="--c:var(--t${x.cv})"></i>` : ''}<span class="tn">${esc(lab(x))}</span><span class="n">${n}</span></button></div>`;
    if (open) h += `<div class="tsub">${nodeRows(x.children, level + 1)}</div>`;
  }
  if (shown.length > cut.length) h += `<button type="button" class="tmore" data-all="${esc(parentId)}">${esc(T().moreTerms(shown.length - cut.length))}</button>`;
  return h;
}
function renderFacets() {
  const t = T(), el = $('#facets-body');
  if (!RUN) { el.innerHTML = ''; return; }
  const siteCnt = new Map(); let siteTot = 0;
  for (const d of DOCS) if (match(d, 'site')) { siteCnt.set(d.site, (siteCnt.get(d.site) || 0) + 1); siteTot++; }
  let h = `<div class="fsec"><div class="fh"><b>${esc(t.entry)}</b><span>${esc(t.entryHint)}</span></div>`;
  h += `<button type="button" class="site all" data-site="" aria-pressed="${!S.site}"><span class="sn">${esc(t.allSites)}</span><span class="n">${siteTot}</span></button>`;
  for (const s of RUN.sites) {
    const unit = RT.node.get(s.unit);
    h += `<button type="button" class="site" data-site="${esc(s.site)}" aria-pressed="${S.site === s.site}"><span class="sn">${esc(s.site)}</span><span class="n">${siteCnt.get(s.site) || 0}</span>${unit ? `<span class="su">${esc(lab(unit))}</span>` : ''}</button>`;
    if (S.site === s.site) h += folderTree();
  }
  h += `</div><div class="fsec"><div class="fh"><b>${esc(t.taxTitle)}</b><span>${esc(t.taxHint)}</span></div>`;
  for (const ax of RT.axes) {
    const open = S.openAx.has(ax.id), used = ax.nodes.filter(x => CNT.get(x.id)).length, sel = [...S.nodes].some(id => RT.node.get(id)?.axis === ax);
    h += `<button type="button" class="axh" data-axexp="${esc(ax.id)}" aria-expanded="${open}">${I('chev')}<span>${esc(lab(ax))}</span>${sel ? '<i class="dot"></i>' : ''}<span class="n">${used}</span></button>`;
    if (open) h += `<div class="axb">${nodeRows(ax.roots, 0)}</div>`;
  }
  h += `</div><div class="fsec"><details class="fmore"${S.f.kind || S.moreOpen ? ' open' : ''}><summary>${I('chev')}${esc(t.moreAttrs)}</summary>${facetGroup('kind')}</details></div>`;
  const y = $('#facets').scrollTop, af = document.activeElement;
  const keyOf = b => JSON.stringify([b.dataset.node, b.dataset.exp, b.dataset.fk, b.dataset.fv, b.dataset.site, b.dataset.folder, b.dataset.fexp, b.dataset.axexp, b.dataset.all]);
  const key = af && el.contains(af) ? keyOf(af) : null;
  el.innerHTML = h;
  $('#facets').scrollTop = y;
  if (key) [...el.querySelectorAll('button')].find(b => keyOf(b) === key)?.focus({ preventScroll: true });
  el.querySelector('details.fmore')?.addEventListener('toggle', e => { S.moreOpen = e.target.open; });
}

/* ---------- catalogue: cards ---------- */
function cardHTML(d) {
  const tags = [];
  const ty = prim(d, 'types_document'); if (ty) tags.push(`<span class="tag" data-tip="${esc(lab(ty.axis))}">${esc(lab(ty))}</span>`);
  for (const x of (d.ax.offre_etudes || []).slice(0, 2)) tags.push(`<span class="tag" data-tip="${esc(lab(x.axis))}">${esc(lab(x))}</span>`);
  return `<article class="card" tabindex="0" role="button" data-open="${d.i}" aria-label="${esc(d.T)}"><div class="c-top">${topicHTML(d)}<span class="tag ty">${esc(T().kind[d.kind] || d.kind)}</span></div><h3>${hl(d.T)}</h3><p>${hl(d.X)}</p><div class="c-meta">${tags.join('')}<span class="host">${esc(d.site)}</span></div></article>`;
}
function renderCards() {
  const t = T(), n = FILTERED.length;
  if (!RUN) {
    $('#res-title').innerHTML = ''; $('#loadmore').innerHTML = '';
    $('#cards').innerHTML = `<div class="empty"><b>${esc(t.noRun)}</b>${esc(t.noRunHint)}<div><pre class="cmd" style="display:inline-block;margin-top:14px;text-align:left">python -m uzh_crawler dashboard --out runs/&lt;name&gt;</pre></div></div>`;
    return;
  }
  const one = S.nodes.size === 1 ? RT.node.get([...S.nodes][0]) : null;
  const title = one ? `<h2><i class="sw" style="--c:var(--t${cv(one)})"></i>${esc(pathLab(one))}</h2>` : `<h2>${esc(S.site ? S.site + (S.folder ? ' / ' + S.folder : '') : t.allDocs)}</h2>`;
  $('#res-title').innerHTML = `${title}<p>${esc(t.docs(n))}</p>`;
  $('#cards').innerHTML = n ? FILTERED.slice(0, S.shown).map(cardHTML).join('') : `<div class="empty"><b>${esc(t.noResult)}</b>${esc(t.noResultHint)}<div style="margin-top:14px"><button type="button" class="btn" data-clear>${esc(t.clear)}</button></div></div>`;
  $('#loadmore').innerHTML = n > S.shown ? `<button type="button" class="btn" data-more>${esc(t.more(Math.min(60, n - S.shown)))} <span class="num" style="color:var(--muted);font-weight:500">${S.shown} / ${n}</span></button>` : '';
}

/* ---------- document sheet ---------- */
function drawerHTML(d) {
  const t = T();
  const kv = rows => rows.filter(r => r[1] != null && r[1] !== '').map(([l, v, mode]) => `<dt>${esc(l)}</dt><dd${mode === 'mono' ? ' class="mono"' : ''}>${mode === 'link' ? `<a href="${safeUrl(v)}" target="_blank" rel="noopener">${esc(shortUrl(v))}</a>` : esc(v)}</dd>`).join('');
  const cls = RT.axes.map(ax => {
    const list = d.ax[ax.id] || [];
    return `<dt>${esc(lab(ax))}</dt>` + (list.length
      ? `<dd>${list.map(x => `<button type="button" class="term" data-pick="${esc(x.id)}" data-tip="${esc(pathLab(x))} · ${esc(t.filterBy)}"><i class="sw" style="--c:var(--t${cv(x)})"></i>${esc(lab(x))}</button>`).join('')}</dd>`
      : `<dd class="empty-v">${esc(t.noValue)}</dd>`);
  }).join('');
  const kw = RT.axes.map(ax => { const list = (d.tags || {})[ax.id] || []; return list.length ? `<dt>${esc(lab(ax))}</dt><dd><span class="kw">${list.map(w => `<span class="tag">${esc(kwt(w))}</span>`).join('')}</span></dd>` : ''; }).join('');
  const http = d.http_status && d.http_status !== 200 ? `<span class="tag" style="border-color:var(--c-low);color:var(--c-low)">HTTP ${esc(d.http_status)}</span>` : '';
  const p = prim(d), parent = d.attached_to ? DOCS.find(x => x.id === d.attached_to) : null;
  return `<div class="d-kicker"><span class="tag ty">${esc(t.kind[d.kind] || d.kind)}</span><span class="tag">${esc(d.site)}</span>${http}</div>
    <h2 id="d-title">${esc(d.T)}</h2>
    <div>${topicHTML(d)}</div>
    <div class="d-url"><a href="${safeUrl(d.url)}" target="_blank" rel="noopener">${esc(d.url)}</a></div>
    <div class="d-actions"><a class="btn primary" href="${safeUrl(d.url)}" target="_blank" rel="noopener" style="text-decoration:none">${I('ext')}${esc(t.openSource)}</a><button type="button" class="btn" data-copy="${esc(d.url)}">${I('copy')}<span>${esc(t.copyUrl)}</span></button>${p ? `<button type="button" class="btn" data-goto-tax="${esc(p.id)}">${esc(t.showInTax)}</button>` : ''}</div>
    <section class="d-sec"><h3>${esc(t.summary)}</h3><div class="md" id="d-sum"><p>${esc(d.X || t.loading)}</p></div><p class="model-note">${esc(t.modelNote(RUN.model || 'Claude'))}${S.lang === RUN.lang ? '' : ' ' + esc(d.titles?.[S.lang] ? t.trNote(t.langName[RUN.lang]) : t.trMissing(t.langName[RUN.lang]))}</p></section>
    <section class="d-sec"><h3>${esc(t.classification)}</h3><dl class="cls">${cls}</dl></section>
    ${kw ? `<section class="d-sec"><h3>${esc(t.keywords)}</h3><dl class="cls">${kw}</dl></section>` : ''}
    ${RUN.content === false ? `<section class="d-sec"><h3>${esc(t.content)}</h3><p class="note">${esc(t.contentAbsent)} <a href="${safeUrl(d.url)}" target="_blank" rel="noopener">${esc(t.openSource)}</a></p></section>`
      : `<section class="d-sec"><details class="d-content" id="d-content"><summary>${I('chev')}${esc(t.content)}<span>${esc(t.chars(d.chars || 0))}</span></summary><div class="md" id="d-text"></div></details></section>`}
    <section class="d-sec"><h3>${esc(t.source)}</h3><dl class="kv">${kv([[t.mSite, d.site], [t.mFolder, d.fp ? d.fp + '/' : '/', 'mono'], [t.mIndex, d.index ? t.yes : ''], [t.mAttached, parent?.url, 'link'], [t.mFormat, d.mime, 'mono'], [t.mHttp, d.http_status], [t.mFetched, fmtDate(d.fetched_at, true)], [t.mModified, fmtDate(d.last_modified, true)], [t.mFrom, d.discovered_from, 'link'], [t.mDepth, d.depth], [t.mChars, t.chars(d.chars || 0)], [t.mHash, d.content_hash, 'mono'], [t.mId, d.id, 'mono']])}</dl></section>`;
}
const getText = path => fetch(path).then(r => { if (!r.ok) throw new Error(r.status); return r.text(); });
function loadSummary(d) {
  getText(d.titles?.[S.lang] && S.lang !== RUN.lang ? `run/t/${S.lang}/${d.id}.md` : `run/s/${d.id}.md`).then(text => {
    if (CUR < 0 || LIST[CUR] !== d || !$('#d-sum')) return;
    text = text.replace(/^\s*#{1,3}\s*[^\n]*\n+/, '');
    $('#d-sum').innerHTML = text.trim() ? window.renderMarkdown(text, d.url) : `<p>${esc(T().noSummary)}</p>`;
  }).catch(() => { if ($('#d-sum') && !d.X) $('#d-sum').innerHTML = `<p>${esc(T().loadFailed)}</p>`; });
}
function loadContent(d) {
  const el = $('#d-text'); if (!el || el.dataset.done) return;
  el.dataset.done = '1'; el.innerHTML = `<p>${esc(T().loading)}</p>`;
  getText(`run/c/${d.id}.md`).then(text => {
    if (!el.isConnected) return;
    const LIMIT = 30000;
    const show = all => {
      el.innerHTML = window.renderMarkdown(all ? text : text.slice(0, LIMIT), d.url)
        + (!all && text.length > LIMIT ? `<p><button type="button" class="btn" id="d-more">${esc(T().showMore)} <span class="num" style="color:var(--muted);font-weight:500">${esc(T().chars(text.length - LIMIT))}</span></button></p>` : '');
      $('#d-more')?.addEventListener('click', () => show(true));
    };
    show(false);
  }).catch(() => { el.innerHTML = `<p>${esc(T().loadFailed)}</p>`; delete el.dataset.done; });
}
function openDrawer(i, list, fromRoute) {
  if (list) LIST = list;
  if (!LIST.some(d => d.i === i)) LIST = [DOCS[i]];
  CUR = LIST.findIndex(d => d.i === i);
  if ($('#drawer').hidden) LAST_FOCUS = document.activeElement;
  const d = DOCS[i];
  $('#d-body').innerHTML = drawerHTML(d); $('#d-body').scrollTop = 0;
  $('#d-pos').textContent = LIST.length > 1 ? `${CUR + 1} / ${LIST.length}` : '';
  $('#d-prev').disabled = CUR <= 0; $('#d-next').disabled = CUR >= LIST.length - 1;
  $('#drawer').hidden = false; $('#scrim').hidden = false;
  $('#d-close').focus({ preventScroll: true });
  $('#d-content')?.addEventListener('toggle', e => { if (e.target.open) loadContent(d); });
  loadSummary(d);
  if (!fromRoute) history.replaceState(null, '', '#doc/' + d.id);
}
function closeDrawer(fromRoute) {
  if ($('#drawer').hidden) return;
  $('#drawer').hidden = true; $('#scrim').hidden = true; CUR = -1;
  if (!fromRoute) history.replaceState(null, '', '#' + S.tab);
  LAST_FOCUS?.focus?.({ preventScroll: true });
}
function navDrawer(step) { const k = CUR + step; if (k >= 0 && k < LIST.length) openDrawer(LIST[k].i); }
const openFacets = () => { $('#facets').classList.add('open'); $('#scrim').hidden = false; };
const closeFacets = () => { if ($('#facets').classList.contains('open')) { $('#facets').classList.remove('open'); if ($('#drawer').hidden) $('#scrim').hidden = true; } };

/* ---------- tooltip ---------- */
const TIP = $('#tip');
function showTip(html, e) {
  TIP.innerHTML = html; TIP.hidden = false;
  const r = TIP.getBoundingClientRect(), pad = 12;
  let x = e.clientX + 14, y = e.clientY + 16;
  if (x + r.width > innerWidth - pad) x = Math.max(pad, e.clientX - r.width - 12);
  if (y + r.height > innerHeight - pad) y = Math.max(pad, e.clientY - r.height - 12);
  TIP.style.left = x + 'px'; TIP.style.top = y + 'px';
}
function hideTip() { TIP.hidden = true; }
document.addEventListener('pointermove', e => {
  if (e.target === MOS.el) return;
  const t = e.target.closest?.('[data-tip]');
  if (t && e.pointerType !== 'touch') showTip(esc(t.dataset.tip), e); else hideTip();
});
document.addEventListener('scroll', hideTip, true);

/* ---------- events ---------- */
async function copyText(btn, text) {
  const label = btn.querySelector('span');
  try { await navigator.clipboard.writeText(text); if (label) { label.textContent = T().copied; setTimeout(() => { label.textContent = T().copyUrl; }, 1600); } }
  catch { const a = $('#d-body .d-url a'); if (a) { const r = document.createRange(); r.selectNodeContents(a); const s = getSelection(); s.removeAllRanges(); s.addRange(r); } if (label) label.textContent = T().copyFallback; }
}
const toCatalogue = () => { go('catalogue'); scrollTo({ top: $('#toolbar').offsetTop }); };
function setTheme() {
  const cur = document.documentElement.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  const next = cur === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = next; store.set('askuzh-theme', next);
}
function setLang(l) { S.lang = l; store.set('askuzh-lang', l); renderStatic(); applyTab(); rekey(); update(); if (CUR >= 0) openDrawer(LIST[CUR].i); }
const SEL = '[data-tab],[data-lang],[data-node],[data-pick],[data-exp],[data-axexp],[data-all],[data-site],[data-folder],[data-fexp],[data-fk],[data-open],[data-rm-k],[data-clear],[data-more],[data-nav],[data-close-drawer],[data-close-facets],[data-copy],[data-goto-tax],#facet-toggle,#scrim,#theme';
document.addEventListener('click', e => {
  const t = e.target.closest(SEL);
  if (!t) return;
  const ds = t.dataset;
  if (t.id === 'scrim') { closeDrawer(); closeFacets(); }
  else if (t.id === 'facet-toggle') openFacets();
  else if (t.id === 'theme') setTheme();
  else if ('closeDrawer' in ds) closeDrawer();
  else if ('closeFacets' in ds) closeFacets();
  else if (ds.tab) go(ds.tab);
  else if (ds.lang) setLang(ds.lang);
  else if ('exp' in ds) { S.open.has(ds.exp) ? S.open.delete(ds.exp) : S.open.add(ds.exp); renderFacets(); }
  else if ('axexp' in ds) { S.openAx.has(ds.axexp) ? S.openAx.delete(ds.axexp) : S.openAx.add(ds.axexp); renderFacets(); }
  else if ('all' in ds) { S.all.add(ds.all); renderFacets(); }
  else if ('site' in ds) { if (ds.site === '') { S.site = ''; S.folder = ''; reset(); } else setSite(ds.site); }
  else if ('fexp' in ds) { S.fopen.has(ds.fexp) ? S.fopen.delete(ds.fexp) : S.fopen.add(ds.fexp); renderFacets(); }
  else if ('folder' in ds) { S.folder = S.folder === ds.folder ? '' : ds.folder; S.fopen.add(ds.folder); reset(); }
  else if (ds.node) toggleNode(ds.node);
  else if (ds.pick) { closeDrawer(); toggleNode(ds.pick, true); toCatalogue(); }
  else if (ds.fk) toggleFacet(ds.fk, ds.fv);
  else if (ds.open) openDrawer(+ds.open, ds.list === 'taxo' ? S._taxoDocs : FILTERED);
  else if (ds.rmK) {
    if (ds.rmK === 'q') { S.q = ''; TERMS = []; $('#q').value = ''; }
    else if (ds.rmK === 'site') { S.site = ''; S.folder = ''; }
    else if (ds.rmK === 'folder') S.folder = '';
    else if (ds.rmK === 'node') S.nodes.delete(ds.rmV);
    else { S.f[ds.rmK]?.delete(ds.rmV); if (!S.f[ds.rmK]?.size) delete S.f[ds.rmK]; }
    reset();
  }
  else if ('clear' in ds) clearAll();
  else if ('more' in ds) { S.shown += 60; renderCards(); }
  else if (ds.nav) navDrawer(+ds.nav);
  else if (ds.copy) copyText(t, ds.copy);
  else if (ds.gotoTax) { closeDrawer(); go('taxonomy/run/' + ds.gotoTax); scrollTo({ top: $('#toolbar').offsetTop }); }
});
document.addEventListener('keydown', e => {
  const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName);
  if (e.key === 'Escape') { if (!$('#drawer').hidden) closeDrawer(); else closeFacets(); }
  else if (!$('#drawer').hidden && !typing && e.key === 'ArrowRight') navDrawer(1);
  else if (!$('#drawer').hidden && !typing && e.key === 'ArrowLeft') navDrawer(-1);
  else if (e.key === '/' && !typing && RUN) { e.preventDefault(); $('#q').focus(); }
  else if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('.card')) { e.preventDefault(); openDrawer(+e.target.dataset.open, FILTERED); }
});
let qT = 0;
$('#q').addEventListener('input', e => { clearTimeout(qT); qT = setTimeout(() => { S.q = e.target.value; TERMS = norm(S.q).split(/\s+/).filter(t => t.length > 1); reset(); }, 140); });
$('#sort').addEventListener('change', e => { S.sort = e.target.value; reset(); });
$('#mos-axis').addEventListener('change', e => { S.colorAx = e.target.value; S.openAx.add(S.colorAx); rekey(); reset(); });
$('#search-box').insertAdjacentHTML('afterbegin', I('search'));
$('#d-prev').innerHTML = I('left'); $('#d-next').innerHTML = I('right'); $('#d-close').innerHTML = I('x'); $('#facets-close').innerHTML = I('x');
$('#theme').innerHTML = I('theme'); $('#github').innerHTML = I('github');
let rT = 0;
addEventListener('resize', () => { clearTimeout(rT); rT = setTimeout(() => { drawMosaic(); document.documentElement.style.setProperty('--toolbar-h', $('#toolbar').offsetHeight + 'px'); }, 80); });
matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', () => drawMosaic());
new MutationObserver(() => drawMosaic()).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
document.fonts?.ready?.then(() => drawMosaic());

/* ---------- shared with the other tabs ---------- */
function barRow(attrs, label, n, max, total, opts = {}) {
  const w = max ? Math.max(n ? 1.5 : 0, n / max * 100) : 0;
  return `<button type="button" class="brow${n ? '' : ' zero'}" ${attrs} aria-pressed="${!!opts.on}" data-tip="${esc(opts.tip || label)}: ${esc(T().docs(n))} (${pct(n, total)} %)"${opts.color ? ` style="--c:var(${opts.color})"` : ''}><span class="bl${opts.empty ? ' nov' : ''}">${opts.sw ? '<i class="sw"></i>' : ''}<span>${esc(label)}</span></span><span class="bt"><i style="width:${w}%"></i></span><span class="bv">${n}</span></button>`;
}
window.App = {
  $, esc, norm, I, S, T, fmtN, fmtDate, lab, cv, pathOf, pathLab, axisOf, hl, pct, barRow, views, go, update, reset, match, val, vlabel, dimValues, facetCounts,
  translated, kwt, toggleNode, toggleFacet, setSite, hasFilters, countNodes, openDrawer, toCatalogue, DIMS, safeUrl, shortUrl, prim, topicHTML,
  get RUN() { return RUN; }, get REF() { return REF; }, get HIST() { return HIST; }, get DOCS() { return DOCS; }, get N() { return N; },
  get RT() { return RT; }, get RF() { return RF; }, get FILTERED() { return FILTERED; }, get CNT() { return CNT; }, get TERMS() { return TERMS; },
  REPO: 'https://github.com/alogean/uzh_data_crawler',
};

/* ---------- start ---------- */
const getJSON = path => fetch(path).then(r => r.ok ? r.json() : null).catch(() => null);
async function load() {
  const saved = store.get('askuzh-lang'), nav = (navigator.language || '').slice(0, 2);
  S.lang = LANGS.includes(saved) ? saved : LANGS.includes(nav) ? nav : 'fr';
  const theme = store.get('askuzh-theme'); if (theme === 'dark' || theme === 'light') document.documentElement.dataset.theme = theme;
  const [run, ref, hist] = await Promise.all([
    getJSON('run/run.json'), getJSON('../taxonomy.json'),
    fetch('../taxonomy.history.jsonl').then(r => r.ok ? r.text() : '').catch(() => ''),
  ]);
  RUN = run && run.kind === 'dashboard_run' ? run : null; REF = ref;
  HIST = hist.split('\n').filter(Boolean).map(line => { try { return JSON.parse(line); } catch { return null; } }).filter(Boolean);
  if (!RUN && !REF) { $('#error').textContent = T().loadError; $('#error').hidden = false; }
  RF = buildTree(REF?.axes, 'ref'); mergeOrganisation(); RT = buildTree(RUN?.axes, 'run');
  for (const ax of RT.axes) ax.full = !!RUN.axes.find(a => a.id === ax.id)?.full;
  setGroups();
  DOCS = RUN?.documents || []; N = DOCS.length;
  DOCS.forEach((d, i) => {
    d.i = i; d.ax = {}; d.cl = new Set(); d.fp = (d.folders || []).join('/'); d.title = d.title || d.name || d.url; d.excerpt = d.excerpt || '';
    for (const id of d.nodes || []) { const x = RT.node.get(id); if (!x) continue; (d.ax[x.axis.id] || (d.ax[x.axis.id] = [])).push(x); for (let y = x; y; y = y.up) d.cl.add(y.id); }
    d._s = norm([d.title, d.url, d.excerpt, ...Object.values(d.titles || {}), ...Object.values(d.excerpts || {}), ...[...d.cl].map(id => Object.values(RT.node.get(id).labels || {}).join(' ')), ...Object.values(d.tags || {}).flat(), ...Object.values(d.tags || {}).flat().flatMap(w => Object.values(RUN.keywords || {}).map(m => m[w] || ''))].join(' '));
  });
  if (!axisOf(S.colorAx)) S.colorAx = RT.axes[0]?.id;
  if (!axisOf(S.statAx)) S.statAx = S.colorAx;
  if (S.colorAx) S.openAx.add(S.colorAx);
  if (axisOf('types_document')) S.openAx.add('types_document');
  if (!RUN) S.tx.src = 'ref';
  renderStatic(); rekey();
  FILTERED = [...DOCS].sort(SORTS[S.sort]); FSET = new Set(FILTERED.map(d => d.i)); CNT = countNodes(FILTERED);
  renderLegend(); drawMosaic(); renderToolbar();
  if (!RUN && !location.hash) history.replaceState(null, '', '#taxonomy');
  route();
}
load();
})();
