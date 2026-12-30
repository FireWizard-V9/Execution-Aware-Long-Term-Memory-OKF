// Run & watch: start a task, then follow the agent graph and its execution trace live.
import { api } from "./api.js";
import { clear, empty, h } from "./dom.js";
import { eventRow, stageOutput } from "./events.js";

const STAGE_INFO = {
  recall: { icon: "🔎", title: "Recall", who: "Retriever · searches the OKF bundle by entity + keyword, own scopes only" },
  plan: { icon: "🧭", title: "Plan", who: "Planner LLM · cites the memory IDs it follows" },
  engineer: { icon: "🛠️", title: "Engineer", who: "Data-eng agent LLM · SQL, load, revenue check, dashboard tools" },
  review: { icon: "✅", title: "Review", who: "Independent checkers · process:* and genie/<space>" },
  curate: { icon: "🗂️", title: "Curate", who: "Extractor LLM proposes · consolidator rules decide · OKF write" },
};

export class RunView {
  constructor(root, ctx) {
    this.root = root;
    this.ctx = ctx;
    this.job = null;
    this.runIndex = null;
    this.stage = "recall";
    this.rendered = { runId: null, count: 0, outputKey: "" };
    this.scenarios = h("div", { class: "grid2" });
    this.chips = h("div", { class: "runchips" });
    this.flow = h("div", { class: "flow" });
    this.timeline = h("div", { class: "timeline" });
    this.output = h("div", {});
    this.title = h("h2", {}, "Agent flow");
    this.caption = h("p", { class: "sub" }, "Start a run to watch each stage light up as the agents work.");
    root.append(
      h("div", { class: "card" },
        h("h2", {}, "Tasks"),
        h("p", { class: "sub" },
          "Both tasks run on a fresh database each time; only the memory bundle carries over. Each runbook says "
          + "“load with method 'insert'”: outdated advice that memory should override."),
        this.scenarios),
      h("div", { class: "card" }, this.title, this.caption, this.chips, this.flow,
        h("div", { class: "split" },
          h("div", { class: "card" }, h("h3", {}, "Execution trace (Layer 1: captured as it happens)"), this.timeline),
          h("div", { class: "card" }, h("h3", {}, "Stage output"), this.output))),
    );
    this.renderScenarios();
    this.renderFlow({});
    clear(this.timeline, empty("No run selected."));
  }

  renderScenarios() {
    const start = (key, memory) => () => this.ctx.startJob(() => api.startRun(key, memory));
    clear(this.scenarios, this.ctx.overview.scenarios.map((s) =>
      h("div", { class: "card scenario" },
        h("h3", {}, s.title),
        h("div", { class: "small muted" }, h("span", { class: "chip" }, s.project), " reads ", h("span", { class: "chip" }, s.agent_scope)),
        h("pre", {}, s.text),
        h("div", { class: "small muted" }, "Checks: ", s.checks.map((c) =>
          h("span", { class: "chip" }, c === "genie" && !this.ctx.overview.genie_verifier_enabled ? "genie (off)" : c))),
        h("div", { class: "row", style: "margin-top:10px" },
          h("button", { class: "btn navy", onclick: start(s.key, true) }, "Run with memory"),
          h("button", { class: "btn", onclick: start(s.key, false) }, "Run baseline (no memory)")),
      )));
  }

  renderFlow(stages) {
    clear(this.flow, this.ctx.overview.stages.map((name) => {
      const info = STAGE_INFO[name];
      const state = stages[name] || "pending";
      return h("div", {
        class: `stage ${state} ${this.stage === name ? "selected" : ""}`,
        onclick: () => { this.stage = name; this.rendered.outputKey = ""; this.renderJob(this.job); },
      },
      h("div", { class: "icon" }, info.icon), h("h4", {}, info.title), h("div", { class: "who" }, info.who),
      h("div", { class: "state" }, state));
    }));
  }

  renderJob(job) {
    if (!job) return;
    const switched = this.job?.id !== job.id;
    this.job = job;
    if (switched) this.runIndex = null;
    const autoFollow = this.runIndex === null;
    const index = autoFollow ? job.runs.length - 1 : this.runIndex;
    const run = job.runs[index];
    this.title.textContent = `Agent flow · ${job.label}`;
    this.caption.textContent = job.status === "running" ? "Live: updates every second." : `Job ${job.status}.`;
    clear(this.chips, job.runs.map((r, i) =>
      h("button", { class: `runchip ${i === index ? "active" : ""}`, onclick: () => { this.runIndex = i; this.renderJob(this.job); } },
        `${i + 1}. ${r.scenario} · ${r.use_memory ? "memory" : "baseline"}`, h("span", { class: "st" }, r.status))));
    if (!run) return;
    if (autoFollow && run.status === "running") {
      const active = Object.entries(run.stages).find(([, s]) => s === "running");
      if (active) this.stage = active[0];
    }
    this.renderFlow(run.stages);
    this.renderTimeline(run);
    const key = `${run.run_id}:${this.stage}:${JSON.stringify(run.outputs[this.stage] || "").length}`;
    if (key !== this.rendered.outputKey) {
      this.rendered.outputKey = key;
      clear(this.output, h("p", { class: "small muted" }, `${STAGE_INFO[this.stage].title} · run ${run.run_id}`),
        stageOutput(this.stage, run.outputs[this.stage], this.ctx));
    }
  }

  renderTimeline(run) {
    if (this.rendered.runId !== run.run_id) {
      this.rendered = { runId: run.run_id, count: 0, outputKey: "" };
      clear(this.timeline);
    }
    const fresh = run.events.slice(this.rendered.count);
    if (!fresh.length) return;
    const atBottom = this.timeline.scrollTop + this.timeline.clientHeight >= this.timeline.scrollHeight - 30;
    fresh.forEach((e) => this.timeline.append(eventRow(e, this.rendered.count > 0)));
    this.rendered.count = run.events.length;
    if (atBottom) this.timeline.scrollTop = this.timeline.scrollHeight;
  }
}
