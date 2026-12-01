/* The Taxonomy tab: a band of the first two levels, one column per level of the tree, and the sheet of a term.
   Two sources: the reference (taxonomy.json, three languages) and the tree inferred from the run. */
(() => {
'use strict';
const A = window.App, { $, esc, S, T, lab, I } = A;
const LANGS = ['de', 'fr', 'en'];
const tree = () => (S.tx.src === 'ref' ? A.RF : A.RT);
const isRun = () => S.tx.src === 'run';
const weight = x => (isRun() ? A.CNT.get(x.id) || 0 : x.size);

/* A term of one taxonomy and a term of the other are the same when they share a name on the same axis. */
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

function current() {
  const t = tree();
  let node = S.tx.node ? t.node.get(S.tx.node) : null;
  let axis = node ? node.axis : t.axes.find(a => a.id === S.tx.axis) || t.axes[0];
  if (!node) S.tx.node = null;
  S.tx.axis = axis?.id || null;
  return { t, node, axis };
}

function band(axis, path) {
  const all = !isRun() || axis.full;
  const roots = axis.roots.filter(r => weight(r) > 0 || all);
  const total = roots.reduce((a, r) => a + Math.max(1, weight(r)), 0) || 1;
  const tip = x => `${A.pathLab(x)}: ${isRun() ? T().docs(weight(x)) : T().termsBelow(x.size)}`;
  let r1 = '', r2 = '';
  for (const r of roots) {
    const w = Math.max(1, weight(r)), share = w / total;
    r1 += `<button type="button" class="ici-seg${share < 0.035 ? ' narrow' : ''}${path.includes(r) ? ' on' : ''}" style="flex-grow:${w};--c:var(--t${r.cv});--ci:var(--t${r.cv}i)" data-tn="${esc(r.id)}" data-tip="${esc(tip(r))}" aria-label="${esc(tip(r))}">${share >= 0.12 ? `<span class="nm">${esc(lab(r))}</span>` : ''}</button>`;
    const kids = r.children.filter(c => weight(c) > 0 || all);
    r2 += `<span class="ici-grp" style="flex-grow:${w}">${kids.map(c => `<button type="button" class="ici-seg${path.includes(c) ? ' on' : ''}" style="flex-grow:${Math.max(1, weight(c))};--c:var(--t${r.cv})" data-tn="${esc(c.id)}" data-tip="${esc(tip(c))}" aria-label="${esc(tip(c))}"></button>`).join('')}</span>`;
  }
  return roots.length ? `<div class="ici"><div class="ici-row r1">${r1}</div><div class="ici-row r2">${r2}</div></div>` : '';
}

function column(list, level, path, title) {
  const rows = list.filter(x => !isRun() || x.axis.full || weight(x) > 0 || path.includes(x));
  const max = Math.max(1, ...rows.map(weight));
  return `<div class="mcol"><div class="fh"><b>${esc(title)}</b><span>${esc(T().level(level + 1))}</span></div>` + rows.map(x => {
    const n = weight(x);
    return `<button type="button" class="mrow" data-tn="${esc(x.id)}" aria-pressed="${path.includes(x)}" style="--c:var(--t${A.cv(x)});--w:${n / max * 100}">${level === 0 ? '<i class="sw"></i>' : '<span></span>'}<span class="mn">${esc(lab(x))}${x.status === 'deprecated' ? ` <small>${esc(x.status)}</small>` : ''}</span><span class="n">${n || ''}${x.children.length ? ' ›' : ''}</span></button>`;
  }).join('') + '</div>';
}

const lang3 = (values, lead) => `<dl class="lang3">${[S.lang, ...LANGS.filter(l => l !== S.lang)].map(l => `<dt>${l}</dt>` + (values?.[l] ? `<dd${lead && l === S.lang ? ' class="lead"' : ''}>${esc(values[l])}</dd>` : `<dd class="missing">${esc(T().missing)}</dd>`)).join('')}</dl>`;
const section = (title, body) => (body ? `<section class="d-sec"><h3>${esc(title)}</h3>${body}</section>` : '');
const tagList = list => (list?.length ? `<span class="kw">${list.map(w => `<span class="tag">${esc(w)}</span>`).join('')}</span>` : '');

function crumbs(axis, node) {
  const parts = [`<button type="button" data-tax="${esc(axis.id)}">${esc(lab(axis))}</button>`];
  if (node) for (const y of A.pathOf(node).slice(0, -1)) parts.push(`<button type="button" data-tn="${esc(y.id)}">${esc(lab(y))}</button>`);
  return `<div class="crumbs">${parts.join('<span>›</span>')}</div>`;
}

function sheet(axis, node) {
  const t = T();
  if (!node) {
    const def = axis.definition ? lang3(axis.definition) : '';
    return `<div class="crumbs"><span>${esc(t.axisSheet)}</span></div><h3>${esc(lab(axis))}</h3><p class="sid">${esc(axis.id)} · ${esc(t.terms(axis.nodes.length))}</p>`
      + section(t.definition, def) + `<p class="note">${esc(t.pickTerm)}</p>`;
  }
  const twin = bridge(node);
  const twinBtn = twin ? `<div class="d-actions"><a class="btn" href="#taxonomy/${twin.kind}/${encodeURIComponent(twin.id)}" style="text-decoration:none">${esc(node.kind === 'ref' ? t.alsoInRun : t.alsoInRef)}</a></div>` : '';
  let h = crumbs(axis, node) + `<h3><i class="sw" style="--c:var(--t${A.cv(node)});width:13px;height:13px"></i>${esc(lab(node))}</h3><p class="sid">${esc(node.id)}</p>`;
  const described = !!node.definition, inRun = node.kind === 'run';
  if (described) {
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
  } else {
    h += section(t.origin, node.origin ? `<p class="d-sum">${esc(t.originText[node.origin] || node.origin)}</p>` : '')
      + section(t.altLabels, tagList(Object.values(node.alt_labels || {}).flat()))
      + section(t.narrower, tagList(Object.values(node.narrower || {}).flat()))
      + `<p class="note">${esc(t.noDefinition)}</p>`;
  }
  if (described !== inRun) h += twinBtn;
  if (!inRun) return h;
  const docs = A.FILTERED.filter(d => d.cl.has(node.id));
  S._taxoDocs = docs;
  const SHOW = 40;
  h += `<section class="d-sec"><h3>${esc(t.documentsH)}</h3><div class="mdocs-head" style="margin:0 0 10px"><p>${esc(t.docsOf(node.documents || 0, node.documents_below ?? node.documents ?? 0))}${A.hasFilters() ? ' · ' + esc(t.activeFilters) : ''}</p><button type="button" class="btn" data-goto-cat="${esc(node.id)}">${esc(t.filterCatalogue)}</button></div>`
    + (docs.length ? docs.slice(0, SHOW).map(d => `<button type="button" class="drow" data-open="${d.i}" data-list="taxo"><span class="dt">${A.hl(d.T)}</span><span class="tag ty">${esc(t.kind[d.kind] || d.kind)}</span><span class="dr">${A.hl(d.X)}</span><span class="dm"><span class="host" style="margin-left:0">${esc(d.site)}</span></span></button>`).join('')
        + (docs.length > SHOW ? `<p class="psub" style="margin:10px 0 0;font-size:12.5px;color:var(--muted)">${esc(t.docs(docs.length))} · <button type="button" class="linkbtn" data-goto-cat="${esc(node.id)}">${esc(t.filterCatalogue)}</button></p>` : '')
      : `<div class="empty">${esc(t.noDocs)}</div>`)
    + '</section>';
  return h;
}

A.views.taxonomy = function () {
  const el = $('#view-taxonomy'), t = T();
  const { t: tr, node, axis } = current();
  if (!axis) { el.innerHTML = `<div class="empty"><b>${esc(t.noRun)}</b>${esc(t.loadError)}</div>`; return; }
  const path = node ? A.pathOf(node) : [];
  const sources = [['ref', t.srcRef, A.RF], ['run', t.srcRun, A.RT]].filter(([, , x]) => x.axes.length);
  const cols = [column(axis.roots, 0, path, lab(axis))];
  path.forEach((x, i) => { if (x.children.length) cols.push(column(x.children, i + 1, path, lab(x))); });
  const keep = $('#tx-q')?.value || '';
  el.innerHTML = `<div class="sec-title" style="margin-top:0"><div><h2>${esc(t.txTitle)}</h2><p>${esc(t.txText)}</p></div></div>
    <div class="tx-bar">
      <div class="segc" role="group" aria-label="${esc(t.srcLabel)}">${sources.map(([k, l, x]) => `<button type="button" data-tsrc="${k}" aria-pressed="${S.tx.src === k}">${esc(l)}<span class="n">${A.fmtN(x.node.size)}</span></button>`).join('')}</div>
      <div class="segc" role="group" aria-label="${esc(t.axis)}">${tr.axes.map(a => `<button type="button" data-tax="${esc(a.id)}" aria-pressed="${a === axis}">${esc(lab(a))}<span class="n">${a.nodes.length}</span></button>`).join('')}</div>
      <div class="tx-find"><label class="search">${I('search')}<span class="sr">${esc(t.findTerm)}</span><input id="tx-q" type="search" placeholder="${esc(t.findTerm)}" autocomplete="off" spellcheck="false"></label><div class="tx-hits" id="tx-hits" hidden></div></div>
    </div>
    <p class="tx-src-note">${esc(isRun() ? t.srcRunNote : t.srcRefNote(A.REF?.version || '', A.fmtDate(A.REF?.modified)))}</p>
    ${band(axis, path)}
    <div class="txg"><div class="cols" id="tx-cols">${cols.join('')}</div><aside class="sheet" id="tx-sheet">${sheet(axis, node)}</aside></div>`;
  const q = $('#tx-q'); q.value = keep;
  q.addEventListener('input', () => hits(q.value));
  q.addEventListener('focus', () => hits(q.value));
  const c = $('#tx-cols'); c.scrollLeft = c.scrollWidth;
  c.querySelectorAll('.mrow[aria-pressed="true"]').forEach(b => { const col = b.parentElement; col.scrollTop = Math.max(0, b.offsetTop - col.clientHeight / 2); });
};

function hits(query) {
  const box = $('#tx-hits'), terms = A.norm(query).split(/\s+/).filter(Boolean);
  if (!terms.length) { box.hidden = true; return; }
  const found = [];
  for (const x of tree().node.values()) {
    const hay = names(x).join(' ');
    if (terms.every(w => hay.includes(w))) { found.push(x); if (found.length >= 12) break; }
  }
  box.innerHTML = found.length ? found.map(x => `<button type="button" data-tn="${esc(x.id)}">${esc(lab(x))}<small>${esc(lab(x.axis))}${x.up ? ' › ' + esc(A.pathLab(x.up)) : ''}</small></button>`).join('') : `<button type="button" disabled>${esc(T().noResult)}</button>`;
  box.hidden = false;
}

function select(id) {
  S.tx.node = id;
  history.replaceState(null, '', `#taxonomy/${S.tx.src}/${encodeURIComponent(id)}`);
  A.views.taxonomy();
}
document.addEventListener('click', e => {
  const t = e.target.closest('[data-tn],[data-tsrc],[data-tax],[data-goto-cat]');
  if (!t) { const box = $('#tx-hits'); if (box && !e.target.closest('.tx-find')) box.hidden = true; return; }
  const ds = t.dataset;
  if (ds.tn) { if ($('#tx-q')) $('#tx-q').value = ''; select(ds.tn); }
  else if (ds.tsrc) { S.tx.src = ds.tsrc; S.tx.node = null; history.replaceState(null, '', '#taxonomy/' + ds.tsrc); A.views.taxonomy(); }
  else if (ds.tax) { S.tx.axis = ds.tax; S.tx.node = null; history.replaceState(null, '', '#taxonomy/' + S.tx.src); A.views.taxonomy(); }
  else if (ds.gotoCat) { A.toggleNode(ds.gotoCat, true); A.toCatalogue(); }
});
})();
