// Proof page: every claim evaluated against the real bundle and runs, plus with/without comparisons.
import { api } from "./api.js";
import { clear, empty, fmtTime, h, toast } from "./dom.js";

const SEQUENCE_NOTES = [
  ["Revenue dashboard · memory on", "Cold start: the bundle is empty, so the agent hits the real failures and memory is earned."],
  ["Revenue dashboard · memory on", "Warm run: same task, memory recalled. Failures should disappear; strategies gain evidence."],
  ["Catalog dashboard · baseline", "A new project with memory switched off: the control group."],
  ["Catalog dashboard · memory on", "Same new project with memory: only agent-scope strategies carry over."],
];

export class ProofView {
  constructor(root, ctx) {
    this.root = root;
    this.ctx = ctx;
    this.reset = true;
    this.body = h("div", { class: "stack" });
    root.append(this.hero(), this.body);
  }

  hero() {
    const checkbox = h("input", { type: "checkbox", checked: true, onchange: (e) => (this.reset = e.target.checked) });
    return h("div", { class: "card hero" },
      h("div", {},
        h("h2", {}, "Is execution memory worth it for an AI agent?"),
        h("p", { class: "sub" },
          "A real LLM agent team builds two dashboards on a warehouse with real limits. It fails, decides, recovers, "
          + "and its experience is turned into OKF memory that independent checkers verify. The claims below are "
          + "recomputed from the files and runs on disk, never hardcoded."),
        h("div", { class: "row" },
          h("button", { class: "btn primary", onclick: () => this.ctx.startJob(() => api.startProof(this.reset)) },
            "▶ Run the full proof (4 runs)"),
          h("label", {}, checkbox, " start from empty memory"),
        ),
        h("p", { class: "small", style: "opacity:.75;margin-top:10px" },
          "About 1 minute per run. Watch it live in “Run & watch”."),
      ),
      h("div", { class: "sequence" },
        SEQUENCE_NOTES.map(([title, note], i) =>
          h("div", { class: "seq-step" }, h("span", { class: "n" }, i + 1), h("div", {}, h("b", {}, title), h("small", {}, note)))),
      ),
    );
  }

  async refresh() {
    let data;
    try {
      data = await api.claims();
    } catch (error) {
      toast(error.message, "error");
      return;
    }
    const counts = { proven: 0, mixed: 0, "not-yet": 0, failed: 0 };
    data.claims.forEach((c) => (counts[c.status] += 1));
    clear(this.body,
      h("div", { class: "score" },
        h("div", { class: "tile proven" }, h("b", {}, counts.proven), "claims proven"),
        h("div", { class: "tile mixed" }, h("b", {}, counts.mixed), "mixed evidence"),
        h("div", { class: "tile not-yet" }, h("b", {}, counts["not-yet"]), "need more runs"),
        h("div", { class: "tile failed" }, h("b", {}, counts.failed), "contradicted by data"),
      ),
      this.comparison(data.runs),
      h("div", { class: "card" },
        h("h2", {}, "Claims and their evidence"),
        h("p", { class: "sub" },
          "Each verdict is derived from the OKF files and saved run reports by demo/claims.py. A claim is proven "
          + "only when it holds without contradiction; one good run among bad ones is “mixed”. LLM runs vary, so "
          + "more runs of each task make the averages stronger."),
        h("div", { class: "claims" }, data.claims.map((c) => this.claim(c))),
      ),
      this.runsTable(data.runs),
    );
  }

  claim(c) {
    const label = { proven: "proven", mixed: "mixed", "not-yet": "not yet", failed: "failed" }[c.status];
    return h("div", { class: `card claim ${c.status}` },
      h("header", {}, h("h3", {}, c.title), h("span", { class: `verdict ${c.status}` }, label)),
      h("p", {}, c.statement),
      h("div", { class: "how" }, h("b", {}, "How it is checked: "), c.how),
      h("ul", {}, c.evidence.map((line) => h("li", {}, line))),
    );
  }

  comparison(runs) {
    if (!runs.length) {
      return h("div", { class: "card" }, empty("No runs yet. Start the full proof above to generate evidence."));
    }
    const byScenario = {};
    for (const r of runs) {
      const group = (byScenario[r.scenario] ||= { title: r.title, without: [], with: [] });
      (r.used_memory ? group.with : group.without).push(r);
    }
    const avg = (list, key) => (list.length ? list.reduce((s, r) => s + r[key], 0) / list.length : null);
    const metric = (label, without, withMem) => {
      const top = Math.max(without ?? 0, withMem ?? 0, 1);
      const bar = (value, cls) => h("div", { class: "bar" }, h("span", { class: cls, style: `width:${((value ?? 0) / top) * 100}%` }));
      const fmt = (v) => (v === null ? "—" : v.toFixed(1));
      return h("div", { class: "metric" },
        h("div", { class: "label" }, h("span", {}, label), h("span", {}, `${fmt(without)} → `, h("b", {}, fmt(withMem)))),
        bar(without, "without"), bar(withMem, "with"));
    };
    return h("div", { class: "card" },
      h("h2", {}, "Same task, same model: without memory vs with memory"),
      h("p", { class: "sub" }, "Grey = runs without memory (baseline or empty bundle). Green = runs that recalled memory."),
      h("div", { class: "compare" },
        Object.entries(byScenario).map(([key, g]) =>
          h("div", { class: "card" },
            h("h3", {}, g.title),
            h("p", { class: "small muted" }, `${g.without.length} run(s) without · ${g.with.length} with memory · ${key}`),
            metric("Failures per run", avg(g.without, "failures"), avg(g.with, "failures")),
            metric("Tool calls per run", avg(g.without, "tool_calls"), avg(g.with, "tool_calls")),
            metric("Checks passed", avg(g.without, "checks_passed"), avg(g.with, "checks_passed")),
          )),
      ),
    );
  }

  runsTable(runs) {
    if (!runs.length) return null;
    return h("div", { class: "card" },
      h("h2", {}, "Runs behind the evidence"),
      h("table", { class: "grid" },
        h("thead", {}, h("tr", {}, ["When", "Task", "Mode", "Recalled", "Tool calls", "Failures", "Checks", "Memory written"]
          .map((t) => h("th", {}, t)))),
        h("tbody", {}, runs.slice().reverse().map((r) =>
          h("tr", { class: "click", onclick: () => this.ctx.openRun(r.run_id) },
            h("td", {}, fmtTime(r.started_at)),
            h("td", {}, r.title),
            h("td", {}, r.mode === "baseline" ? "baseline" : r.used_memory ? "with memory" : "memory (empty)"),
            h("td", { class: "num" }, r.recalled),
            h("td", { class: "num" }, r.tool_calls),
            h("td", { class: `num ${r.failures ? "bad" : "good"}` }, r.failures),
            h("td", { class: "num" }, `${r.checks_passed}/${r.checks_total}`),
            h("td", { class: "num" }, r.written),
          ))),
      ),
    );
  }
}
