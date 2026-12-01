/* The Method tab: how the taxonomy is made, with the figures of the loaded run. */
(function () {
  "use strict";

  const App = window.App;
  const { S, h, $ } = App;
  const REPO = "https://github.com/alogean/uzh_data_crawler";

  const COMMANDS = [
    "git clone " + REPO,
    "cd uzh_data_crawler",
    "python3 -m venv .venv && source .venv/bin/activate",
    'pip install -e ".[dev]"',
    "",
    "python -m uzh_crawler crawl phil.uzh.ch --out runs/phil --max-pages 0",
    "python -m uzh_crawler scrape --out runs/phil",
    "python -m uzh_crawler semanticer --out runs/phil",
    "python -m uzh_crawler dashboard --out runs/phil",
  ].join("\n");

  const EXPORT = "python -m uzh_crawler taxonomy export --format ttl --output taxonomy.ttl";

  function figures() {
    const run = S.run && S.run.data;
    const ref = S.ref && S.ref.data;
    const num = (value) => (value == null ? "–" : Number(value).toLocaleString(App.locale()));
    const decided = S.history.filter((entry) => entry.change !== "init");
    return {
      urls: num(run && run.counts.urls),
      documents: num(run && run.counts.documents),
      terms: num(run && run.counts.terms),
      nodes: num(run && run.counts.nodes),
      sites: run ? run.sites.length : "–",
      model: (run && run.model) || "Claude",
      refNodes: num(ref && S.ref.nodes.size),
      version: (ref && ref.version) || "–",
      accepted: decided.filter((entry) => entry.change !== "reject").length,
      rejected: decided.filter((entry) => entry.change === "reject").length,
    };
  }

  App.renderMethod = function () {
    const m = window.I18N.METHOD[S.lang](figures());
    const list = (items) => h("ul", { class: "m-list" }, items.map((text) => h("li", {}, text)));
    $("view-method").replaceChildren(h("div", { class: "m-wrap" },
      h("header", { class: "m-head" }, h("h1", {}, m.title), h("p", { class: "m-lead" }, m.lead)),

      h("section", { class: "m-section" },
        h("h2", {}, m.stepsTitle),
        h("ol", { class: "steps" }, m.steps.map((step, i) =>
          h("li", { class: "step" },
            h("div", { class: "step-mark" }, h("span", { class: "step-no" }, i + 1)),
            h("div", { class: "step-body" },
              h("p", { class: "step-name" }, step.name, h("code", {}, step.cmd)),
              h("p", { class: "step-figure" }, h("strong", {}, step.figure), " ", step.unit),
              h("p", { class: "step-text" }, step.text)))))),

      h("section", { class: "m-section" },
        h("h2", {}, m.twoTitle),
        h("div", { class: "two" }, m.two.map((item, i) =>
          h("div", { class: "two-item " + (i ? "is-ref" : "is-run") },
            h("h3", {}, item.name), h("p", { class: "two-file" }, h("code", {}, item.file)), h("p", {}, item.text),
            h("a", { class: "btn small", href: "#taxo/" + (i ? "ref" : "run") }, App.t(i ? "srcRef" : "srcRun")))))),

      h("section", { class: "m-section" }, h("h2", {}, m.rulesTitle), h("p", {}, m.rulesLead), list(m.rules)),
      h("section", { class: "m-section" }, h("h2", {}, m.limitsTitle), list(m.limits)),

      h("section", { class: "m-section m-code" },
        h("h2", {}, m.codeTitle), h("p", {}, m.codeLead),
        h("pre", {}, h("code", {}, COMMANDS)),
        h("p", { class: "m-note" }, m.codeNote),
        h("p", { class: "m-actions" },
          h("a", { class: "btn primary", href: REPO, target: "_blank", rel: "noopener" }, m.repo),
          h("a", { class: "btn", href: REPO + "/tree/taxonomie-uzh/docs", target: "_blank", rel: "noopener" }, m.docs))),

      h("section", { class: "m-section" },
        h("h2", {}, m.exportsTitle), h("p", {}, m.exportsLead),
        h("pre", {}, h("code", {}, EXPORT)),
        h("p", { class: "m-formats" }, ["csv", "json", "md", "ttl"].map((f) => h("code", {}, "--format " + f))))));
    $("view-method").scrollTop = 0;
  };
})();
