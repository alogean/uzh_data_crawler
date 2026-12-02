/* The Taxonomy tab: the whole reference taxonomy (taxonomy.json) as one tree to walk through. At the top the
   taxonomy itself, below it its axes, below each axis its terms. A band of the first two levels, a node-link
   tree that unfolds from left to right, and the sheet of the selected term. */
(() => {
'use strict';
const A = window.App, { $, esc, S, T, lab, I } = A;
const LANGS = ['de', 'fr', 'en'];
const NW = 264, NH = 32, GX = 46, GY = 7;
const OPEN = new Set();
let SCROLL = null, FOCUS = false, TOP = null;

/* The tree has two levels the file does not hold as terms: the taxonomy and its axes. */
function top() {
  if (TOP) return TOP;
  TOP = { id: '~', virtual: 'root', children: [], up: null, depth: 0 };
  TOP.children = A.RF.axes.map(ax => ({ id: '~' + ax.id, virtual: 'axis', axis: ax, children: ax.roots, up: TOP }));
  TOP.size = A.RF.node.size + TOP.children.length;
  for (const a of TOP.children) a.size = a.axis.nodes.length;
  OPEN.add(TOP.id); TOP.children.forEach(a => OPEN.add(a.id));
  const org = A.RF.node.get('universitaet'); if (org) OPEN.add(org.id);
  return TOP;
}
const find = id => (id === '~' ? top() : id[0] === '~' ? top().children.find(a => a.id === id) : A.RF.node.get(id));
const parent = x => (x.virtual ? x.up : x.up || top().children.find(a => a.axis === x.axis));
const name = x => (x.virtual === 'root' ? T().txRoot : x.virtual ? lab(x.axis) : lab(x));
const trail = x => { const p = []; for (let y = x; y; y = parent(y)) p.unshift(y); return p; };

/* A term of the reference and a term of the run are the same when they share a name on the same axis. */
let INDEX = null;
function names(x) { return [...Object.values(x.labels || {}), ...Object.values(x.alt_labels || {}).flat()].map(A.norm).filter(Boolean); }
function bridge(x) {
  if (!INDEX) {
    INDEX = { ref: new Map(), run: new Map() };
    for (const [kind, t] of [['ref', A.RF], ['run', A.RT]]) for (const n of t.node.values()) for (const name of Object.values(n.labels || {}).map(A.norm)) INDEX[kind].set(n.axis.id + '|' + name, n);
  }
  const other = INDEX[x.kind === 'ref' ? 'run' : 'ref'];
  for (const name of names(x)) { const y = other.get(x.axis.id + '|' + name); if (y) return y; }
  return null;
}
/* The node of the run that carries the documents of a reference term, when there is one. */
function runTwin(x) { const same = A.RT.node.get(x.id); return same && same.axis.id === x.axis.id ? same : bridge(x); }

/* Colour of a branch: on the organisation axis the colour of the faculty or of the central services, as in the
   mosaic; elsewhere the colour of the first-level term. The taxonomy and its axes are neutral. */
function hue(x) {
  if (x.virtual) return '09';
  if (x.axis.id !== 'organisation' || x.axis.roots.length !== 1) return x.root.cv;
  for (let y = x; y; y = y.up) { const r = A.RT.node.get(y.id); if (r && r.grp === r && r !== r.root) return r.cv; }
  const groups = [...(A.RF.node.get('fakultaeten')?.children || []), A.RF.node.get('services_centraux')].filter(Boolean);
  if (!A.RUN) for (let y = x; y; y = y.up) { const i = groups.indexOf(y); if (i >= 0) return i < 8 ? '0' + (i + 1) : '00'; }
  return '09';
}

/* What is selected: a term, an axis, or the taxonomy itself. */
function current() {
  let node = S.tx.node ? A.RF.node.get(S.tx.node) : null;
  if (!node && S.tx.node) { const r = A.RT.node.get(S.tx.node); node = r ? bridge(r) : null; }
  const axis = node ? node.axis : A.RF.axes.find(a => a.id === S.tx.axis) || null;
  S.tx.node = node ? node.id : null; S.tx.src = 'ref'; S.tx.axis = axis?.id || null;
  const sel = node || (axis ? find('~' + axis.id) : top());
  for (let y = parent(sel); y; y = parent(y)) OPEN.add(y.id);
  return { node, axis, sel };
}

function band(path) {
  const tip = x => `${trail(x).slice(1).map(name).join(' › ')}: ${T().termsBelow(x.size)}`;
  const axes = top().children, total = axes.reduce((a, x) => a + x.size, 0) || 1;
  let r1 = '', r2 = '';
  for (const a of axes) {
    const share = a.size / total, kids = a.children.length === 1 ? a.children[0].children : a.children;
    r1 += `<button type="button" class="ici-seg${share < 0.035 ? ' narrow' : ''}${path.includes(a) ? ' on' : ''}" style="flex-grow:${a.size};--c:var(--t09);--ci:var(--t09i)" data-tnode="${esc(a.id)}" data-tip="${esc(tip(a))}" aria-label="${esc(tip(a))}">${share >= 0.06 ? `<span class="nm">${esc(name(a))}</span>` : ''}</button>`;
    r2 += `<span class="ici-grp" style="flex-grow:${a.size}">${kids.map(k => `<button type="button" class="ici-seg${path.includes(k) ? ' on' : ''}" style="flex-grow:${k.size + 1};--c:var(--t${hue(k)})" data-tnode="${esc(k.id)}" data-tip="${esc(tip(k))}" aria-label="${esc(tip(k))}"></button>`).join('')}</span>`;
  }
  return `<div class="ici"><div class="ici-row r1">${r1}</div><div class="ici-row r2">${r2}</div></div>`;
}

/* The tree: every visible term gets a row, a parent sits in the middle of its children, one column per level. */
function layout() {
  const items = [], order = []; let row = 0, depthMax = 0;
  const place = (x, depth, up) => {
    const it = { x, depth, up, px: depth * (NW + GX) }; order.push(it); depthMax = Math.max(depthMax, depth);
    const kids = OPEN.has(x.id) ? x.children : [];
    if (kids.length) { const ys = kids.map(k => place(k, depth + 1, it)); it.y = (ys[0] + ys[ys.length - 1]) / 2; }
    else it.y = row++ * (NH + GY);
    items.push(it); return it.y;
  };
  place(top(), 0, null);
  return { items, order, width: (depthMax + 1) * (NW + GX) - GX, height: Math.max(NH, row * (NH + GY) - GY) };
}
function treeHTML(sel, path) {
  const t = T(), L = layout();
  const links = L.items.filter(it => it.up).map(it => {
    const x1 = it.up.px + NW, y1 = it.up.y + NH / 2, x2 = it.px, y2 = it.y + NH / 2, m = GX / 2;
    return `<path${path.includes(it.x) ? ' class="on"' : ''} d="M${x1} ${y1}C${x1 + m} ${y1} ${x2 - m} ${y2} ${x2} ${y2}"/>`;
  });
  const nodes = L.order.map(it => {
    const x = it.x, kids = x.children.length, isOpen = OPEN.has(x.id);
    const tip = `${trail(x).map(name).join(' › ')}${kids ? ' · ' + t.termsBelow(x.size) : ''}`;
    return `<button type="button" role="treeitem" class="tnode${kids ? '' : ' leaf'}${path.includes(x) ? ' onpath' : ''}${x.virtual ? ' top v-' + x.virtual : it.depth < 4 ? ' top' : ''}" data-tnode="${esc(x.id)}" aria-level="${it.depth + 1}" aria-selected="${x === sel}"${kids ? ` aria-expanded="${isOpen}"` : ''} tabindex="${x === sel ? 0 : -1}" style="left:${it.px}px;top:${it.y}px;--c:var(--t${hue(x)})" data-tip="${esc(tip)}">${x.virtual ? '<span></span>' : '<i class="sw"></i>'}<span class="tlab">${esc(name(x))}</span>${kids ? `<span class="tk">${x.virtual ? A.fmtN(x.size) : kids}<b aria-hidden="true">${isOpen ? '−' : '+'}</b></span>` : ''}</button>`;
  });
  return `<div class="ttree" id="tx-tree" role="tree" aria-label="${esc(t.txTree)}"><div class="ttree-in" style="width:${L.width}px;height:${L.height}px"><svg width="${L.width}" height="${L.height}" aria-hidden="true">${links.join('')}</svg>${nodes.join('')}</div></div>`;
}

const lang3 = (values, lead) => `<dl class="lang3">${[S.lang, ...LANGS.filter(l => l !== S.lang)].map(l => `<dt>${l}</dt>` + (values?.[l] ? `<dd${lead && l === S.lang ? ' class="lead"' : ''}>${esc(values[l])}</dd>` : `<dd class="missing">${esc(T().missing)}</dd>`)).join('')}</dl>`;
const section = (title, body) => (body ? `<section class="d-sec"><h3>${esc(title)}</h3>${body}</section>` : '');
const tagList = list => (list?.length ? `<span class="kw">${list.map(w => `<span class="tag">${esc(w)}</span>`).join('')}</span>` : '');

function crumbs(axis, node) {
  const parts = [`<button type="button" data-tnode="~">${esc(T().txRoot)}</button>`, `<button type="button" data-tnode="~${esc(axis.id)}">${esc(lab(axis))}</button>`];
  if (node) for (const y of A.pathOf(node).slice(0, -1)) parts.push(`<button type="button" data-tn="${esc(y.id)}">${esc(lab(y))}</button>`);
  return `<div class="crumbs">${parts.join('<span>›</span>')}</div>`;
}

function sheet(axis, node) {
  const t = T();
  if (!axis) {
    return `<div class="crumbs"><span>${esc(t.srcRef)}</span></div><h3>${esc(t.txRoot)}</h3><p class="sid">taxonomy.json · ${esc(A.REF?.version || '')} · ${esc(A.fmtDate(A.REF?.modified))}</p>`
      + section(t.txAxes, `<div class="tx-axes">${top().children.map(a => `<button type="button" class="drow" data-tnode="${esc(a.id)}"><span class="dt">${esc(lab(a.axis))}</span><span class="tag ty">${esc(t.terms(a.size))}</span><span class="dr">${esc(lab({ labels: a.axis.definition || {} }))}</span></button>`).join('')}</div>`)
      + `<p class="note">${esc(t.pickTerm)}</p>`;
  }
  if (!node) {
    const def = axis.definition ? lang3(axis.definition) : '';
    return `<div class="crumbs"><button type="button" data-tnode="~">${esc(t.txRoot)}</button><span>›</span><span>${esc(t.axisSheet)}</span></div><h3>${esc(lab(axis))}</h3><p class="sid">${esc(axis.id)} · ${esc(t.terms(axis.nodes.length))}</p>`
      + section(t.definition, def) + `<p class="note">${esc(t.pickTerm)}</p>`;
  }
  let h = crumbs(axis, node) + `<h3><i class="sw" style="--c:var(--t${hue(node)});width:13px;height:13px"></i>${esc(lab(node))}</h3><p class="sid">${esc(node.id)}</p>`;
  {
    const alt = LANGS.flatMap(l => (node.alt_labels?.[l] || []).map(w => `${w} (${l})`));
    const legend = A.REF.status_legend?.[node.status];
    const hist = A.HIST.filter(e => e.id === node.id);
    const replaced = (node.replaced_by || []).map(id => A.RF.node.get(id)).filter(Boolean);
    const roles = (node.roles || []).map(r => `<li>${esc(lab(r))}${r.source ? ` <a href="${A.safeUrl(r.source)}" target="_blank" rel="noopener">${esc(t.rolePage)}</a>` : ''}</li>`).join('');
    h += section(t.labels, lang3(node.labels, true))
      + section(t.definition, lang3(node.definition))
      + (node.scope_note ? section(t.scopeNote, lang3(node.scope_note)) : '')
      + section(t.altLabels, tagList(alt))
      + section(t.roles, roles ? `<ul class="plist" style="font-size:13.5px">${roles}</ul>` : '')
      + section(t.status, `<p class="d-sum"><span class="tag ty">${esc(node.status || '')}</span> ${esc(legend ? lab({ labels: legend }) : '')}</p>`)
      + section(t.replacedBy, replaced.map(y => `<button type="button" class="term" data-tn="${esc(y.id)}">${esc(lab(y))}</button>`).join(' '))
      + section(t.sources, (node.sources || []).map(u => `<div class="d-url" style="margin:0 0 6px"><a href="${A.safeUrl(u)}" target="_blank" rel="noopener">${esc(A.shortUrl(u))}</a></div>`).join(''))
      + section(t.history, hist.length ? `<ul class="hist">${hist.map(e => `<li><span class="hv">${esc(e.version || '')} · ${esc(A.fmtDate(e.date))} · ${esc(e.change || '')}</span>${esc(e.reason || '')}</li>`).join('')}</ul>` : '');
  }
  const twin = A.RUN ? runTwin(node) : null;
  if (!twin) return h;
  const docs = A.FILTERED.filter(d => d.cl.has(twin.id));
  S._taxoDocs = docs;
  const SHOW = 40;
  h += `<section class="d-sec"><h3>${esc(t.documentsH)}</h3><div class="mdocs-head" style="margin:0 0 10px"><p>${esc(t.docsOf(twin.documents || 0, twin.documents_below ?? twin.documents ?? 0))}${A.hasFilters() ? ' · ' + esc(t.activeFilters) : ''}</p><button type="button" class="btn" data-goto-cat="${esc(twin.id)}">${esc(t.filterCatalogue)}</button></div>`
    + (docs.length ? docs.slice(0, SHOW).map(d => `<button type="button" class="drow" data-open="${d.i}" data-list="taxo"><span class="dt">${A.hl(d.T)}</span><span class="tag ty">${esc(t.kind[d.kind] || d.kind)}</span><span class="dr">${A.hl(d.X)}</span><span class="dm"><span class="host" style="margin-left:0">${esc(d.site)}</span></span></button>`).join('')
        + (docs.length > SHOW ? `<p class="psub" style="margin:10px 0 0;font-size:12.5px;color:var(--muted)">${esc(t.docs(docs.length))} · <button type="button" class="linkbtn" data-goto-cat="${esc(twin.id)}">${esc(t.filterCatalogue)}</button></p>` : '')
      : `<div class="empty">${esc(t.noDocs)}</div>`)
    + '</section>';
  return h;
}

A.views.taxonomy = function () {
  const el = $('#view-taxonomy'), t = T();
  if (!A.RF.axes.length) { el.innerHTML = `<div class="empty"><b>${esc(t.noRun)}</b>${esc(t.loadError)}</div>`; return; }
  const { node, axis, sel } = current();
  const path = trail(sel);
  const keep = $('#tx-q')?.value || '', old = $('#tx-tree');
  const scroll = SCROLL || (old ? { left: old.scrollLeft, top: old.scrollTop } : null); SCROLL = null;
  el.innerHTML = `<div class="sec-title" style="margin-top:0"><div><h2>${esc(t.txTitle)}</h2><p>${esc(t.txText)}</p></div></div>
    <div class="tx-bar">
      <div class="tx-find"><label class="search">${I('search')}<span class="sr">${esc(t.findTerm)}</span><input id="tx-q" type="search" placeholder="${esc(t.findTerm)}" autocomplete="off" spellcheck="false"></label><div class="tx-hits" id="tx-hits" hidden></div></div>
      <div class="tx-tools"><button type="button" class="btn" data-tfold="more">${esc(t.txExpand)}</button><button type="button" class="btn" data-tfold="all">${esc(t.txAll)}</button><button type="button" class="btn" data-tfold="none">${esc(t.txCollapse)}</button></div>
    </div>
    <p class="tx-src-note">${esc(t.srcRefNote(A.REF?.version || '', A.fmtDate(A.REF?.modified)))}</p>
    ${band(path)}
    <div class="txg">${treeHTML(sel, path)}<aside class="sheet" id="tx-sheet">${sheet(axis, node)}</aside></div>`;
  const q = $('#tx-q'); q.value = keep;
  q.addEventListener('input', () => hits(q.value));
  q.addEventListener('focus', () => hits(q.value));
  const box = $('#tx-tree');
  if (scroll) { box.scrollLeft = scroll.left; box.scrollTop = scroll.top; }
  const on = box.querySelector('.tnode[aria-selected="true"]');
  if (on) {
    const pad = 60, l = on.offsetLeft + 22, tp = on.offsetTop + 22;
    if (!scroll || l < box.scrollLeft + pad || l + NW > box.scrollLeft + box.clientWidth - pad) box.scrollLeft = sel.virtual === 'root' ? 0 : l - (box.clientWidth - NW) / 2;
    if (!scroll || tp < box.scrollTop + pad || tp + NH > box.scrollTop + box.clientHeight - pad) box.scrollTop = tp - (box.clientHeight - NH) / 2;
    if (FOCUS) on.focus({ preventScroll: true });
  }
  FOCUS = false;
};

function hits(query) {
  const box = $('#tx-hits'), terms = A.norm(query).split(/\s+/).filter(Boolean);
  if (!terms.length) { box.hidden = true; return; }
  const found = [];
  for (const x of A.RF.node.values()) {
    const hay = names(x).join(' ');
    if (terms.every(w => hay.includes(w))) { found.push(x); if (found.length >= 12) break; }
  }
  box.innerHTML = found.length ? found.map(x => `<button type="button" data-tn="${esc(x.id)}">${esc(lab(x))}<small>${esc(lab(x.axis))}${x.up ? ' › ' + esc(A.pathLab(x.up)) : ''}</small></button>`).join('') : `<button type="button" disabled>${esc(T().noResult)}</button>`;
  box.hidden = false;
}

function select(x, focus) {
  FOCUS = !!focus;
  S.tx.node = x.virtual ? null : x.id; S.tx.axis = x.virtual === 'axis' ? x.axis.id : null;
  history.replaceState(null, '', x.virtual ? '#taxonomy' : `#taxonomy/ref/${encodeURIComponent(x.id)}`);
  A.views.taxonomy();
}
function fold(mode) {
  const all = [top(), ...top().children, ...A.RF.node.values()];
  if (mode === 'all') all.forEach(x => x.children.length && OPEN.add(x.id));
  else if (mode === 'none') { OPEN.clear(); OPEN.add(top().id); }
  else { const edge = []; const walk = x => (OPEN.has(x.id) ? x.children.forEach(walk) : x.children.length && edge.push(x)); walk(top()); edge.forEach(x => OPEN.add(x.id)); }
  if (mode === 'none') { S.tx.node = null; S.tx.axis = null; SCROLL = { left: 0, top: 0 }; }
  A.views.taxonomy();
}
document.addEventListener('click', e => {
  const t = e.target.closest('[data-tnode],[data-tn],[data-tfold],[data-goto-cat]');
  if (!t) { const box = $('#tx-hits'); if (box && !e.target.closest('.tx-find')) box.hidden = true; return; }
  const ds = t.dataset;
  if (ds.tnode) {
    const x = find(ds.tnode); if (!x) return;
    const selected = x.virtual === 'root' ? !S.tx.node && !S.tx.axis : x.virtual ? !S.tx.node && S.tx.axis === x.axis.id : S.tx.node === x.id;
    if (x.children.length) { if (!OPEN.has(x.id)) OPEN.add(x.id); else if (selected && t.matches('.tnode')) OPEN.delete(x.id); }
    select(x, t.matches('.tnode'));
  }
  else if (ds.tn) { if ($('#tx-q')) $('#tx-q').value = ''; select(A.RF.node.get(ds.tn)); }
  else if (ds.tfold) fold(ds.tfold);
  else if (ds.gotoCat) { A.toggleNode(ds.gotoCat, true); A.toCatalogue(); }
});
/* Arrow keys walk the tree: right unfolds or goes to the first sub-term, left folds or goes to the parent. */
document.addEventListener('keydown', e => {
  const b = e.target.closest?.('.tnode'); if (!b || !e.key.startsWith('Arrow')) return;
  const x = find(b.dataset.tnode), order = layout().order.map(it => it.x), i = order.indexOf(x);
  let go = null;
  if (e.key === 'ArrowRight') { if (x.children.length && !OPEN.has(x.id)) { OPEN.add(x.id); go = x; } else go = x.children[0]; }
  else if (e.key === 'ArrowLeft') { if (OPEN.has(x.id) && x.children.length) { OPEN.delete(x.id); go = x; } else go = parent(x); }
  else if (e.key === 'ArrowDown') go = order[i + 1];
  else if (e.key === 'ArrowUp') go = order[i - 1];
  if (go) { e.preventDefault(); select(go, true); }
});
})();
