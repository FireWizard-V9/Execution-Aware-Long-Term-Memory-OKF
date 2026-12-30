// Memory bundle: browse scopes and type folders, read concepts and traces, review or edit a memory.
import { api } from "./api.js";
import { actorChip, clear, empty, fmtTime, h, kindBadge, okfSource, statusBadge, tierBadge, toast } from "./dom.js";

const HINTS = ["analytics-db.orders", "projects/*/decisions/*", "agents/*/strategies/*", "copy", "timezone", "cache"];
const TIERS = ["unverified", "machine-confirmed", "human-reviewed"];

export class BundleView {
  constructor(root, ctx) {
    this.root = root;
    this.ctx = ctx;
    this.activeId = null;
    this.query = h("input", { type: "text", placeholder: "ID, entity, glob or keyword", onkeydown: (e) => e.key === "Enter" && this.search() });
    this.results = h("div", {});
    this.tree = h("div", {});
    this.viewer = h("div", { class: "card" }, empty("Pick a concept on the left, or search the bundle."));
    root.append(h("div", { class: "browser" },
      h("div", { class: "card tree" },
        h("h3", {}, "Search (exact · entity · glob · keyword)"),
        h("div", { class: "search" }, this.query, h("button", { class: "btn", onclick: () => this.search() }, "Find")),
        h("div", { class: "hints" }, "Try: ", HINTS.map((t) => h("button", { onclick: () => { this.query.value = t; this.search(); } }, t))),
        this.results, this.tree),
      this.viewer));
  }

  async refresh() {
    let data;
    try {
      data = await api.bundle();
    } catch (error) {
      toast(error.message, "error");
      return;
    }
    const fileLink = (label, path) => h("button", { class: "node", onclick: () => this.openFile(path) }, h("span", { class: "txt" }, label));
    if (!data.scopes.length) {
      clear(this.tree, h("p", { class: "muted small", style: "margin-top:14px" }, "The bundle is empty. Run a task with memory to earn some."));
      return;
    }
    clear(this.tree,
      h("div", { class: "scope" }, h("div", { class: "scope-name" }, `${data.tenant}/`), fileLink("index.md", "index.md")),
      data.scopes.map((s) => h("div", { class: "scope" },
        h("div", { class: "scope-name" }, h("span", {}, `${s.scope}/`)),
        fileLink("index.md", s.index),
        s.folders.map((f) => [
          h("div", { class: "folder" }, `${f.folder}/ (${f.concepts.length})`),
          f.concepts.map((c) => h("button", {
            class: `node ${c.id === this.activeId ? "active" : ""}`, title: `${c.title}\n${c.status} · ${c.tier}`,
            onclick: () => this.openConcept(c.id),
          }, h("span", { class: `dot ${c.tier}` }), h("span", { class: "txt" }, c.id))),
        ]))),
      data.traces.length ? h("div", { class: "scope" },
        h("div", { class: "scope-name" }, "references/traces/"),
        data.traces.map((t) => fileLink(t.split("/").pop(), t))) : null);
    if (this.activeId) this.openConcept(this.activeId, true);
  }

  async search() {
    const text = this.query.value.trim();
    if (!text) { clear(this.results); return; }
    const hits = await api.search(text).catch((e) => { toast(e.message, "error"); return []; });
    clear(this.results, h("div", { class: "folder" }, `${hits.length} match(es)`),
      hits.map((c) => h("button", { class: "node", onclick: () => this.openConcept(c.id) },
        h("span", { class: "chip" }, c.match), h("span", { class: "txt" }, c.id))));
  }

  async openConcept(id, quiet = false) {
    let c;
    try {
      c = await api.concept(id);
    } catch (error) {
      if (!quiet) toast(error.message, "error");
      return;
    }
    this.activeId = id;
    this.tree.querySelectorAll(".node").forEach((n) => n.classList.toggle("active", n.textContent.endsWith(id)));
    const rendered = h("div", {}, this.trustPanel(c), this.sections(c), this.links(c));
    const raw = h("div", { style: "display:none" }, okfSource(c.markdown));
    const sub = (label, show, hide) => h("button", { onclick: (e) => {
      show.style.display = ""; hide.style.display = "none";
      e.target.parentElement.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === e.target));
    } }, label);
    const tabs = h("div", { class: "subtabs" }, sub("Rendered", rendered, raw), sub("Raw OKF file", raw, rendered));
    tabs.firstChild.classList.add("active");
    clear(this.viewer,
      h("div", { class: "concept-head" },
        h("div", { class: "row" }, kindBadge(c.kind), statusBadge(c.status), tierBadge(c.tier)),
        h("h2", {}, c.title), h("div", { class: "id" }, c.path)),
      tabs, rendered, raw, this.actions(c));
  }

  trustPanel(c) {
    const need = this.ctx.overview.strategy_min_episodes;
    return h("div", { class: "section-card" },
      h("h4", {}, "Trust and provenance"),
      h("div", { class: "trust-meter" }, TIERS.map((t) => h("span", { class: `${t} ${t === c.tier ? "on" : ""}` }, t))),
      h("dl", { class: "kv" },
        h("dt", {}, "Authored by"), h("dd", {}, actorChip(c.generated.by), " ", h("span", { class: "muted small" }, fmtTime(c.generated.at))),
        h("dt", {}, "Verified by"), h("dd", {}, c.verified.length
          ? c.verified.map((v) => h("div", {}, actorChip(v.by), " ", h("span", { class: "muted small" }, fmtTime(v.at))))
          : h("span", { class: "muted" }, "nobody yet: stays draft until an independent check passes")),
        c.kind === "strategy" ? [h("dt", {}, "Supporting runs"),
          h("dd", {}, `${c.supporting_episodes.length} of ${need} needed to become stable`)] : null,
        h("dt", {}, "Review due"), h("dd", {}, c.stale_after ? fmtTime(c.stale_after) : "—"),
        c.entities.length ? [h("dt", {}, "Entities"), h("dd", {}, c.entities.map((e) => h("span", { class: "chip" }, e)))] : null,
        c.keywords.length ? [h("dt", {}, "Keywords"), h("dd", {}, c.keywords.map((k) => h("span", { class: "chip" }, k)))] : null,
      ));
  }

  sections(c) {
    return c.sections.map((s) => h("div", { class: `section-card ${s.name === "Remedy" ? "remedy" : ""}` },
      h("h4", {}, s.name), h("div", { class: "body" }, s.text)));
  }

  links(c) {
    const ids = (list) => list.map((id) => h("div", {}, h("button", { class: "idlink", onclick: () => this.openConcept(id) }, id)));
    return h("div", { class: "section-card" },
      h("h4", {}, "Evidence and links"),
      h("dl", { class: "kv" },
        h("dt", {}, "Sources"), h("dd", {}, c.sources.length ? c.sources.map((s) => {
          const [path, step] = s.resource.split("#step-");
          return h("div", {}, h("button", { class: "idlink", onclick: () => this.openFile(path, step) }, s.resource), " ", actorChip(s.author));
        }) : "—"),
        h("dt", {}, "Related"), h("dd", {}, c.related.length ? ids(c.related) : "—"),
        h("dt", {}, "Referenced by"), h("dd", {}, c.referenced_by.length ? ids(c.referenced_by) : "—")));
  }

  actions(c) {
    const reviewer = h("input", { type: "text", placeholder: "reviewer id, e.g. a.rao", value: "a.rao" });
    const section = h("select", {}, c.sections.map((s) => h("option", {}, s.name)));
    const text = h("textarea", {}, c.sections[0]?.text || "");
    section.addEventListener("change", () => { text.value = c.sections.find((s) => s.name === section.value)?.text || ""; });
    const act = async (call, message) => {
      try {
        await call();
        toast(message, "success");
        await this.openConcept(c.id);
        this.refresh();
        this.ctx.views.proof.refresh();
      } catch (error) {
        toast(error.message, "error");
      }
    };
    return h("div", { class: "actions grid2" },
      h("div", {},
        h("h3", {}, "Human review"),
        h("div", { class: "row" }, reviewer,
          h("button", { class: "btn navy", onclick: () => act(() => api.review(c.id, reviewer.value.trim()), "Review recorded as human:" + reviewer.value) }, "Approve")),
        h("div", { class: "note" }, "Adds a verified entry by human:<id>. The tier becomes human-reviewed, the highest trust.")),
      h("div", {},
        h("h3", {}, "Edit a section"),
        h("div", { class: "row" }, section),
        text,
        h("button", { class: "btn", style: "margin-top:6px", onclick: () => act(() => api.revise(c.id, reviewer.value.trim(), section.value, text.value), "Saved. Verification was reset, as the trust rules require.") }, "Save edit"),
        h("div", { class: "note" }, "Trust rule: changed content invalidates earlier checks, so `verified` is cleared and the memory returns to draft.")),
    );
  }

  async openFile(path, step) {
    let file;
    try {
      file = await api.file(path.replace(/^\//, ""));
    } catch (error) {
      toast(error.message, "error");
      return;
    }
    clear(this.viewer,
      h("div", { class: "concept-head" }, h("div", { class: "row" }, h("span", { class: "badge kind-episode" }, path.includes("traces") ? "trace" : "index")),
        h("h2", {}, path.split("/").pop()), h("div", { class: "id" }, path)),
      step ? h("p", { class: "note" }, `Highlighted: step ${step}, the evidence this memory cites.`) : null,
      okfSource(file.markdown, step));
    if (step) setTimeout(() => this.viewer.querySelector(".focus")?.scrollIntoView({ block: "center", behavior: "smooth" }), 50);
  }
}
