/* The Statistics tab: figures of the current selection, bars per term, a cross table, other attributes. */
(() => {
'use strict';
const A = window.App, { $, esc, S, T, lab, barRow } = A;

function dimPanel(k) {
  const t = T(), cnt = A.facetCounts(k), values = A.dimValues(k);
  const total = [...cnt.values()].reduce((a, b) => a + b, 0), max = Math.max(1, ...cnt.values());
  const on = v => k === 'site' ? S.site === v : !!S.f[k]?.has(v);
  const attrs = v => k === 'site' ? `data-site="${esc(v)}"` : `data-fk="${k}" data-fv="${esc(v)}"`;
  return `<div class="panel"><h3>${esc(A.DIMS[k].label())}</h3><p class="psub">${esc(t.values(values.filter(v => cnt.get(v)).length))} · ${esc(t.docs(total))}</p>`
    + values.map(v => barRow(attrs(v), A.vlabel(k, v), cnt.get(v) || 0, max, total, { on: on(v), empty: v === '' })).join('') + '</div>';
}

function heatColumns() {
  const t = T(), k = S.heat;
  if (k.startsWith('ax:')) {
    const ax = A.axisOf(k.slice(3));
    return ax.roots.filter(r => A.CNT.get(r.id)).map(r => ({ v: r.id, label: lab(r), has: d => d.cl.has(r.id) }));
  }
  const cnt = new Map(); for (const d of A.FILTERED) { const v = A.val(d, k); cnt.set(v, (cnt.get(v) || 0) + 1); }
  return A.dimValues(k).filter(v => cnt.get(v)).map(v => ({ v, label: v === '' ? t.noValue : A.vlabel(k, v), has: d => A.val(d, k) === v }));
}
function heatHTML(ax) {
  const t = T(), cols = heatColumns(), rows = ax.roots.filter(r => A.CNT.get(r.id));
  if (!rows.length || !cols.length) return `<p class="psub">${esc(t.noResult)}</p>`;
  const M = rows.map(r => cols.map(c => 0)); let max = 1;
  for (const d of A.FILTERED) rows.forEach((r, i) => { if (!d.cl.has(r.id)) return; cols.forEach((c, j) => { if (c.has(d)) { M[i][j]++; if (M[i][j] > max) max = M[i][j]; } }); });
  let h = `<table class="heat"><thead><tr><th scope="col">${esc(t.term)}</th>${cols.map(c => `<th scope="col">${esc(c.label)}</th>`).join('')}<th scope="col" style="text-align:right">${esc(t.total)}</th></tr></thead><tbody>`;
  rows.forEach((r, i) => {
    const tds = cols.map((c, j) => {
      const n = M[i][j], x = Math.pow(n / max, 0.6);
      return n ? `<td><button type="button" class="${x > 0.52 ? 'hi' : ''}" style="--v:${x.toFixed(3)}" data-heat-r="${esc(r.id)}" data-heat-v="${esc(c.v)}" data-tip="${esc(lab(r))} × ${esc(c.label)}: ${esc(t.docs(n))}">${n}</button></td>` : `<td><button type="button" class="z" tabindex="-1" aria-label="0">·</button></td>`;
    }).join('');
    h += `<tr><th scope="row"><i class="sw" style="--c:var(--t${r.cv})"></i>${esc(lab(r))}</th>${tds}<td class="tot">${A.CNT.get(r.id) || 0}</td></tr>`;
  });
  return h + '</tbody></table>';
}

A.views.stats = function () {
  const el = $('#view-stats'), t = T();
  if (!A.RUN) { el.innerHTML = `<div class="empty"><b>${esc(t.noRun)}</b>${esc(t.noRunHint)}</div>`; return; }
  const F = A.FILTERED, n = F.length, CNT = A.CNT, RT = A.RT, N = A.N;
  const used = [...RT.node.keys()].filter(id => CNT.get(id)).length;
  const per = F.map(d => (d.nodes || []).length).sort((a, b) => a - b);
  const files = F.filter(d => d.kind !== 'html').length;
  const kpis = [
    [t.kDocs, A.fmtN(n), n === N ? t.kWhole : t.kOf(N)],
    [t.kSites, new Set(F.map(d => d.site)).size, t.kSitesSub],
    [t.kTerms, `${A.fmtN(used)} / ${A.fmtN(RT.node.size)}`, t.kTermsSub(RT.node.size - used)],
    [t.kPerDoc, per.length ? per[Math.floor(per.length / 2)] : 0, t.kPerDocSub],
    [t.kFiles, A.fmtN(files), t.kFilesSub(n - files)],
  ].map(([l, v, s]) => `<div class="kpi"><div class="kl">${esc(l)}</div><div class="kv2">${v}</div><div class="ks">${esc(s)}</div></div>`).join('');

  const ax = A.axisOf(S.statAx);
  const axisSelect = (id, label, value, options) => `<div class="heat-ctrl"><span>${esc(label)}</span><label class="selwrap"><span class="sr">${esc(label)}</span><select id="${id}">${options.map(([v, l]) => `<option value="${esc(v)}"${v === value ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select></label></div>`;
  const roots = ax.roots.filter(r => CNT.get(r.id) || S.nodes.has(r.id));
  const max1 = Math.max(1, ...roots.map(r => CNT.get(r.id) || 0));
  const l1 = `<h3>${esc(t.level1)}</h3><p class="psub">${esc(t.docs(n))}, ${esc(t.stNoFilter)}</p>`
    + roots.map(r => barRow(`data-node="${esc(r.id)}"`, lab(r), CNT.get(r.id) || 0, max1, n, { on: S.nodes.has(r.id), color: '--t' + r.cv, sw: 1 })).join('');
  const withKids = roots.map(r => [r, r.children.filter(c => CNT.get(c.id)).sort((a, b) => CNT.get(b.id) - CNT.get(a.id)).slice(0, 10)]).filter(([, kids]) => kids.length);
  const max2 = Math.max(1, ...withKids.flatMap(([, kids]) => kids.map(c => CNT.get(c.id))));
  const l2 = withKids.map(([r, kids]) => `<div class="panel" style="--c:var(--t${r.cv});--lw:56%"><div class="sm-head"><button type="button" data-node="${esc(r.id)}"><i class="sw"></i><span>${esc(lab(r))}</span></button><span class="n">${CNT.get(r.id) || 0}</span></div>`
    + kids.map(c => barRow(`data-node="${esc(c.id)}"`, lab(c), CNT.get(c.id), max2, n, { on: S.nodes.has(c.id), color: '--t' + r.cv, tip: A.pathLab(c) })).join('') + '</div>').join('');

  const axes = RT.axes.map(a => {
    const rs = a.roots.filter(r => CNT.get(r.id)), max = Math.max(1, ...rs.map(r => CNT.get(r.id)));
    return `<div class="panel" style="--lw:60%"><h3>${esc(lab(a))}</h3><p class="psub">${esc(t.terms(a.nodes.filter(x => CNT.get(x.id)).length))}</p>`
      + rs.map(r => barRow(`data-node="${esc(r.id)}"`, lab(r), CNT.get(r.id), max, n, { on: S.nodes.has(r.id), color: '--t' + r.cv, sw: 1 })).join('') + '</div>';
  }).join('');

  const heatOptions = [['site', t.site], ['kind', t.format], ['size', t.size], ...RT.axes.filter(a => a !== ax).map(a => ['ax:' + a.id, lab(a)])];
  if (!heatOptions.some(([v]) => v === S.heat)) S.heat = 'site';
  const axisOptions = RT.axes.map(a => [a.id, lab(a)]);

  el.innerHTML = `<div class="kpis">${kpis}</div>
    <div class="sec-title"><div><h2>${esc(t.stAxisTitle)}</h2><p>${esc(t.stAxisText)}</p></div>${axisSelect('st-axis', t.axis, S.statAx, axisOptions)}</div>
    <div class="grid-2"><div class="panel">${l1}</div><div class="grid-sm">${l2}</div></div>
    <div class="sec-title"><div><h2>${esc(t.stAxesTitle)}</h2><p>${esc(t.stAxesText)}</p></div></div>
    <div class="grid-dim">${axes}</div>
    <div class="sec-title"><div><h2>${esc(t.stHeatTitle)}</h2><p>${esc(t.stHeatText)}</p></div>${axisSelect('st-heat-c', t.columns, S.heat, heatOptions)}</div>
    <div class="panel heat-wrap">${heatHTML(ax)}</div>
    <div class="sec-title"><div><h2>${esc(t.stOtherTitle)}</h2><p>${esc(t.stOtherText)}</p></div></div>
    <div class="grid-dim">${['site', 'kind', 'depth', 'size'].map(dimPanel).join('')}</div>`;
  $('#st-axis').addEventListener('change', e => { S.statAx = e.target.value; A.views.stats(); });
  $('#st-heat-c').addEventListener('change', e => { S.heat = e.target.value; A.views.stats(); });
};

document.addEventListener('click', e => {
  const t = e.target.closest('[data-heat-r]'); if (!t) return;
  const v = t.dataset.heatV, k = S.heat;
  S.nodes.add(t.dataset.heatR);
  if (k.startsWith('ax:')) S.nodes.add(v);
  else if (k === 'site') { S.site = v; S.folder = ''; }
  else S.f[k] = new Set([v]);
  A.reset();
});
})();
