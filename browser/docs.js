/* The Documentation tab: how the taxonomy is made, with the figures of the loaded run, and where the code is. */
(() => {
'use strict';
const A = window.App, { $, esc, S, I } = A;

const COMMANDS = [
  'git clone ' + A.REPO,
  'cd uzh_data_crawler',
  'python3 -m venv .venv && source .venv/bin/activate',
  'pip install -e ".[dev]"',
  '',
  'python -m uzh_crawler crawl phil.uzh.ch --out runs/phil --max-pages 0',
  'python -m uzh_crawler scrape --out runs/phil',
  'python -m uzh_crawler semanticer --out runs/phil',
  'python -m uzh_crawler dashboard --out runs/phil',
].join('\n');

function figures() {
  const run = A.RUN, ref = A.REF;
  const num = v => (v == null ? '–' : A.fmtN(v));
  const decided = A.HIST.filter(e => e.change !== 'init');
  return {
    urls: num(run?.counts.urls), documents: num(run?.counts.documents), terms: num(run?.counts.terms), nodes: num(run?.counts.nodes),
    sites: run ? run.sites.length : '–', model: run?.model || 'Claude', source: A.T().langName[run?.lang || 'fr'],
    refNodes: num(ref ? A.RF.node.size : null), version: ref?.version || '–',
    accepted: decided.filter(e => e.change !== 'reject').length, rejected: decided.filter(e => e.change === 'reject').length,
  };
}

A.views.documentation = function () {
  const m = window.I18N.DOC[S.lang](figures()), t = A.T();
  const list = items => `<ul class="plist">${items.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`;
  const head = (title, text) => `<div class="sec-title"><div><h2>${esc(title)}</h2>${text ? `<p>${esc(text)}</p>` : ''}</div></div>`;
  $('#view-documentation').innerHTML = `<div class="doc-wrap">
    <h1>${esc(m.title)}</h1><p class="lede">${esc(m.lead)}</p>
    ${head(m.stepsTitle, m.stepsText)}
    <ol class="steps">${m.steps.map(s => `<li><p class="st-n">${esc(s.name)}<code>${esc(s.cmd)}</code></p><p class="st-f">${esc(s.figure)}</p><p class="st-u">${esc(s.unit)}</p><p class="st-t">${esc(s.text)}</p></li>`).join('')}</ol>
    ${head(m.twoTitle)}
    <div class="two">${m.two.map((x, i) => `<div class="panel"><h3>${esc(x.name)}</h3><p class="psub"><code>${esc(x.file)}</code></p><p>${esc(x.text)}</p><a class="btn" href="#taxonomy/${i ? 'ref' : 'run'}" style="text-decoration:none">${esc(i ? t.srcRef : t.srcRun)}</a></div>`).join('')}</div>
    ${head(m.rulesTitle, m.rulesLead)}${list(m.rules)}
    ${head(m.limitsTitle)}${list(m.limits)}
    ${head(m.codeTitle, m.codeLead)}
    <pre class="cmd">${esc(COMMANDS)}</pre>
    <p class="model-note" style="font-size:13px">${esc(m.codeNote)}</p>
    <div class="d-actions"><a class="btn primary" href="${A.REPO}" target="_blank" rel="noopener">${I('github')}${esc(m.repo)}</a><a class="btn" href="${A.REPO}/tree/taxonomie-uzh/docs" target="_blank" rel="noopener">${I('ext')}${esc(m.docs)}</a><a class="btn" href="#export">${I('down')}${esc(m.toExport)}</a></div>
  </div>`;
};
})();
