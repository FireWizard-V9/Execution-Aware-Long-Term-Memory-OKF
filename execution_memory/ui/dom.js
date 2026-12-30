// Small DOM helpers shared by every view.
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === false || value === null || value === undefined) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "html") el.innerHTML = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

export function clear(el, ...children) {
  el.replaceChildren(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

export const esc = (text) =>
  String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const TIER_LABEL = { "human-reviewed": "human-reviewed", "machine-confirmed": "machine-confirmed", unverified: "unverified" };

export const tierBadge = (tier) => h("span", { class: `badge tier-${tier}` }, TIER_LABEL[tier] || tier);
export const statusBadge = (status) => h("span", { class: `badge status-${status}` }, status);
export const kindBadge = (kind) => h("span", { class: `badge kind-${kind}` }, kind);

export function actorChip(actor) {
  const type = actor.startsWith("human:") ? "human" : actor.startsWith("process:") ? "process"
    : actor.startsWith("genie/") ? "genie" : "agent";
  const icon = { human: "👤", process: "⚙️", genie: "🧞", agent: "🤖" }[type];
  return h("span", { class: `actor actor-${type}`, title: type }, `${icon} ${actor}`);
}

export const fmtTime = (iso) => (iso ? new Date(iso).toLocaleString() : "—");

// Renders the light markdown that model replies use: headings, lists, tables, bold, inline code, fences.
export function md(text) {
  const root = h("div", { class: "md" });
  const lines = String(text || "").split("\n");
  let list = null;
  let fence = null;
  let table = null;
  const inline = (s) =>
    esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  const row = (cells, tag) => h("tr", {}, ...cells.map((c) => h(tag, { html: inline(c) })));
  for (const raw of lines) {
    if (raw.trim().startsWith("```")) {
      if (fence) { root.append(h("pre", { class: "code" }, fence.join("\n"))); fence = null; }
      else { fence = []; list = null; }
      continue;
    }
    if (fence) { fence.push(raw); continue; }
    const line = raw.trimEnd();
    if (/^\s*\|.*\|\s*$/.test(line)) {
      const cells = line.trim().slice(1, -1).split("|").map((c) => c.trim());
      if (cells.every((c) => /^:?-{2,}:?$/.test(c))) continue;
      if (!table) {
        table = h("tbody");
        root.append(h("div", { class: "md-table" }, h("table", {}, h("thead", {}, row(cells, "th")), table)));
      } else table.append(row(cells, "td"));
      list = null;
      continue;
    }
    table = null;
    const item = line.match(/^\s*(?:[-*]|(\d+)[.)])\s+(.*)$/);
    if (item) {
      if (!list) { list = h(item[1] ? "ol" : "ul"); root.append(list); }
      list.append(h("li", { html: inline(item[2]), value: item[1] || null }));
      continue;
    }
    if (!line.trim()) continue;
    // Indented lines continue the previous list item instead of ending the list.
    if (list && /^\s+\S/.test(raw)) {
      list.lastElementChild.insertAdjacentHTML("beforeend", `<br>${inline(line.trim())}`);
      continue;
    }
    list = null;
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    root.append(heading ? h("h4", { html: inline(heading[2]) }) : h("p", { html: inline(line) }));
  }
  if (fence) root.append(h("pre", { class: "code" }, fence.join("\n")));
  return root;
}

// Highlights an OKF file: YAML frontmatter keys, headings and step anchors.
export function okfSource(markdown, focusStep) {
  const pre = h("pre", { class: "okf-source" });
  let inFront = false;
  let fences = 0;
  markdown.split("\n").forEach((line, i) => {
    let cls = "";
    if (line === "---" && fences < 2) { fences += 1; inFront = fences === 1; cls = "y-rule"; }
    else if (inFront && /^\s*-?\s*[a-z_]+:/.test(line)) cls = "y-key";
    else if (line.startsWith("## step-")) cls = "y-step";
    else if (line.startsWith("#")) cls = "y-head";
    const span = h("span", { class: `line ${cls}`, "data-line": i + 1 });
    if (cls === "y-key") {
      const m = line.match(/^(\s*-?\s*)([a-z_]+:)(.*)$/);
      span.append(m[1], h("b", {}, m[2]), m[3]);
    } else span.append(line);
    if (cls === "y-step") span.id = `src-${line.slice(3)}`;
    if (focusStep && line === `## step-${focusStep}`) span.classList.add("focus");
    pre.append(span, "\n");
  });
  return pre;
}

export function toast(message, kind = "info") {
  const el = h("div", { class: `toast toast-${kind}` }, message);
  document.getElementById("toasts").append(el);
  setTimeout(() => el.classList.add("gone"), 4200);
  setTimeout(() => el.remove(), 4800);
}

export function empty(message, action) {
  return h("div", { class: "empty" }, h("p", {}, message), action || null);
}
