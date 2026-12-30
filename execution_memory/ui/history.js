// Run history: every saved run, with the memory it was given, its plan, trace, checks and what it wrote.
import { api } from "./api.js";
import { clear, empty, fmtTime, h, md, toast } from "./dom.js";
import { checksList, eventRow, idList } from "./events.js";

export class HistoryView {
  constructor(root, ctx) {
    this.root = root;
    this.ctx = ctx;
    this.list = h("div", {});
    this.detail = h("div", {});
    root.append(
      h("div", { class: "card" },
        h("div", { class: "row" }, h("h2", {}, "Run history"), h("span", { class: "spacer" }),
          h("button", { class: "btn", onclick: () => this.reset() }, "Clear memory and history")),
        h("p", { class: "sub" }, "Each run is saved as JSON under RUNS_DIR. Memory runs also store their trace in the bundle."),
        this.list),
      this.detail);
  }

  async refresh() {
    const runs = await api.runs().catch((e) => { toast(e.message, "error"); return []; });
    if (!runs.length) { clear(this.list, empty("No runs yet.")); return; }
    clear(this.list, h("table", { class: "grid" },
      h("thead", {}, h("tr", {}, ["When", "Run", "Task", "Mode", "Recalled", "Tools", "Failures", "Decisions", "Checks", "Written", "Credited"]
        .map((t) => h("th", {}, t)))),
      h("tbody", {}, runs.slice().reverse().map((r) =>
        h("tr", { class: "click", onclick: () => this.openRun(r.run_id) },
          h("td", {}, fmtTime(r.started_at)), h("td", { class: "mono" }, r.run_id), h("td", {}, r.title),
          h("td", {}, r.mode), h("td", { class: "num" }, r.recalled), h("td", { class: "num" }, r.tool_calls),
          h("td", { class: `num ${r.failures ? "bad" : "good"}` }, r.failures), h("td", { class: "num" }, r.decisions),
          h("td", { class: "num" }, `${r.checks_passed}/${r.checks_total}`), h("td", { class: "num" }, r.written),
          h("td", { class: "num" }, r.credited))))));
  }

  async openRun(id) {
    let r;
    try {
      r = await api.run(id);
    } catch (error) {
      toast(error.message, "error");
      return;
    }
    clear(this.detail, h("div", { class: "card" },
      h("h2", {}, `${r.title} · ${r.mode} · ${r.run_id}`),
      h("p", { class: "sub" }, `${fmtTime(r.started_at)} → ${fmtTime(r.finished_at)} · project ${r.project}`),
      h("div", { class: "grid3" },
        h("div", {}, h("h3", {}, "Memory given"), idList(r.recalled, this.ctx, r.mode === "baseline" ? "memory switched off" : "nothing recalled")),
        h("div", {}, h("h3", {}, "Independent checks"), checksList(r.checks)),
        h("div", {},
          h("h3", {}, "Memory produced"),
          r.episode ? idList([r.episode, ...r.written], this.ctx) : h("p", { class: "muted small" }, "baseline: nothing written"),
          r.credited.length ? [h("h3", { style: "margin-top:10px" }, "Strategies credited"), idList(r.credited, this.ctx)] : null)),
      h("div", { class: "split" },
        h("div", { class: "card" }, h("h3", {}, `Trace (${r.events.length} steps)`), h("div", { class: "timeline" }, r.events.map((e) => eventRow(e)))),
        h("div", { class: "card" },
          h("h3", {}, "Plan"), md(r.plan),
          h("h3", { style: "margin-top:12px" }, "Engineer's summary"), md(r.summary),
          r.rejected.length ? [h("h3", { style: "margin-top:12px" }, "Rejected candidates"),
            h("ul", { class: "small" }, r.rejected.map(([t, why]) => h("li", {}, `“${t}”: ${why}`)))] : null)),
    ));
    this.detail.scrollIntoView({ behavior: "smooth" });
  }

  async reset() {
    if (!confirm("Delete the whole memory bundle, run history and sandbox database?")) return;
    try {
      await api.reset();
      toast("Memory and history cleared.", "success");
      clear(this.detail);
      this.ctx.refreshAll();
    } catch (error) {
      toast(error.message, "error");
    }
  }
}
