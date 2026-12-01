/* Core of the dashboard: data, state, routing, and the Documents tab.
   graph.js draws the Taxonomy tab and method.js the Method tab; both use window.App. */
(function () {
  "use strict";

  const { UI } = window.I18N;
  const LANGS = ["fr", "de", "en"];
  const AXES = ["organisation", "publics", "types_document", "offre_etudes", "themes"];
  const CHUNK = 60000;
  const $ = (id) => document.getElementById(id);

  /* ---------- small helpers ---------- */

  function h(tag, attrs, ...kids) {
    const el = tag === "svg" || tag === "path" ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
    for (const [key, value] of Object.entries(attrs || {})) {
      if (value == null || value === false) continue;
      if (key === "class") el.setAttribute("class", value);
      else if (key === "text") el.textContent = value;
      else if (key === "html") el.innerHTML = value;
      else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
      else if (key === "style") Object.assign(el.style, value);
      else el.setAttribute(key, value === true ? "" : value);
    }
    for (const kid of kids.flat(3)) {
      if (kid == null || kid === false) continue;
      el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
    }
    return el;
  }

  const icon = (d, size) => h("svg", { viewBox: "0 0 16 16", width: size || 14, height: size || 14, "aria-hidden": "true", class: "ico" }, h("path", { d, fill: "none", stroke: "currentColor", "stroke-width": "1.5", "stroke-linecap": "round", "stroke-linejoin": "round" }));
  const ICONS = {
    caret: "M6 3.5 10.5 8 6 12.5",
    close: "M4 4l8 8M12 4l-8 8",
    out: "M9 3h4v4M13 3 7.5 8.5M11 9.5V13H3V5h3.5",
    link: "M6.5 9.5 9.5 6.5M7 4.5l1-1a2.800 2.800 0 0 1 4 4l-1 1M9 11.5l-1 1a2.800 2.800 0 0 1-4-4l1-1",
    graph: "M3 8h3M10 4h3M10 12h3M6 8c2 0 2-4 4-4M6 8c2 0 2 4 4 4",
    filter: "M2.5 4h11M4.5 8h7M6.5 12h3",
    back: "M10 3.5 5.5 8 10 12.5",
    search: "M7 12A5 5 0 1 0 7 2a5 5 0 0 0 0 10zM11 11l3 3",
    folder: "M2 4.5h4l1.5 1.5H14v6.5H2z",
  };

  function norm(text) {
    return String(text).normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/ß/g, "ss").replace(/[^0-9a-z]+/g, " ").trim();
  }

  function locale() {
    return { fr: "fr-CH", de: "de-CH", en: "en-GB" }[S.lang];
  }

  function fmtDate(value) {
    if (!value) return null;
    const date = new Date(value);
    if (isNaN(date)) return value;
    return date.toLocaleString(locale(), { dateStyle: "long", timeStyle: "short" });
  }

  /* ---------- state ---------- */

  const stored = (key, fallback) => {
    try { return localStorage.getItem(key) || fallback; } catch (e) { return fallback; }
  };
  const store = (key, value) => {
    try { localStorage.setItem(key, value); } catch (e) { /* private window: the choice lasts for this visit */ }
  };

  const S = {
    lang: LANGS.includes(stored("lang")) ? stored("lang") : "fr",
    theme: stored("theme", ""),
    tab: "docs",
    run: null, ref: null, history: [],
    site: null, folder: [], nodes: new Set(), q: "", sort: "tree",
    docId: null, docTab: "summary",
    navMode: "folders", termFilter: "",
    openFolders: new Set(), openAxes: new Set(AXES), openNodes: new Set(),
    taxo: { source: "ref", node: null },
  };
  const t = (key) => UI[S.lang][key];
  const texts = new Map(); // "s/<id>" or "c/<id>" -> text

  /* ---------- data ---------- */

  function indexTree(axes, labelOf) {
    const nodes = new Map();
    for (const axis of axes) {
      for (const raw of axis.nodes || []) {
        nodes.set(raw.id, Object.assign({}, raw, { axis: axis.id, children: [], name: labelOf(raw) }));
      }
    }
    for (const node of nodes.values()) {
      if (node.parent && nodes.has(node.parent)) nodes.get(node.parent).children.push(node.id);
    }
    const ancestors = (id) => {
      const out = [];
      let parent = nodes.get(id) && nodes.get(id).parent;
      while (parent && nodes.has(parent) && !out.includes(parent)) { out.unshift(parent); parent = nodes.get(parent).parent; }
      return out;
    };
    const roots = (axisId) => [...nodes.values()].filter((n) => n.axis === axisId && !(n.parent && nodes.has(n.parent))).map((n) => n.id);
    return { axes, nodes, ancestors, roots };
  }

  function prepare(run, ref, history) {
    S.history = history;
    if (ref) {
      S.ref = Object.assign({ data: ref }, indexTree(ref.axes, (n) => n.labels));
    }
    if (run) {
      const tree = indexTree(run.axes, (n) => (n.labels && (n.labels[run.lang] || Object.values(n.labels)[0])) || n.id);
      const docs = new Map();
      for (const doc of run.documents) {
        doc.nodes = doc.nodes.filter((id) => tree.nodes.has(id));
        doc.all = new Set(doc.nodes);
        for (const id of doc.nodes) for (const up of tree.ancestors(id)) doc.all.add(up);
        doc.text = norm([doc.title, doc.url, ...Object.values(doc.tags || {}).flat(), ...doc.nodes.map((id) => tree.nodes.get(id).name)].join(" "));
        docs.set(doc.id, doc);
      }
      S.run = Object.assign({ data: run, docs }, tree);
    }
    // Same name in both taxonomies: a bridge between a run's term and a reference term.
    if (S.run && S.ref) {
      const names = new Map();
      for (const node of S.ref.nodes.values()) {
        if (node.status === "deprecated") continue;
        const all = [...Object.values(node.labels || {}), ...Object.values(node.alt_labels || {}).flat()];
        for (const name of all) names.set(norm(name) + "|" + node.axis, node.id);
      }
      S.refOfRun = new Map();
      S.runOfRef = new Map();
      for (const node of S.run.nodes.values()) {
        const all = [node.name, ...Object.values(node.alt_labels || {}).flat()];
        const hit = all.map((name) => names.get(norm(name) + "|" + node.axis)).find(Boolean);
        if (hit) {
          S.refOfRun.set(node.id, hit);
          if (!S.runOfRef.has(hit)) S.runOfRef.set(hit, []);
          S.runOfRef.get(hit).push(node.id);
        }
      }
    }
  }

  const refLabel = (node, lang) => (node.labels && (node.labels[lang || S.lang] || node.labels.en)) || node.id;
  const axisLabel = (axis) => (axis.labels && (axis.labels[S.lang] || axis.labels.en)) || axis.id;

  /* ---------- filtering ---------- */

  function matches(doc, skip) {
    if (!(skip && skip.site) && S.site && doc.site !== S.site) return false;
    if (!(skip && skip.folder) && S.site && S.folder.length) {
      for (let i = 0; i < S.folder.length; i++) if (doc.folders[i] !== S.folder[i]) return false;
    }
    for (const id of S.nodes) if (!doc.all.has(id)) return false;
    if (S.q) {
      for (const word of norm(S.q).split(" ")) if (word && !doc.text.includes(word)) return false;
    }
    return true;
  }

  const KIND_ORDER = { html: 0, pdf: 1, word: 2, excel: 3, other: 4 };
  function sorted(docs) {
    const byTitle = (a, b) => a.title.localeCompare(b.title, locale());
    if (S.sort === "title") return docs.sort(byTitle);
    if (S.sort === "kind") return docs.sort((a, b) => KIND_ORDER[a.kind] - KIND_ORDER[b.kind] || byTitle(a, b));
    const key = (d) => d.site + "/" + d.folders.join("/");
    return docs.sort((a, b) => key(a).localeCompare(key(b)) || (b.index - a.index) || KIND_ORDER[a.kind] - KIND_ORDER[b.kind] || byTitle(a, b));
  }

  /* ---------- top bar ---------- */

  function renderTop() {
    document.documentElement.lang = S.lang;
    document.title = t("title");
    $("brand-name").textContent = t("title");
    $("brand-run").textContent = S.run ? "Run " + S.run.data.run_id + ", " + new Date(S.run.data.finished_at || S.run.data.started_at).toLocaleDateString(locale(), { dateStyle: "long" }) : "";
    const tabs = [["docs", t("tabDocs")], ["taxo", t("tabTaxo")], ["method", t("tabMethod")]];
    $("tabs").replaceChildren(...tabs.map(([id, label]) =>
      h("a", { class: "tab" + (S.tab === id ? " on" : ""), href: "#" + id, role: "tab", "aria-selected": String(S.tab === id) }, label)));
    $("langs").setAttribute("aria-label", t("language"));
    $("langs").replaceChildren(...LANGS.map((lang) =>
      h("button", { type: "button", class: lang === S.lang ? "on" : "", "aria-pressed": String(lang === S.lang), onclick: () => { S.lang = lang; store("lang", lang); render(); } }, lang.toUpperCase())));
    $("theme").title = t("theme");
    $("theme").setAttribute("aria-label", t("theme"));
    $("github").title = t("github");
    $("github").setAttribute("aria-label", t("github"));
  }

  function applyTheme() {
    if (S.theme) document.documentElement.dataset.theme = S.theme;
    else delete document.documentElement.dataset.theme;
  }

  /* ---------- Documents: navigation pane ---------- */

  function renderNav() {
    const pane = $("pane-nav");
    const keep = pane.querySelector(".nav-scroll") ? pane.querySelector(".nav-scroll").scrollTop : 0;
    const run = S.run;
    const scope = run.data.documents.filter((d) => matches(d, { site: true, folder: true }));
    const perSite = new Map();
    for (const doc of scope) perSite.set(doc.site, (perSite.get(doc.site) || 0) + 1);

    const entry = h("div", { class: "entry" },
      h("h2", { class: "pane-title" }, t("entry")),
      h("button", { type: "button", class: "site" + (!S.site ? " on" : ""), onclick: () => setFilters({ site: null, folder: [] }) },
        h("span", { class: "site-host" }, t("allSites")), h("span", { class: "count" }, scope.length.toLocaleString(locale()))),
      run.data.sites.map((site) => {
        const unit = site.unit && run.nodes.get(site.unit);
        return h("button", { type: "button", class: "site" + (S.site === site.site ? " on" : "") + (perSite.get(site.site) ? "" : " none"), onclick: () => setFilters({ site: site.site, folder: [] }) },
          h("span", { class: "site-main" },
            h("span", { class: "site-host" }, site.site),
            unit ? h("span", { class: "site-unit" }, unit.name) : null),
          h("span", { class: "count" }, (perSite.get(site.site) || 0).toLocaleString(locale())));
      }));

    const mode = h("div", { class: "segmented", role: "group" },
      ["folders", "dimensions"].map((id) => h("button", { type: "button", class: S.navMode === id ? "on" : "", "aria-pressed": String(S.navMode === id), onclick: () => { S.navMode = id; renderNav(); } }, t(id))));

    const body = S.navMode === "folders" ? folderTree() : facets();
    pane.replaceChildren(
      h("div", { class: "pane-mobile-bar" }, h("button", { type: "button", class: "ghost", onclick: () => showPane("list") }, icon(ICONS.back), t("list"))),
      h("div", { class: "nav-scroll" }, entry, mode, body));
    pane.querySelector(".nav-scroll").scrollTop = keep;
  }

  function folderTree() {
    const docs = S.run.data.documents.filter((d) => matches(d, { folder: true }));
    const root = { name: "", kids: new Map(), total: 0, path: [] };
    for (const doc of docs) {
      const path = S.site ? doc.folders : [doc.site, ...doc.folders];
      let node = root;
      node.total++;
      path.forEach((part, i) => {
        if (!node.kids.has(part)) node.kids.set(part, { name: part, kids: new Map(), total: 0, path: path.slice(0, i + 1) });
        node = node.kids.get(part);
        node.total++;
      });
    }
    const selected = S.site ? S.folder.join("/") : null;
    const key = (path) => (S.site || "*") + "|" + path.join("/");
    const pick = (path) => {
      S.openFolders.add(key(path));
      if (S.site) setFilters({ folder: path });
      else setFilters({ site: path[0], folder: path.slice(1) });
    };

    function row(node, depth) {
      // A folder that only holds one folder is shown on the same line: "de / studies".
      let last = node;
      const names = [node.name];
      while (last.kids.size === 1 && [...last.kids.values()][0].total === last.total) {
        last = [...last.kids.values()][0];
        names.push(last.name);
      }
      const path = last.path;
      const id = path.join("/");
      const on = selected === id;
      const within = selected != null && (selected + "/").startsWith(id + "/");
      const open = S.openFolders.has(key(path)) || (within && !on) || depth === 0 && S.site != null;
      const hasKids = last.kids.size > 0;
      return h("li", {},
        h("div", { class: "tree-row" + (on ? " on" : ""), style: { paddingLeft: 8 + depth * 14 + "px" } },
          hasKids
            ? h("button", { type: "button", class: "caret" + (open ? " open" : ""), "aria-label": names.join(" / "), "aria-expanded": String(open), onclick: () => { const k = key(path); if (open) { S.openFolders.delete(k); if (within && !on) setFilters({ folder: path }); } else S.openFolders.add(k); renderNav(); } }, icon(ICONS.caret, 12))
            : h("span", { class: "caret none" }),
          h("button", { type: "button", class: "tree-label", onclick: () => pick(path) },
            h("span", { class: "tree-name" }, names.join(" / ")),
            h("span", { class: "count" }, last.total.toLocaleString(locale())))),
        hasKids && open ? h("ul", {}, [...last.kids.values()].sort((a, b) => a.name.localeCompare(b.name)).map((kid) => row(kid, depth + 1))) : null);
    }

    const rootRow = S.site
      ? h("div", { class: "tree-row root" + (S.folder.length === 0 ? " on" : "") },
          h("button", { type: "button", class: "tree-label", onclick: () => setFilters({ folder: [] }) },
            h("span", { class: "tree-name" }, S.site), h("span", { class: "count" }, root.total.toLocaleString(locale()))))
      : null;
    return h("div", { class: "tree" }, rootRow,
      h("ul", {}, [...root.kids.values()].sort((a, b) => (S.site ? a.name.localeCompare(b.name) : b.total - a.total)).map((kid) => row(kid, 0))));
  }

  function facets() {
    const run = S.run;
    const docs = run.data.documents.filter((d) => matches(d));
    const counts = new Map();
    for (const doc of docs) for (const id of doc.all) counts.set(id, (counts.get(id) || 0) + 1);
    const needle = norm(S.termFilter);

    function row(id, depth) {
      const node = run.nodes.get(id);
      const count = counts.get(id) || 0;
      if (!count && !S.nodes.has(id)) return null;
      const kids = node.children.filter((kid) => counts.get(kid) || S.nodes.has(kid)).sort((a, b) => (counts.get(b) || 0) - (counts.get(a) || 0));
      const open = S.openNodes.has(id);
      const on = S.nodes.has(id);
      return h("li", {},
        h("div", { class: "tree-row term" + (on ? " on" : ""), style: { paddingLeft: 8 + depth * 14 + "px" } },
          kids.length
            ? h("button", { type: "button", class: "caret" + (open ? " open" : ""), "aria-label": node.name, "aria-expanded": String(open), onclick: () => { open ? S.openNodes.delete(id) : S.openNodes.add(id); renderNav(); } }, icon(ICONS.caret, 12))
            : h("span", { class: "caret none" }),
          h("button", { type: "button", class: "tree-label", "aria-pressed": String(on), onclick: () => toggleNode(id) },
            h("span", { class: "tree-name" }, node.name),
            h("span", { class: "count" }, count.toLocaleString(locale())))),
        kids.length && open ? h("ul", {}, kids.map((kid) => row(kid, depth + 1))) : null);
    }

    const groups = run.axes.map((axis) => {
      const open = S.openAxes.has(axis.id);
      const chosen = [...S.nodes].filter((id) => run.nodes.get(id).axis === axis.id).length;
      let list;
      if (needle) {
        const hits = [...run.nodes.values()]
          .filter((n) => n.axis === axis.id && (counts.get(n.id) || S.nodes.has(n.id)) && norm([n.name, ...Object.values(n.alt_labels || {}).flat()].join(" ")).includes(needle))
          .sort((a, b) => (counts.get(b.id) || 0) - (counts.get(a.id) || 0)).slice(0, 40);
        if (!hits.length) return null;
        list = h("ul", {}, hits.map((n) => {
          const on = S.nodes.has(n.id);
          return h("li", {}, h("div", { class: "tree-row term" + (on ? " on" : ""), style: { paddingLeft: "8px" } }, h("span", { class: "caret none" }),
            h("button", { type: "button", class: "tree-label", "aria-pressed": String(on), onclick: () => toggleNode(n.id) },
              h("span", { class: "tree-name" }, n.name), h("span", { class: "count" }, (counts.get(n.id) || 0).toLocaleString(locale())))));
        }));
      } else {
        const roots = run.roots(axis.id).sort((a, b) => (counts.get(b) || 0) - (counts.get(a) || 0));
        list = h("ul", {}, roots.map((id) => row(id, 0)));
        if (!list.children.length) list = h("p", { class: "facet-empty" }, t("noTag"));
      }
      return h("section", { class: "facet axis-" + axis.id },
        h("button", { type: "button", class: "facet-head", "aria-expanded": String(open || !!needle), onclick: () => { open ? S.openAxes.delete(axis.id) : S.openAxes.add(axis.id); renderNav(); } },
          h("span", { class: "swatch" }), h("span", { class: "facet-name" }, axisLabel(axis)),
          chosen ? h("span", { class: "facet-chosen" }, chosen) : null,
          h("span", { class: "caret" + (open || needle ? " open" : "") }, icon(ICONS.caret, 12))),
        open || needle ? list : null);
    });

    const input = h("input", { type: "search", class: "term-filter", placeholder: t("filterTerms"), "aria-label": t("filterTerms"), value: S.termFilter,
      oninput: (e) => { S.termFilter = e.target.value; const at = e.target.selectionStart; renderNav(); const again = $("pane-nav").querySelector(".term-filter"); again.focus(); again.setSelectionRange(at, at); } });
    return h("div", { class: "facets" }, input, groups);
  }

  /* ---------- Documents: list pane ---------- */

  function renderList() {
    const pane = $("pane-list");
    const run = S.run;
    const docs = sorted(run.data.documents.filter((d) => matches(d)));
    S.visible = docs.map((d) => d.id);

    const search = h("label", { class: "search" }, icon(ICONS.search, 15),
      h("input", { type: "search", id: "q", placeholder: t("search"), "aria-label": t("search"), value: S.q, autocomplete: "off", spellcheck: "false",
        oninput: (e) => { S.q = e.target.value; clearTimeout(renderList.timer); renderList.timer = setTimeout(() => { renderListBody(); if (S.navMode === "dimensions") renderNav(); }, 120); } }));

    pane.replaceChildren(
      h("div", { class: "list-head" },
        h("div", { class: "list-top" },
          h("button", { type: "button", class: "ghost only-mobile", onclick: () => showPane("nav") }, icon(ICONS.filter), t("filters")),
          search),
        h("div", { id: "chips", class: "chips" }),
        h("div", { class: "list-bar" },
          h("span", { id: "list-count", class: "list-count" }),
          h("label", { class: "sort" }, h("span", { class: "sr" }, t("sort")),
            h("select", { onchange: (e) => { S.sort = e.target.value; renderListBody(); } },
              [["tree", t("sortTree")], ["title", t("sortTitle")], ["kind", t("sortKind")]].map(([value, label]) => h("option", { value, selected: S.sort === value }, label)))))),
      h("div", { id: "rows", class: "rows", tabindex: "0", onkeydown: listKeys }));
    renderListBody();
  }

  function renderListBody() {
    const run = S.run;
    const docs = sorted(run.data.documents.filter((d) => matches(d)));
    S.visible = docs.map((d) => d.id);
    $("list-count").textContent = t("documents")(docs.length);

    const chips = [];
    if (S.site && S.folder.length) {
      chips.push(h("span", { class: "chip folder" }, icon(ICONS.folder, 13), h("span", {}, S.folder.join(" / ")),
        h("button", { type: "button", "aria-label": t("remove"), onclick: () => setFilters({ folder: [] }) }, icon(ICONS.close, 11))));
    }
    for (const id of S.nodes) {
      const node = run.nodes.get(id);
      chips.push(h("span", { class: "chip axis-" + node.axis }, h("span", {}, node.name),
        h("button", { type: "button", "aria-label": t("remove"), onclick: () => toggleNode(id) }, icon(ICONS.close, 11))));
    }
    if (chips.length > 1) chips.push(h("button", { type: "button", class: "chip-clear", onclick: () => { S.nodes.clear(); setFilters({ folder: [] }); } }, t("clear")));
    $("chips").replaceChildren(...chips);
    $("chips").hidden = !chips.length;

    const rows = $("rows");
    if (!docs.length) {
      rows.replaceChildren(h("div", { class: "empty" }, h("p", { class: "empty-title" }, t("noResult")), h("p", {}, t("noResultHint"))));
      return;
    }
    const out = [];
    let group = null;
    for (const doc of docs) {
      const where = doc.site + (doc.folders.length ? " / " + doc.folders.join(" / ") : "");
      if (S.sort === "tree" && where !== group) {
        group = where;
        out.push(h("div", { class: "group" }, where));
      }
      out.push(h("a", { class: "row" + (doc.id === S.docId ? " on" : "") + (doc.attached_to ? " attached" : ""), href: "#docs/" + doc.id, "data-id": doc.id },
        h("span", { class: "kind kind-" + doc.kind }, { html: "HTML", pdf: "PDF", word: "DOC", excel: "XLS", other: "…" }[doc.kind]),
        h("span", { class: "row-main" },
          h("span", { class: "row-title" }, doc.title),
          h("span", { class: "row-sub" }, S.sort === "tree" ? doc.name : where + " / " + doc.name))));
    }
    rows.replaceChildren(...out);
    const current = rows.querySelector(".row.on");
    if (current) current.scrollIntoView({ block: "nearest" });
  }

  function listKeys(event) {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const at = S.visible.indexOf(S.docId);
    const next = S.visible[Math.max(0, Math.min(S.visible.length - 1, at + (event.key === "ArrowDown" ? 1 : -1)))];
    if (next) location.hash = "#docs/" + next;
  }

  /* ---------- Documents: one document ---------- */

  function nodeLine(id) {
    const run = S.run;
    const node = run.nodes.get(id);
    const path = run.ancestors(id).map((up) => run.nodes.get(up).name);
    return h("li", { class: "tagline" },
      h("button", { type: "button", class: "tag-main", title: t("filterBy"), onclick: () => { if (!S.nodes.has(id)) toggleNode(id); } },
        path.length ? h("span", { class: "tag-path" }, path.join(" / ") + " / ") : null,
        h("span", { class: "tag-name" }, node.name)),
      h("a", { class: "tag-go", href: "#taxo/run/" + id, title: t("showInGraph"), "aria-label": t("showInGraph") + " : " + node.name }, icon(ICONS.graph, 14)));
  }

  function renderDoc() {
    const pane = $("pane-doc");
    const run = S.run;
    const doc = S.docId && run.docs.get(S.docId);
    if (!doc) {
      const c = run.data.counts;
      pane.replaceChildren(h("div", { class: "doc-empty" },
        h("p", { class: "doc-empty-title" }, t("pick")),
        h("p", {}, t("pickHint")),
        h("dl", { class: "run-facts" },
          h("div", {}, h("dt", {}, t("tabDocs")), h("dd", {}, c.documents.toLocaleString(locale()))),
          h("div", {}, h("dt", {}, t("entry")), h("dd", {}, run.data.sites.length)),
          h("div", {}, h("dt", {}, t("dimensions")), h("dd", {}, run.axes.length)),
          h("div", {}, h("dt", {}, t("tabTaxo")), h("dd", {}, t("nodes")(c.nodes || run.nodes.size))))));
      return;
    }

    const parent = doc.attached_to && run.docs.get(doc.attached_to);
    const head = h("header", { class: "doc-head" },
      h("button", { type: "button", class: "ghost only-mobile", onclick: () => showPane("list") }, icon(ICONS.back), t("back")),
      h("p", { class: "doc-kind" },
        h("span", { class: "kind kind-" + doc.kind }, t("kind")[doc.kind]),
        doc.index ? h("span", { class: "doc-note" }, t("indexPage")) : null,
        parent ? h("span", { class: "doc-note" }, t("attachedTo") + " ", h("a", { href: "#docs/" + parent.id }, parent.title)) : null),
      h("h1", { class: "doc-title" }, doc.title),
      h("p", { class: "doc-url" }, h("a", { href: doc.url, target: "_blank", rel: "noopener noreferrer" }, doc.url)),
      h("div", { class: "doc-actions" },
        h("a", { class: "btn primary", href: doc.url, target: "_blank", rel: "noopener noreferrer" }, icon(ICONS.out), t("openSource")),
        h("button", { type: "button", class: "btn", onclick: (e) => { const label = e.currentTarget.lastChild; const done = () => { label.textContent = t("copied"); }; if (navigator.clipboard) navigator.clipboard.writeText(location.href).then(done, () => {}); } }, icon(ICONS.link), h("span", {}, t("copyLink")))));

    const strip = h("section", { class: "strip", "aria-label": t("classification") },
      run.axes.map((axis) => {
        const ids = doc.nodes.filter((id) => run.nodes.get(id).axis === axis.id);
        return h("div", { class: "strip-col axis-" + axis.id + (axis.id === "themes" ? " wide" : "") },
          h("h2", {}, axisLabel(axis)),
          ids.length ? h("ul", {}, ids.map(nodeLine)) : h("p", { class: "strip-none" }, t("noTag")));
      }));

    const tabs = h("div", { class: "doc-tabs", role: "tablist" },
      ["summary", "content", "metadata"].map((id) => h("button", { type: "button", role: "tab", class: S.docTab === id ? "on" : "", "aria-selected": String(S.docTab === id), onclick: () => { S.docTab = id; renderDoc(); } }, t(id))));

    const body = h("div", { class: "doc-body", id: "doc-body" });
    pane.replaceChildren(head, strip, tabs, body);
    pane.scrollTop = 0;
    if (S.docTab === "metadata") body.append(metadata(doc));
    else loadText(doc, S.docTab === "summary" ? "s" : "c", body);
  }

  function loadText(doc, folder, body) {
    const key = folder + "/" + doc.id;
    const show = (text) => {
      if (S.docId !== doc.id || !body.isConnected) return;
      // The tab already says "Summary": the model's own first heading would repeat it.
      if (folder === "s") text = text.replace(/^\s*#{1,3}\s*(Résumé|Zusammenfassung|Summary)\s*\n/, "");
      body.replaceChildren();
      const prose = h("div", { class: "prose" + (folder === "c" ? " source" : "") });
      body.append(prose);
      let at = 0;
      const more = () => {
        let end = Math.min(text.length, at + CHUNK);
        if (end < text.length) {
          const cut = text.lastIndexOf("\n\n", end);
          if (cut > at) end = cut;
        }
        prose.insertAdjacentHTML("beforeend", window.renderMarkdown(text.slice(at, end), doc.url));
        at = end;
        const old = body.querySelector(".more");
        if (old) old.remove();
        if (at < text.length) {
          body.append(h("div", { class: "more" }, h("span", {}, t("truncated")(text.length - at)), h("button", { type: "button", class: "btn", onclick: more }, t("showMore"))));
        }
      };
      more();
    };
    if (texts.has(key)) return show(texts.get(key));
    body.replaceChildren(h("p", { class: "loading" }, t("loading")));
    fetch("run/" + key + ".md").then((r) => { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then((text) => { texts.set(key, text); show(text); })
      .catch(() => { if (body.isConnected) body.replaceChildren(h("p", { class: "loading" }, t("loadFailed"))); });
  }

  function metadata(doc) {
    const run = S.run;
    const from = doc.discovered_from && [...run.docs.values()].find((d) => d.url === doc.discovered_from);
    const row = (label, value) => (value == null || value === "" ? null : h("div", { class: "meta-row" }, h("dt", {}, label), h("dd", {}, value)));
    const link = (url) => h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, url);
    const table = h("dl", { class: "meta" },
      row(t("mUrl"), link(doc.url)),
      row(t("mSite"), doc.site),
      row(t("mPath"), "/" + doc.folders.join("/")),
      row(t("mFormat"), t("kind")[doc.kind] + " (" + doc.mime + ")"),
      row(t("mChars"), t("chars")(doc.chars)),
      row(t("mHttp"), doc.http_status),
      row(t("mFetched"), fmtDate(doc.fetched_at)),
      row(t("mModified"), fmtDate(doc.last_modified)),
      row(t("mFrom"), from ? h("a", { href: "#docs/" + from.id }, from.title) : doc.discovered_from ? link(doc.discovered_from) : null),
      row(t("mDepth"), doc.depth),
      row(t("mModel"), run.data.model),
      row(t("mLang"), run.data.lang),
      row(t("mRun"), run.data.run_id),
      row(t("mId"), h("code", {}, doc.id)),
      row(t("mHash"), doc.content_hash ? h("code", {}, doc.content_hash) : null));
    const raw = h("section", { class: "rawtags" },
      h("h2", {}, t("rawTags")), h("p", { class: "hint" }, t("rawTagsHint")),
      h("dl", { class: "meta" }, run.axes.map((axis) => {
        const words = (doc.tags && doc.tags[axis.id]) || [];
        return h("div", { class: "meta-row axis-" + axis.id }, h("dt", {}, h("span", { class: "swatch" }), axisLabel(axis)),
          h("dd", {}, words.length ? words.map((w) => h("span", { class: "word" }, w)) : h("span", { class: "muted" }, t("noTag"))));
      })));
    return h("div", { class: "meta-wrap" }, table, raw);
  }

  /* ---------- state changes ---------- */

  function setFilters(change) {
    Object.assign(S, change);
    renderNav();
    renderListBody();
  }

  function toggleNode(id) {
    S.nodes.has(id) ? S.nodes.delete(id) : S.nodes.add(id);
    renderNav();
    renderListBody();
  }

  function showPane(name) {
    $("view-docs").dataset.pane = name;
  }

  /* ---------- routing and rendering ---------- */

  function readHash() {
    const parts = decodeURIComponent(location.hash.replace(/^#\/?/, "")).split("/");
    if (parts[0] === "taxo") {
      S.tab = "taxo";
      if (parts[1] === "ref" || parts[1] === "run") { S.taxo.source = parts[1]; S.taxo.node = parts[2] || null; }
    } else if (parts[0] === "method") {
      S.tab = "method";
    } else {
      S.tab = "docs";
      S.docId = parts[1] || null;
    }
  }

  let lastTab = null;
  function onHash() {
    const before = S.docId;
    readHash();
    if (S.tab === "docs" && lastTab === "docs" && S.run) {
      // Only the selection changed: keep the list where it is.
      if (before !== S.docId) {
        for (const row of $("rows").querySelectorAll(".row")) row.classList.toggle("on", row.dataset.id === S.docId);
        const current = $("rows").querySelector(".row.on");
        if (current) current.scrollIntoView({ block: "nearest" });
        renderDoc();
        showPane(S.docId ? "doc" : "list");
      }
      return;
    }
    render();
  }

  function render() {
    renderTop();
    for (const id of ["docs", "taxo", "method"]) $("view-" + id).hidden = S.tab !== id;
    lastTab = S.tab;
    if (S.tab === "docs") {
      if (!S.run) return renderNoRun();
      renderNav();
      renderList();
      renderDoc();
      showPane(S.docId ? "doc" : "list");
    } else if (S.tab === "taxo" && App.renderTaxo) {
      App.renderTaxo();
    } else if (S.tab === "method" && App.renderMethod) {
      App.renderMethod();
    }
  }

  function renderNoRun() {
    $("pane-nav").replaceChildren();
    $("pane-list").replaceChildren();
    $("pane-doc").replaceChildren(h("div", { class: "doc-empty" },
      h("p", { class: "doc-empty-title" }, t("noRun")), h("p", {}, t("noRunHint")),
      h("pre", {}, h("code", {}, "python -m uzh_crawler dashboard --out runs/<run>"))));
    $("view-docs").classList.add("no-run");
  }

  const App = (window.App = {
    S, h, $, t, icon, ICONS, norm, locale, fmtDate, refLabel, axisLabel, render,
    showDocsFor(nodeId) {
      S.nodes = new Set([nodeId]);
      S.site = null; S.folder = []; S.q = ""; S.navMode = "dimensions";
      S.openAxes.add(S.run.nodes.get(nodeId).axis);
      for (const up of S.run.ancestors(nodeId)) S.openNodes.add(up);
      S.docId = null;
      lastTab = null;
      location.hash = "#docs";
      if (S.tab === "docs") render();
    },
  });

  async function start() {
    applyTheme();
    $("theme").addEventListener("click", () => {
      const dark = S.theme ? S.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
      S.theme = dark ? "light" : "dark";
      store("theme", S.theme);
      applyTheme();
      if (S.tab === "taxo") render();
    });
    const get = (url, kind) => fetch(url).then((r) => { if (!r.ok) throw new Error(url); return r[kind](); });
    const [run, ref, history] = await Promise.allSettled([get("run/run.json", "json"), get("../taxonomy.json", "json"), get("../taxonomy.history.jsonl", "text")]);
    const lines = history.status === "fulfilled" ? history.value.split("\n").filter((l) => l.trim()).map((l) => { try { return JSON.parse(l); } catch (e) { return null; } }).filter(Boolean) : [];
    prepare(run.status === "fulfilled" ? run.value : null, ref.status === "fulfilled" ? ref.value : null, lines);
    if (!S.run && !S.ref) {
      $("error").hidden = false;
      $("error").textContent = t("loadError");
    }
    if (!S.run && !location.hash) S.tab = "taxo";
    readHashInitial();
    window.addEventListener("hashchange", onHash);
    render();
  }

  function readHashInitial() {
    if (location.hash) readHash();
    if (!S.run && S.taxo.source === "run") S.taxo.source = "ref";
  }

  // The other scripts register their views before the data arrives.
  document.addEventListener("DOMContentLoaded", start);
})();
