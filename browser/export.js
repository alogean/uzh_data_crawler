/* The Export tab: the taxonomy and the catalogue as an Excel workbook, a JSON file or SKOS in Turtle.
   Everything is built in the browser from the data the page already holds. */
(() => {
'use strict';
const A = window.App, { $, esc, S, T, I } = A;
const EX = { cat: true, scope: 'all', sum: false, run: true, ref: true };
const LANGS = ['de', 'fr', 'en'];
const label = x => A.lab(x);
const today = () => new Date().toISOString().slice(0, 10);

/* ---------- what to export ---------- */
function selection() {
  const cat = EX.cat && !!A.RUN, run = EX.run && !!A.RUN, ref = EX.ref && !!A.REF;
  return { cat, run, ref, docs: cat ? (EX.scope === 'sel' ? A.FILTERED : A.DOCS) : [] };
}
const SUMMARIES = {};
const outLang = () => (A.RUN && S.lang !== A.RUN.lang && (A.RUN.langs || []).includes(S.lang) ? S.lang : A.RUN?.lang || 'fr');
async function summaries() {
  const lang = outLang(), file = lang === A.RUN.lang ? 'run/summaries.json' : `run/summaries.${lang}.json`;
  if (!SUMMARIES[lang]) SUMMARIES[lang] = await fetch(file).then(r => { if (!r.ok) throw new Error(file + ': ' + r.status); return r.json(); });
  return SUMMARIES[lang];
}
function* walk(axis) {
  const go = function* (x) { yield x; for (const c of x.children) yield* go(c); };
  for (const r of axis.roots) yield* go(r);
}
const about = sel => [
  ['Title', 'askUZH Taxonomy and catalogue'], ['Generated on', today()], ['Source', A.REPO],
  ...(A.RUN ? [['Run', A.RUN.name || A.RUN.run_id], ['Run started', A.RUN.started_at], ['Model of summaries and terms', A.RUN.model], ['Documents in the run', A.N]] : []),
  ...(sel.cat ? [['Documents in this file', sel.docs.length]] : []),
  ...(A.REF ? [['Reference taxonomy version', A.REF.version], ['Reference taxonomy modified', A.REF.modified]] : []),
  ...(A.RUN ? [['Language of titles, summaries and terms', outLang()]] : []),
  ['Note', 'Summaries and classification are written by a language model and can be wrong.'],
];

/* ---------- JSON ---------- */
function toJSON(sel, sums) {
  const out = { kind: 'askuzh_export', generated_on: today(), source: A.REPO };
  if (sel.ref) out.reference_taxonomy = A.REF;
  if (sel.run || sel.cat) { const r = A.RUN; out.run = { name: r.name || r.run_id, started_at: r.started_at, finished_at: r.finished_at, lang: r.lang, model: r.model, counts: r.counts, sites: r.sites }; }
  if (sel.run) out.inferred_taxonomy = { axes: A.RUN.axes };
  if (sel.cat) out.catalogue = sel.docs.map(d => ({
    id: d.id, url: d.url, title: d.T, titles: { [A.RUN.lang]: d.title, ...d.titles }, site: d.site, folders: d.folders, name: d.name, kind: d.kind, mime: d.mime, http_status: d.http_status,
    fetched_at: d.fetched_at, last_modified: d.last_modified, discovered_from: d.discovered_from, depth: d.depth, content_hash: d.content_hash,
    chars: d.chars, attached_to: d.attached_to, index: d.index,
    terms: Object.fromEntries(A.RT.axes.map(ax => [ax.id, (d.ax[ax.id] || []).map(x => ({ id: x.id, label: label(x), path: A.pathOf(x).map(y => y.id) }))])),
    keywords: d.tags, excerpt: d.X, ...(sums ? { summary: sums[d.id] || '' } : {}),
  }));
  return JSON.stringify(out, null, 1);
}

/* ---------- SKOS, Turtle ---------- */
const lit = (text, lang) => '"' + String(text).replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\n/g, '\\n').replace(/\r/g, '\\r').replace(/\t/g, '\\t') + '"' + (lang ? '@' + lang : '');
const iri = url => '<' + String(url).replace(/[\u0000- <>"{}|^`\\]/g, c => '%' + c.charCodeAt(0).toString(16).toUpperCase().padStart(2, '0')) + '>';
const texts = (prop, values) => { const items = LANGS.filter(l => values?.[l]).map(l => lit(values[l], l)); return items.length ? [`${prop} ${items.join(', ')}`] : []; };
const block = (subject, kind, statements) => `${subject} ${[`a ${kind}`, ...statements].join(' ;\n    ')} .`;
function toTurtle(sel, sums) {
  const runBase = 'urn:askuzh:run:' + String(A.RUN?.name || A.RUN?.run_id || 'run').toLowerCase().replace(/[^a-z0-9]+/g, '-') + ':';
  const name = (prefix, base, id) => (/^[A-Za-z0-9_]+$/.test(id) ? `${prefix}:${id}` : iri(base + encodeURIComponent(id)));
  const lines = [
    '# askUZH Taxonomy and catalogue, generated on ' + today() + ' by the Export tab of the askUZH catalogue.',
    '# ' + A.REPO,
    '@prefix skos: <http://www.w3.org/2004/02/skos/core#> .', '@prefix dct: <http://purl.org/dc/terms/> .',
    '@prefix owl: <http://www.w3.org/2002/07/owl#> .', '@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .', '@prefix foaf: <http://xmlns.com/foaf/0.1/> .',
  ];
  if (sel.ref) lines.push(`@prefix tx: <${A.REF.uri_base}> .`);
  if (sel.run || sel.cat) lines.push(`@prefix run: <${runBase}> .`);
  lines.push('');
  if (sel.ref) {
    const ref = A.REF, base = ref.uri_base, tx = id => name('tx', base, id);
    const active = x => x.status !== 'deprecated';
    const notes = id => { const n = A.HIST.filter(e => e.id === id && e.change !== 'reject').map(e => lit(`${e.version} (${e.date}) ${e.change}: ${e.reason}`, 'en')); return n.length ? [`skos:changeNote ${n.join(', ')}`] : []; };
    lines.push('# Reference taxonomy, version ' + ref.version, '');
    for (const ax of A.RF.axes) {
      const tops = ax.roots.filter(active).map(x => tx(x.id));
      lines.push(block(tx(ax.id), 'skos:ConceptScheme', [
        ...texts('skos:prefLabel', ax.labels), ...texts('skos:definition', ax.definition), `owl:versionInfo ${lit(ref.version)}`,
        ...(ref.modified ? [`dct:modified "${ref.modified}"^^xsd:date`] : []), ...(tops.length ? [`skos:hasTopConcept ${tops.join(', ')}`] : []), ...notes(ax.id),
      ]), '');
    }
    for (const ax of A.RF.axes) for (const x of walk(ax)) {
      const st = [`skos:inScheme ${tx(ax.id)}`, `skos:notation ${lit(x.id)}`];
      if (active(x)) {
        st.push(x.up ? `skos:broader ${tx(x.up.id)}` : `skos:topConceptOf ${tx(ax.id)}`);
        const kids = x.children.filter(active).map(c => tx(c.id)); if (kids.length) st.push(`skos:narrower ${kids.join(', ')}`);
      }
      st.push(...texts('skos:prefLabel', x.labels));
      const alt = LANGS.flatMap(l => (x.alt_labels?.[l] || []).map(w => lit(w, l))); if (alt.length) st.push(`skos:altLabel ${alt.join(', ')}`);
      st.push(...texts('skos:definition', x.definition), ...texts('skos:scopeNote', x.scope_note), ...texts('skos:editorialNote', ref.status_legend?.[x.status]), ...notes(x.id));
      if (x.sources?.length) st.push(`dct:source ${x.sources.map(iri).join(', ')}`);
      if (!active(x)) { st.push('owl:deprecated true'); if (x.replaced_by?.length) st.push(`dct:isReplacedBy ${x.replaced_by.map(tx).join(', ')}`); }
      lines.push(block(tx(x.id), 'skos:Concept', st), '');
    }
  }
  const rn = id => name('run', runBase, id);
  if (sel.run) {
    const any = (prop, values) => { const items = Object.entries(values || {}).flatMap(([l, v]) => [].concat(v).filter(Boolean).map(w => lit(w, l))); return items.length ? [`${prop} ${items.join(', ')}`] : []; };
    lines.push('# Taxonomy inferred from the run: one scheme per axis. Its terms have no definition.', '');
    for (const ax of A.RT.axes) lines.push(block(rn('axis_' + ax.id), 'skos:ConceptScheme', [...texts('skos:prefLabel', ax.labels), ...(A.RUN.taxonomy_updated_at ? [`dct:modified ${lit(A.RUN.taxonomy_updated_at)}^^xsd:dateTime`] : []), ...(ax.roots.length ? [`skos:hasTopConcept ${ax.roots.map(x => rn(x.id)).join(', ')}`] : [])]), '');
    for (const ax of A.RT.axes) for (const x of walk(ax)) {
      lines.push(block(rn(x.id), 'skos:Concept', [
        `skos:inScheme ${rn('axis_' + ax.id)}`, `skos:notation ${lit(x.id)}`,
        x.up ? `skos:broader ${rn(x.up.id)}` : `skos:topConceptOf ${rn('axis_' + ax.id)}`,
        ...(x.children.length ? [`skos:narrower ${x.children.map(c => rn(c.id)).join(', ')}`] : []),
        ...any('skos:prefLabel', x.labels), ...any('skos:altLabel', x.alt_labels), ...any('skos:hiddenLabel', x.narrower),
        ...(x.origin ? [`skos:editorialNote ${lit('origin: ' + x.origin, 'en')}`] : []),
      ]), '');
    }
  }
  if (sel.cat) {
    const lang = outLang();
    lines.push('# Catalogue: one foaf:Document per address, linked to its terms by dct:subject.', '');
    for (const d of sel.docs) {
      const st = [`dct:title ${[lit(d.title, A.RUN.lang), ...Object.entries(d.titles || {}).map(([l, v]) => lit(v, l))].join(', ')}`, `dct:identifier ${lit(d.id)}`, `dct:isPartOf ${iri('https://' + d.site + '/')}`];
      if (d.mime) st.push(`dct:format ${lit(d.mime)}`);
      const subjects = A.RT.axes.flatMap(ax => (d.ax[ax.id] || []).map(x => rn(x.id))); if (subjects.length) st.push(`dct:subject ${subjects.join(', ')}`);
      if (sums?.[d.id]) st.push(`dct:abstract ${lit(sums[d.id], lang)}`); else if (d.X) st.push(`dct:description ${lit(d.X, lang)}`);
      lines.push(block(iri(d.url), 'foaf:Document', st), '');
    }
  }
  return lines.join('\n');
}

/* ---------- Excel: a minimal .xlsx writer (a zip of XML parts) ---------- */
const wellFormed = s => (s.toWellFormed ? s.toWellFormed() : s);
const xml = s => wellFormed(String(s)).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFE\uFFFF]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const colName = i => { let s = ''; for (i++; i > 0; i = Math.floor((i - 1) / 26)) s = String.fromCharCode(65 + (i - 1) % 26) + s; return s; };
function sheetXML(sheet) {
  const cell = (v, r, c, style) => {
    const ref = colName(c) + r;
    if (v == null || v === '') return '';
    if (typeof v === 'number' && isFinite(v)) return `<c r="${ref}"${style}><v>${v}</v></c>`;
    return `<c r="${ref}" t="inlineStr"${style}><is><t xml:space="preserve">${xml(String(v).slice(0, 32000))}</t></is></c>`;
  };
  const rows = [sheet.cols.map(c => c[0]), ...sheet.rows].map((row, i) => `<row r="${i + 1}">${row.map((v, c) => cell(v, i + 1, c, i ? '' : ' s="1"')).join('')}</row>`).join('');
  const last = colName(sheet.cols.length - 1) + (sheet.rows.length + 1);
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>${sheet.cols.map((c, i) => `<col min="${i + 1}" max="${i + 1}" width="${c[1]}" customWidth="1"/>`).join('')}</cols><sheetData>${rows}</sheetData><autoFilter ref="A1:${last}"/></worksheet>`;
}
function workbookParts(sheets) {
  const head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
  return [
    ['[Content_Types].xml', `${head}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${sheets.map((s, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')}</Types>`],
    ['_rels/.rels', `${head}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>`],
    ['xl/workbook.xml', `${head}<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>${sheets.map((s, i) => `<sheet name="${xml(s.name).replace(/"/g, '&quot;')}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join('')}</sheets></workbook>`],
    ['xl/_rels/workbook.xml.rels', `${head}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${sheets.map((s, i) => `<Relationship Id="rId${i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join('')}<Relationship Id="rId${sheets.length + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`],
    ['xl/styles.xml', `${head}<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs></styleSheet>`],
    ...sheets.map((s, i) => [`xl/worksheets/sheet${i + 1}.xml`, sheetXML(s)]),
  ];
}
const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
const crc32 = u8 => { let c = 0xFFFFFFFF; for (let i = 0; i < u8.length; i++) c = CRC[(c ^ u8[i]) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
async function deflate(u8) {
  if (typeof CompressionStream !== 'function') return null;
  try { return new Uint8Array(await new Response(new Blob([u8]).stream().pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer()); } catch { return null; }
}
async function zip(parts) {
  const enc = new TextEncoder(), chunks = [], central = [];
  let offset = 0;
  for (const [name, text] of parts) {
    const raw = enc.encode(text), packed = await deflate(raw), data = packed || raw, nameB = enc.encode(name);
    const h = new DataView(new ArrayBuffer(30));
    h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true); h.setUint16(8, packed ? 8 : 0, true);
    h.setUint16(10, 0, true); h.setUint16(12, 0x21, true); h.setUint32(14, crc32(raw), true); h.setUint32(18, data.length, true); h.setUint32(22, raw.length, true);
    h.setUint16(26, nameB.length, true); h.setUint16(28, 0, true);
    const c = new DataView(new ArrayBuffer(46));
    c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true); c.setUint16(10, packed ? 8 : 0, true);
    c.setUint16(12, 0, true); c.setUint16(14, 0x21, true); c.setUint32(16, crc32(raw), true); c.setUint32(20, data.length, true); c.setUint32(24, raw.length, true);
    c.setUint16(28, nameB.length, true); c.setUint32(42, offset, true);
    chunks.push(new Uint8Array(h.buffer), nameB, data); central.push(new Uint8Array(c.buffer), nameB);
    offset += 30 + nameB.length + data.length;
  }
  const size = central.reduce((a, b) => a + b.length, 0), end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, parts.length, true); end.setUint16(10, parts.length, true); end.setUint32(12, size, true); end.setUint32(16, offset, true);
  return new Blob([...chunks, ...central, new Uint8Array(end.buffer)], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
}
function toSheets(sel, sums) {
  const sheets = [], join = list => list.join('; ');
  if (sel.cat) {
    const axes = A.RT.axes;
    sheets.push({
      name: 'Catalogue',
      cols: [['Title', 46], ['URL', 60], ['Site', 16], ['Folder', 30], ['File', 28], ['Format', 9], ...axes.map(a => [label(a), 34]), ['Excerpt', 60], ...(sums ? [['Summary', 90]] : []),
        ['MIME type', 22], ['HTTP', 7], ['Downloaded', 24], ['Last modified', 28], ['Text characters', 12], ['Link depth', 8], ['Discovered from', 50], ['Term ids', 50], ['Id', 18]],
      rows: sel.docs.map(d => [d.T, d.url, d.site, d.fp, d.name, d.kind, ...axes.map(a => join((d.ax[a.id] || []).map(label))), d.X, ...(sums ? [sums[d.id] || ''] : []),
        d.mime, d.http_status, d.fetched_at, d.last_modified, d.chars, d.depth, d.discovered_from, join(d.nodes || []), d.id]),
    });
  }
  if (sel.run) {
    const rows = [];
    for (const ax of A.RT.axes) for (const x of walk(ax)) rows.push([label(ax), x.depth + 1, label(x), A.pathOf(x).map(label).join(' > '), x.id, x.up?.id || '', join(Object.values(x.alt_labels || {}).flat()), join(Object.values(x.narrower || {}).flat()), x.origin || '', x.documents ?? 0, x.documents_below ?? x.documents ?? 0]);
    sheets.push({ name: 'Run taxonomy', cols: [['Axis', 18], ['Level', 7], ['Term', 36], ['Path', 60], ['Id', 32], ['Parent id', 32], ['Other names', 50], ['Narrower terms filed here', 40], ['Origin', 11], ['Documents', 11], ['Documents with terms below', 14]], rows });
  }
  if (sel.ref) {
    const rows = [], per = v => LANGS.map(l => v?.[l] || '');
    for (const ax of A.RF.axes) for (const x of walk(ax)) rows.push([ax.id, x.depth + 1, x.id, x.up?.id || '', ...per(x.labels), ...per(x.definition), join(LANGS.flatMap(l => (x.alt_labels?.[l] || []).map(w => `${w} (${l})`))), ...per(x.scope_note), x.status || '', join(x.sources || [])]);
    sheets.push({ name: 'Reference taxonomy', cols: [['Axis', 16], ['Level', 7], ['Id', 28], ['Parent id', 28], ['Label de', 30], ['Label fr', 30], ['Label en', 30], ['Definition de', 60], ['Definition fr', 60], ['Definition en', 60], ['Other names', 40], ['Scope note de', 40], ['Scope note fr', 40], ['Scope note en', 40], ['Status', 10], ['Sources', 50]], rows });
  }
  sheets.push({ name: 'About', cols: [['Field', 32], ['Value', 70]], rows: about(sel) });
  return sheets;
}

/* ---------- the tab ---------- */
function save(blob, name) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
const sizeOf = n => (n > 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' kB');
async function run(format) {
  const t = T(), status = $('#ex-status'), sel = selection();
  if (!sel.cat && !sel.run && !sel.ref) { status.textContent = t.exNothing; return; }
  status.textContent = t.exWorking;
  try {
    const sums = sel.cat && EX.sum ? await summaries() : null;
    const name = `askuzh-taxonomy-${today()}.${format}`;
    const blob = format === 'xlsx' ? await zip(workbookParts(toSheets(sel, sums)))
      : format === 'json' ? new Blob([toJSON(sel, sums)], { type: 'application/json' })
      : new Blob([toTurtle(sel, sums)], { type: 'text/turtle' });
    save(blob, name);
    status.textContent = t.exDone(name, sizeOf(blob.size));
    A.lastExport = { name, blob };
  } catch (err) { console.error(err); status.textContent = t.exFailed; }
}

A.views.export = function () {
  const el = $('#view-export'), t = T(), hasRun = !!A.RUN, hasRef = !!A.REF;
  const opt = (key, title, sub, on, enabled, extra = '') => `<label class="ex-opt${enabled ? '' : ' off'}${extra}"><input type="checkbox" data-exk="${key}"${on && enabled ? ' checked' : ''}${enabled ? '' : ' disabled'}><b>${esc(title)}</b><small>${esc(enabled ? sub : t.exUnavailable)}</small></label>`;
  const radio = (value, text) => `<label class="ex-opt sub"><input type="radio" name="ex-scope" data-exscope="${value}"${EX.scope === value ? ' checked' : ''}${EX.cat ? '' : ' disabled'}><span>${esc(text)}</span></label>`;
  const card = (fmt, title, ext, text) => `<div class="ex-card"><h3>${esc(title)}<code>${ext}</code></h3><p>${esc(text)}</p><button type="button" class="btn primary" data-ex="${fmt}">${I('down')}${esc(t.download)}</button></div>`;
  el.innerHTML = `<div class="sec-title" style="margin-top:0"><div><h2>${esc(t.exTitle)}</h2><p>${esc(t.exText)}</p></div></div>
    <div class="ex-grid">
      <div class="panel"><h3>${esc(t.exWhat)}</h3>
        ${opt('cat', t.exCatalogue, t.exCatalogueSub, EX.cat, hasRun)}
        ${hasRun ? radio('all', t.exScopeAll(A.N)) + radio('sel', t.exScopeSel(A.FILTERED.length)) + opt('sum', t.exSummaries, t.exSummariesSub, EX.sum, EX.cat, ' sub') : ''}
        ${opt('run', t.exRun, hasRun ? t.exRunSub(A.RT.node.size) : '', EX.run, hasRun)}
        ${opt('ref', t.exRef, hasRef ? t.exRefSub(A.REF.version, A.RF.node.size) : '', EX.ref, hasRef)}
      </div>
      <div><div class="ex-fmt">
        ${card('xlsx', 'Excel', '.xlsx', t.exXlsx)}${card('json', 'JSON', '.json', t.exJson)}${card('ttl', 'SKOS / Turtle', '.ttl', t.exTtl)}
      </div><p class="ex-status" id="ex-status" aria-live="polite"></p></div>
    </div>`;
};
document.addEventListener('change', e => {
  const ds = e.target.dataset || {};
  if (ds.exk) { EX[ds.exk] = e.target.checked; A.views.export(); }
  else if (ds.exscope) EX.scope = ds.exscope;
});
document.addEventListener('click', e => { const b = e.target.closest('[data-ex]'); if (b) run(b.dataset.ex); });
A.exportBuild = { toJSON, toTurtle, toSheets, workbookParts, zip, selection };
})();
