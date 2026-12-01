/* The Taxonomy tab: a tree you can walk through, and the sheet of the selected term.
   Two sources share the same drawing: the reference taxonomy and the run's inferred one. */
(function () {
  "use strict";

  const App = window.App;
  const { S, h, $, icon, ICONS } = App;
  const t = (key) => App.t(key);
  const SVG = "http://www.w3.org/2000/svg";
  const COL = 270, ROW = 28, MAX_LABEL = 34;
  const ROOT = "-root";
  const axisKey = (id) => "axis-" + id;

  const G = {
    drawn: null,                       // the source now in the SVG
    open: { ref: null, run: null },    // expanded keys per source
    pos: new Map(), els: new Map(), links: new Map(),
    view: { k: 1, x: 40, y: 40 },
    frame: 0, moved: false, recenter: true, query: "",
  };

  /* ---------- one model for both sources ---------- */

  function model() {
    const kind = S.taxo.source === "run" && S.run ? "run" : "ref";
    const tree = kind === "run" ? S.run : S.ref;
    const items = new Map();
    const label = (node) => (kind === "run" ? node.name : App.refLabel(node));
    const order = (ids) => (kind === "run" ? ids.slice().sort((a, b) => tree.nodes.get(b).documents_below - tree.nodes.get(a).documents_below) : ids);
    items.set(ROOT, { key: ROOT, label: t("root"), kids: tree.axes.map((a) => axisKey(a.id)), up: null, type: "root" });
    for (const axis of tree.axes) {
      items.set(axisKey(axis.id), { key: axisKey(axis.id), label: App.axisLabel(axis), axis: axis.id, kids: order(tree.roots(axis.id)), up: ROOT, type: "axis", data: axis, count: (axis.nodes || []).length });
    }
    for (const node of tree.nodes.values()) {
      const parent = node.parent && tree.nodes.has(node.parent) ? node.parent : axisKey(node.axis);
      items.set(node.id, { key: node.id, label: label(node), axis: node.axis, kids: order(node.children), up: parent, type: "node", data: node,
        count: kind === "run" ? node.documents_below : null, retired: node.status === "deprecated" });
    }
    return { kind, tree, items };
  }

  function openSet(m) {
    if (!G.open[m.kind]) G.open[m.kind] = new Set([ROOT, ...m.tree.axes.map((a) => axisKey(a.id))]);
    return G.open[m.kind];
  }

  function reveal(m, key) {
    const open = openSet(m);
    let up = m.items.get(key) && m.items.get(key).up;
    while (up) { open.add(up); up = m.items.get(up).up; }
  }

  /* ---------- layout and drawing ---------- */

  function layout(m) {
    const open = openSet(m);
    const pos = new Map();
    let row = 0;
    (function place(key, depth) {
      const item = m.items.get(key);
      const kids = open.has(key) ? item.kids : [];
      let y;
      if (kids.length) {
        kids.forEach((kid) => place(kid, depth + 1));
        y = (pos.get(kids[0]).y + pos.get(kids[kids.length - 1]).y) / 2;
      } else {
        y = row++ * ROW;
      }
      pos.set(key, { x: depth * COL, y, up: item.up });
    })(ROOT, 0);
    return pos;
  }

  const short = (text) => (text.length > MAX_LABEL ? text.slice(0, MAX_LABEL - 1).trimEnd() + "…" : text);
  const curve = (a, b) => { const mid = (a.x + b.x) / 2; return "M" + a.x + " " + a.y + "C" + mid + " " + a.y + " " + mid + " " + b.y + " " + b.x + " " + b.y; };

  function draw(m, animate) {
    const open = openSet(m);
    const next = layout(m);
    const nodesG = $("graph-nodes"), linksG = $("graph-links");
    const selected = S.taxo.node || ROOT;
    const trail = new Set();
    for (let key = selected; key; key = m.items.get(key) ? m.items.get(key).up : null) trail.add(key);

    for (const [key, el] of G.els) if (!next.has(key)) { el.remove(); G.els.delete(key); }
    for (const [key, el] of G.links) if (!next.has(key)) { el.remove(); G.links.delete(key); }

    const from = new Map();
    for (const [key, target] of next) {
      const item = m.items.get(key);
      let el = G.els.get(key);
      if (!el) {
        el = document.createElementNS(SVG, "g");
        el.setAttribute("tabindex", "0");
        el.setAttribute("role", "button");
        el.dataset.key = key;
        el.append(document.createElementNS(SVG, "circle"), document.createElementNS(SVG, "text"));
        nodesG.append(el);
        G.els.set(key, el);
      }
      const expanded = open.has(key) && item.kids.length > 0;
      el.setAttribute("class", "gn" + (item.axis ? " axis-" + item.axis : "") + " t-" + item.type + (item.kids.length ? (expanded ? " open" : " shut") : " leaf") + (key === selected ? " sel" : "") + (trail.has(key) ? " trail" : "") + (item.retired ? " retired" : ""));
      el.setAttribute("aria-label", item.label);
      if (item.kids.length) el.setAttribute("aria-expanded", String(expanded));
      const circle = el.firstChild, text = el.lastChild;
      circle.setAttribute("r", item.type === "node" ? (item.kids.length ? 5 : 3.5) : 7);
      text.textContent = short(item.label);
      if (item.count != null && item.type === "node") {
        const count = document.createElementNS(SVG, "tspan");
        count.setAttribute("class", "n");
        count.setAttribute("dx", 7);
        count.textContent = item.count;
        text.append(count);
      }
      text.setAttribute("x", expanded ? -11 : 11);
      text.setAttribute("text-anchor", expanded ? "end" : "start");
      text.setAttribute("dy", "0.34em");
      if (!el.querySelector("title")) el.append(document.createElementNS(SVG, "title"));
      el.querySelector("title").textContent = item.label;

      if (item.up && !G.links.has(key)) {
        const path = document.createElementNS(SVG, "path");
        linksG.append(path);
        G.links.set(key, path);
      }
      if (item.up) G.links.get(key).setAttribute("class", "gl" + (item.axis ? " axis-" + item.axis : "") + (trail.has(key) ? " trail" : ""));

      // A node that appears grows out of its nearest visible ancestor.
      let start = G.pos.get(key);
      for (let up = item.up; !start && up; up = m.items.get(up).up) start = G.pos.get(up);
      from.set(key, start || target);
    }

    cancelAnimationFrame(G.frame);
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const began = performance.now();
    const duration = animate && !reduce ? 260 : 0;
    const step = (now) => {
      const p = duration ? Math.min(1, (now - began) / duration) : 1;
      const e = 1 - Math.pow(1 - p, 3);
      const at = new Map();
      for (const [key, target] of next) {
        const a = from.get(key);
        at.set(key, { x: a.x + (target.x - a.x) * e, y: a.y + (target.y - a.y) * e });
      }
      for (const [key, point] of at) {
        G.els.get(key).setAttribute("transform", "translate(" + point.x + "," + point.y + ")");
        const up = next.get(key).up;
        if (up) G.links.get(key).setAttribute("d", curve(at.get(up), point));
      }
      if (p < 1) G.frame = requestAnimationFrame(step);
    };
    G.pos = next;
    step(began);
  }

  function applyView(smooth) {
    const root = $("graph-root");
    root.classList.toggle("smooth", !!smooth);
    root.style.transform = "translate(" + G.view.x + "px," + G.view.y + "px) scale(" + G.view.k + ")";
  }

  function centre(key, smooth) {
    const point = G.pos.get(key);
    const box = $("graph").getBoundingClientRect();
    if (!point || !box.width) return;
    G.view.x = box.width * 0.38 - point.x * G.view.k;
    G.view.y = box.height * 0.5 - point.y * G.view.k;
    applyView(smooth);
  }

  function fit(smooth) {
    const box = $("graph").getBoundingClientRect();
    if (!box.width || !G.pos.size) return;
    let maxX = 0, maxY = 0;
    for (const point of G.pos.values()) { maxX = Math.max(maxX, point.x); maxY = Math.max(maxY, point.y); }
    // Never smaller than readable: a tall tree is walked, not shrunk.
    const k = Math.max(0.72, Math.min(1, (box.width - 150) / (maxX + COL), (box.height - 70) / (maxY + ROW)));
    const root = G.pos.get(ROOT);
    G.view = { k, x: 110, y: maxY * k + 70 <= box.height ? (box.height - maxY * k) / 2 : box.height / 2 - root.y * k };
    applyView(smooth);
  }

  /* ---------- interaction ---------- */

  function select(key, fromGraph) {
    G.recenter = !fromGraph;
    const target = "#taxo/" + (S.taxo.source === "run" && S.run ? "run" : "ref") + (key && key !== ROOT ? "/" + key : "");
    if (location.hash === target) App.renderTaxo();
    else location.hash = target;
  }

  function clickNode(key) {
    const m = model();
    const item = m.items.get(key);
    const open = openSet(m);
    const current = (S.taxo.node || ROOT) === key;
    if (item.kids.length) {
      if (!open.has(key)) open.add(key);
      else if (current) open.delete(key);
    }
    select(key, true);
  }

  function wire() {
    const svg = $("graph-svg");
    let drag = null;
    svg.addEventListener("pointerdown", (e) => {
      drag = { x: e.clientX, y: e.clientY, vx: G.view.x, vy: G.view.y };
      G.moved = false;
    });
    window.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (!G.moved && Math.hypot(dx, dy) < 4) return;
      G.moved = true;
      svg.classList.add("dragging");
      G.view.x = drag.vx + dx;
      G.view.y = drag.vy + dy;
      applyView(false);
    });
    window.addEventListener("pointerup", () => { drag = null; svg.classList.remove("dragging"); });
    svg.addEventListener("wheel", (e) => {
      e.preventDefault();
      const box = svg.getBoundingClientRect();
      const px = e.clientX - box.left, py = e.clientY - box.top;
      zoomAt(px, py, Math.exp(-Math.max(-60, Math.min(60, e.deltaY)) * 0.004));
    }, { passive: false });
    svg.addEventListener("click", (e) => {
      if (G.moved) return;
      const node = e.target.closest(".gn");
      if (node) clickNode(node.dataset.key);
    });
    svg.addEventListener("keydown", (e) => {
      const node = e.target.closest && e.target.closest(".gn");
      if (node && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); clickNode(node.dataset.key); }
    });
    window.addEventListener("resize", () => { if (S.tab === "taxo" && !S.taxo.node) fit(false); });
  }

  function zoomAt(px, py, factor) {
    const k = Math.max(0.3, Math.min(2.2, G.view.k * factor));
    const ratio = k / G.view.k;
    G.view.x = px - (px - G.view.x) * ratio;
    G.view.y = py - (py - G.view.y) * ratio;
    G.view.k = k;
    applyView(false);
  }

  /* ---------- toolbar ---------- */

  function bar(m) {
    const source = h("div", { class: "segmented", role: "group", "aria-label": t("source") },
      [["ref", t("srcRef"), t("srcRefHint"), !!S.ref], ["run", t("srcRun"), t("srcRunHint"), !!S.run]].map(([id, label, hint, ok]) =>
        h("button", { type: "button", class: m.kind === id ? "on" : "", disabled: !ok, title: hint, "aria-pressed": String(m.kind === id), onclick: () => { S.taxo.source = id; S.taxo.node = null; G.recenter = true; location.hash = "#taxo/" + id; } }, label)));

    const axes = h("div", { class: "axis-chips" }, m.tree.axes.map((axis) =>
      h("button", { type: "button", class: "axis-chip axis-" + axis.id + (S.taxo.node === axisKey(axis.id) ? " on" : ""), onclick: () => { openSet(m).add(axisKey(axis.id)); select(axisKey(axis.id)); } },
        h("span", { class: "swatch" }), App.axisLabel(axis), h("span", { class: "count" }, (axis.nodes || []).length))));

    const results = h("ul", { class: "find-results", hidden: true });
    const find = h("div", { class: "find" }, icon(ICONS.search, 15),
      h("input", { type: "search", placeholder: t("findNode"), "aria-label": t("findNode"), value: G.query, autocomplete: "off", spellcheck: "false",
        oninput: (e) => { G.query = e.target.value; search(m, results); },
        onfocus: () => search(m, results),
        onkeydown: (e) => { if (e.key === "Enter" && results.firstChild) results.firstChild.firstChild.click(); if (e.key === "Escape") results.hidden = true; },
        onblur: () => setTimeout(() => { results.hidden = true; }, 180) }),
      results);

    $("taxo-bar").replaceChildren(source, axes, find);
  }

  function search(m, results) {
    const needle = App.norm(G.query);
    if (!needle) { results.hidden = true; return; }
    const hits = [];
    for (const item of m.items.values()) {
      if (item.type !== "node") continue;
      const node = item.data;
      const names = m.kind === "run" ? [node.name, ...Object.values(node.alt_labels || {}).flat()] : [node.id, ...Object.values(node.labels || {}), ...Object.values(node.alt_labels || {}).flat()];
      const hay = App.norm(names.join(" | "));
      if (hay.includes(needle)) hits.push({ item, rank: App.norm(item.label).startsWith(needle) ? 0 : 1 });
    }
    hits.sort((a, b) => a.rank - b.rank || (b.item.count || 0) - (a.item.count || 0) || a.item.label.localeCompare(b.item.label));
    results.replaceChildren(...hits.slice(0, 9).map(({ item }) =>
      h("li", {}, h("button", { type: "button", class: "axis-" + item.axis, onmousedown: (e) => e.preventDefault(), onclick: () => { results.hidden = true; select(item.key); } },
        h("span", { class: "swatch" }), h("span", { class: "find-label" }, item.label),
        h("span", { class: "find-axis" }, App.axisLabel(m.tree.axes.find((a) => a.id === item.axis)))))));
    if (!hits.length) results.replaceChildren(h("li", { class: "find-none" }, t("noTag")));
    results.hidden = false;
  }

  /* ---------- the sheet ---------- */

  const LANG_NAME = { de: "Deutsch", fr: "Français", en: "English" };
  const langsFirst = () => [S.lang, ...["de", "fr", "en"].filter((l) => l !== S.lang)];

  function crumbs(m, key) {
    const trail = [];
    for (let up = m.items.get(key).up; up && up !== ROOT; up = m.items.get(up).up) trail.unshift(m.items.get(up));
    if (!trail.length) return null;
    return h("p", { class: "crumbs" }, trail.map((item, i) => [i ? h("span", { class: "sep" }, "/") : null, h("a", { href: "#taxo/" + m.kind + "/" + item.key }, item.label)]));
  }

  function termList(m, keys) {
    return h("ul", { class: "term-list" }, keys.map((key) => {
      const item = m.items.get(key);
      return h("li", {}, h("a", { href: "#taxo/" + m.kind + "/" + key, class: item.retired ? "retired" : "" }, item.label), item.count != null ? h("span", { class: "count" }, item.count) : null);
    }));
  }

  const block = (title, ...body) => (body.flat().some(Boolean) ? h("section", { class: "sheet-block" }, h("h3", {}, title), body) : null);

  function trilingual(labels, definitions, notes) {
    return h("div", { class: "tri" }, langsFirst().map((lang) =>
      h("div", { class: "tri-item" + (lang === S.lang ? " main" : ""), lang },
        h("p", { class: "tri-lang" }, LANG_NAME[lang]),
        h("p", { class: "tri-label" }, (labels && labels[lang]) || "–"),
        definitions && definitions[lang] ? h("p", { class: "tri-text" }, definitions[lang]) : null,
        notes && notes[lang] ? h("p", { class: "tri-note" }, h("strong", {}, t("scopeNote") + " : "), notes[lang]) : null)));
  }

  function sheet(m) {
    const key = S.taxo.node && m.items.has(S.taxo.node) ? S.taxo.node : ROOT;
    const item = m.items.get(key);
    const el = $("sheet");
    el.className = "sheet" + (item.axis ? " axis-" + item.axis : "");
    el.scrollTop = 0;
    if (item.type === "root") return el.replaceChildren(...rootSheet(m).filter(Boolean));
    if (item.type === "axis") return el.replaceChildren(...axisSheet(m, item).filter(Boolean));
    el.replaceChildren(...(m.kind === "run" ? runSheet(m, item) : refSheet(m, item)).filter(Boolean));
  }

  function rootSheet(m) {
    const data = m.tree.data;
    const lines = m.kind === "ref"
      ? [h("p", { class: "sheet-kicker" }, t("srcRef")),
         h("h2", {}, (data.title && data.title[S.lang]) || t("root")),
         h("p", { class: "sheet-meta" }, t("versionLine")(data.version, new Date(data.modified).toLocaleDateString(App.locale(), { dateStyle: "long" }))),
         h("p", { class: "sheet-text" }, t("srcRefHint") + ".")]
      : [h("p", { class: "sheet-kicker" }, t("srcRun")),
         h("h2", {}, "Run " + data.run_id),
         h("p", { class: "sheet-meta" }, App.fmtDate(data.taxonomy_updated_at)),
         h("p", { class: "sheet-text" }, t("srcRunHint") + ". " + t("onlyFrench"))];
    return [...lines,
      h("ul", { class: "axis-list" }, m.tree.axes.map((axis) =>
        h("li", { class: "axis-" + axis.id }, h("a", { href: "#taxo/" + m.kind + "/" + axisKey(axis.id) }, h("span", { class: "swatch" }), App.axisLabel(axis)), h("span", { class: "count" }, t("nodes")((axis.nodes || []).length))))),
      h("p", { class: "sheet-hint" }, t("pickNode"))];
  }

  function axisSheet(m, item) {
    const axis = item.data;
    return [
      h("p", { class: "sheet-kicker" }, h("span", { class: "swatch" }), t("axis")),
      h("h2", {}, item.label),
      h("p", { class: "sheet-meta" }, h("code", {}, axis.id), " ", t("nodes")((axis.nodes || []).length)),
      m.kind === "ref" ? block(t("definition"), trilingual(axis.labels, axis.definition)) : null,
      block(t("children"), termList(m, item.kids)),
    ];
  }

  function refSheet(m, item) {
    const node = item.data;
    const legend = (m.tree.data.status_legend || {})[node.status];
    const alt = node.alt_labels || {};
    const history = S.history.filter((entry) => entry.id === node.id);
    const twins = (S.runOfRef && S.runOfRef.get(node.id)) || [];
    return [
      h("p", { class: "sheet-kicker" }, h("span", { class: "swatch" }), App.axisLabel(m.tree.axes.find((a) => a.id === node.axis))),
      h("h2", {}, item.label),
      h("p", { class: "sheet-meta" }, h("code", {}, node.id), h("span", { class: "status status-" + node.status, title: legend ? legend[S.lang] : "" }, node.status)),
      crumbs(m, item.key),
      legend ? h("p", { class: "sheet-status" }, legend[S.lang]) : null,
      block(t("definition"), trilingual(node.labels, node.definition, node.scope_note)),
      block(t("altLabels"), Object.keys(alt).length ? h("ul", { class: "alt" }, langsFirst().filter((l) => (alt[l] || []).length).map((l) => h("li", {}, h("span", { class: "alt-lang" }, l.toUpperCase()), alt[l].join(", ")))) : null),
      block(t("replacedBy"), (node.replaced_by || []).length ? termList(m, node.replaced_by) : null),
      block(t("children"), item.kids.length ? termList(m, item.kids) : null),
      block(t("inRun"), twins.map((id) => {
        const twin = S.run.nodes.get(id);
        return h("div", { class: "bridge" }, h("a", { href: "#taxo/run/" + id }, twin.name),
          h("button", { type: "button", class: "btn small", onclick: () => App.showDocsFor(id) }, t("seeDocs")(twin.documents_below)));
      })),
      block(t("sources"), (node.sources || []).length ? h("ul", { class: "links" }, node.sources.map((url) => h("li", {}, h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, url.replace(/^https?:\/\//, ""))))) : null),
      block(t("history"), history.length ? h("ol", { class: "history" }, history.map((entry) =>
        h("li", {}, h("p", { class: "history-head" }, h("span", { class: "history-version" }, entry.version), " ", entry.change, " ", h("time", {}, entry.date)), h("p", {}, entry.reason)))) : null),
    ];
  }

  function runSheet(m, item) {
    const node = item.data;
    const alt = Object.values(node.alt_labels || {}).flat();
    const narrower = Object.values(node.narrower || {}).flat();
    const ref = S.refOfRun && S.refOfRun.get(node.id);
    const docs = S.run.data.documents.filter((d) => d.nodes.includes(node.id)).slice(0, 6);
    return [
      h("p", { class: "sheet-kicker" }, h("span", { class: "swatch" }), App.axisLabel(m.tree.axes.find((a) => a.id === node.axis))),
      h("h2", {}, item.label),
      h("p", { class: "sheet-meta" }, h("code", {}, node.id)),
      crumbs(m, item.key),
      h("div", { class: "docs-call" },
        h("p", {}, t("docsHere")(node.documents, node.documents_below)),
        node.documents_below ? h("button", { type: "button", class: "btn primary", onclick: () => App.showDocsFor(node.id) }, t("seeDocs")(node.documents_below)) : null),
      block(t("origin"), h("p", { class: "sheet-text" }, t("originText")[node.origin] || node.origin)),
      block(t("altLabels"), alt.length ? h("p", { class: "words" }, alt.map((w) => h("span", { class: "word" }, w))) : null),
      block(t("narrower"), narrower.length ? h("p", { class: "words" }, narrower.map((w) => h("span", { class: "word" }, w))) : null),
      block(t("children"), item.kids.length ? termList(m, item.kids) : null),
      block(t("inRef"), ref ? h("div", { class: "bridge" }, h("a", { href: "#taxo/ref/" + ref }, App.refLabel(S.ref.nodes.get(ref))), h("code", {}, ref)) : null),
      block(t("tabDocs"), docs.length ? h("ul", { class: "links" }, docs.map((d) => h("li", {}, h("a", { href: "#docs/" + d.id }, d.title)))) : null),
      h("p", { class: "sheet-hint" }, t("onlyFrench")),
    ];
  }

  /* ---------- entry point ---------- */

  let wired = false;
  App.renderTaxo = function () {
    if (!S.ref && !S.run) return;
    if (!S.ref) S.taxo.source = "run";
    const m = model();
    if (!wired) { wire(); wired = true; }
    const fresh = G.drawn !== m.kind + "|" + S.lang;
    if (fresh) {
      $("graph-nodes").replaceChildren();
      $("graph-links").replaceChildren();
      G.els.clear(); G.links.clear();
      if (G.drawn == null || G.drawn.split("|")[0] !== m.kind) G.pos = new Map();
      G.drawn = m.kind + "|" + S.lang;
    }
    if (S.taxo.node && !m.items.has(S.taxo.node)) S.taxo.node = null;
    if (S.taxo.node) reveal(m, S.taxo.node);
    $("graph-svg").setAttribute("aria-label", t("tabTaxo"));
    $("graph-help").textContent = t("graphHelp");
    $("graph-zoom").replaceChildren(
      h("button", { type: "button", title: t("zoomIn"), "aria-label": t("zoomIn"), onclick: () => { const b = $("graph").getBoundingClientRect(); zoomAt(b.width / 2, b.height / 2, 1.25); } }, "+"),
      h("button", { type: "button", title: t("zoomOut"), "aria-label": t("zoomOut"), onclick: () => { const b = $("graph").getBoundingClientRect(); zoomAt(b.width / 2, b.height / 2, 0.8); } }, "−"),
      h("button", { type: "button", class: "wide", onclick: () => fit(true) }, t("fit")),
      h("button", { type: "button", class: "wide", onclick: () => { G.open[m.kind] = new Set([...m.items.values()].filter((item) => item.kids.length).map((item) => item.key)); G.recenter = false; App.renderTaxo(); fit(true); } }, t("expandAll")),
      h("button", { type: "button", class: "wide", onclick: () => { G.open[m.kind] = null; G.recenter = false; App.renderTaxo(); fit(true); } }, t("collapseAll")));
    bar(m);
    const first = G.pos.size === 0;
    draw(m, !first && !fresh);
    if (G.recenter && S.taxo.node) { if (first) G.view.k = 1; centre(S.taxo.node, !first); }
    else if (first || G.recenter) fit(!first);
    G.recenter = true;
    sheet(m);
  };
})();
