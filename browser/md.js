/* A small Markdown renderer for summaries and scraped content.
   Everything is escaped first: the text comes from web pages and from a model,
   so no HTML of the source ever reaches the page. Images are left out. */
(function () {
  "use strict";

  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  function safeUrl(url, base) {
    try {
      const u = new URL(url.trim(), base || undefined);
      return /^(https?:|mailto:)$/.test(u.protocol) ? u.href : null;
    } catch (e) {
      return null;
    }
  }

  function inline(text, base) {
    const keep = [];
    const stash = (html) => { keep.push(html); return "\u0000" + (keep.length - 1) + "\u0000"; };
    // Code spans first, so nothing inside them is read as markup.
    text = text.replace(/`([^`\n]+)`/g, (m, code) => stash("<code>" + esc(code) + "</code>"));
    // Images: drop, keep nothing but a non-empty alt text.
    text = text.replace(/!\[([^\]]*)\]\([^)]*\)/g, (m, alt) => alt);
    text = text.replace(/\[([^\]]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g, (m, label, url) => {
      const href = url.startsWith("#") ? null : safeUrl(url, base);
      const inner = inline(label, base);
      return stash(href ? '<a href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">' + inner + "</a>" : inner);
    });
    text = text.replace(/<((?:https?:\/\/|mailto:)[^>\s]+)>/g, (m, url) => {
      const href = safeUrl(url);
      return href ? stash('<a href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">' + esc(url) + "</a>") : m;
    });
    text = esc(text);
    text = text.replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
    text = text.replace(/(^|[^\w*])\*([^*\n]+?)\*(?!\w)/g, "$1<em>$2</em>");
    text = text.replace(/(^|[^\w_])_([^_\n]+?)_(?!\w)/g, "$1<em>$2</em>");
    return text.replace(/\u0000(\d+)\u0000/g, (m, i) => keep[+i]);
  }

  const isRule = (line) => /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/.test(line);
  const cells = (line) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split(/(?<!\\)\|/).map((c) => c.trim());

  function render(source, base) {
    const lines = source.replace(/\r\n?/g, "\n").split("\n");
    const out = [];
    let i = 0;
    let para = [];
    const flush = () => {
      if (para.length) out.push("<p>" + inline(para.join(" "), base) + "</p>");
      para = [];
    };

    while (i < lines.length) {
      const line = lines[i];
      if (!line.trim()) { flush(); i++; continue; }

      const fence = line.match(/^\s*(```|~~~)/);
      if (fence) {
        flush();
        const body = [];
        i++;
        while (i < lines.length && !lines[i].trim().startsWith(fence[1])) body.push(lines[i++]);
        i++;
        out.push("<pre><code>" + esc(body.join("\n")) + "</code></pre>");
        continue;
      }

      const heading = line.match(/^(#{1,6})\s+(.*?)\s*#*\s*$/);
      if (heading) {
        flush();
        const level = Math.min(heading[1].length + 1, 6);
        out.push("<h" + level + ">" + inline(heading[2], base) + "</h" + level + ">");
        i++;
        continue;
      }

      if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { flush(); out.push("<hr>"); i++; continue; }

      if (line.includes("|") && i + 1 < lines.length && isRule(lines[i + 1]) && lines[i + 1].includes("-")) {
        flush();
        const head = cells(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes("|") && lines[i].trim()) rows.push(cells(lines[i++]));
        out.push(
          '<div class="md-table"><table><thead><tr>' +
            head.map((c) => "<th>" + inline(c, base) + "</th>").join("") +
            "</tr></thead><tbody>" +
            rows.map((r) => "<tr>" + r.map((c) => "<td>" + inline(c, base) + "</td>").join("") + "</tr>").join("") +
            "</tbody></table></div>"
        );
        continue;
      }

      if (/^\s*>/.test(line)) {
        flush();
        const body = [];
        while (i < lines.length && /^\s*>/.test(lines[i])) body.push(lines[i++].replace(/^\s*>\s?/, ""));
        out.push("<blockquote>" + render(body.join("\n"), base) + "</blockquote>");
        continue;
      }

      const item = line.match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
      if (item) {
        flush();
        i = list(lines, i, out, base);
        continue;
      }

      para.push(line.trim());
      i++;
    }
    flush();
    return out.join("\n");
  }

  // Nested lists: an item belongs to the innermost list whose indent it reaches.
  function list(lines, start, out, base) {
    const stack = [];
    let i = start;
    const close = (indent) => {
      while (stack.length && stack[stack.length - 1].indent > indent) {
        out.push("</li></" + stack.pop().tag + ">");
      }
    };
    while (i < lines.length) {
      const m = lines[i].match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
      if (!m) {
        // A continuation line of the current item, or the end of the list.
        if (lines[i].trim() && /^\s{2,}/.test(lines[i]) && stack.length) {
          out.push(" " + inline(lines[i].trim(), base));
          i++;
          continue;
        }
        if (!lines[i].trim() && i + 1 < lines.length && /^(\s*)([-*+]|\d+[.)])\s+/.test(lines[i + 1])) { i++; continue; }
        break;
      }
      const indent = m[1].replace(/\t/g, "    ").length;
      const tag = /\d/.test(m[2]) ? "ol" : "ul";
      close(indent);
      const top = stack[stack.length - 1];
      if (!top || top.indent < indent) {
        out.push("<" + tag + "><li>");
        stack.push({ indent, tag });
      } else {
        out.push("</li><li>");
      }
      out.push(inline(m[3], base));
      i++;
    }
    close(-1);
    return i;
  }

  window.renderMarkdown = render;
})();
