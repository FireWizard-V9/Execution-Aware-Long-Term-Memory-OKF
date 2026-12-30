// Conversation: talk to the team, and see how the supervisor forwards each message to the agents.
import { api } from "./api.js";
import { clear, empty, fmtTime, h, md, toast } from "./dom.js";
import { checksList, idList } from "./events.js";

const AGENT_ICON = { data_engineer: "🛠️", genie_agent: "🧞", memory_analyst: "🧠", recall: "🔎", supervisor: "🧭", responder: "💬" };
const AGENT_LABEL = {
  data_engineer: "Data engineer", genie_agent: "Genie agent", memory_analyst: "Memory analyst",
  recall: "Recall memory", supervisor: "Supervisor", responder: "Responder",
};
const SUGGESTIONS = [
  ["data_engineer", "Create an orders table, load the sample orders and tell me the revenue per region"],
  ["data_engineer", "Load the products and publish a dashboard of average price by category"],
  ["genie_agent", "How many current employees are in each department?"],
  ["memory_analyst", "What have we learned about bulk loading, and how much do we trust it?"],
];

export class ChatView {
  constructor(root, ctx) {
    this.ctx = ctx;
    this.sessionId = null;
    this.turns = [];
    this.selected = null;
    this.live = null;
    this.list = h("div", { class: "conv-list" });
    this.messages = h("div", { class: "messages" });
    this.input = h("textarea", { rows: 2, placeholder: "Give the team an instruction or ask a question…",
      onkeydown: (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); this.send(); } } });
    this.sendBtn = h("button", { class: "btn primary", onclick: () => this.send() }, "Send");
    this.roster = h("div", { class: "roster" });
    this.workflow = h("div", { class: "workflow" });
    root.append(h("div", { class: "chat" },
      h("div", { class: "card chat-side" },
        h("div", { class: "row" }, h("h3", {}, "Conversations"), h("span", { class: "spacer" }),
          h("button", { class: "btn", onclick: () => this.newSession() }, "+ New")),
        this.list),
      h("div", { class: "card chat-main" },
        this.messages,
        h("div", { class: "suggest" }, SUGGESTIONS.map(([agent, text]) =>
          h("button", { onclick: () => { this.input.value = text; this.input.focus(); } }, `${AGENT_ICON[agent]} ${text}`))),
        h("div", { class: "composer" }, this.input, this.sendBtn)),
      h("div", { class: "card chat-flow" },
        h("h3", {}, "How the call was forwarded"),
        h("p", { class: "sub small" }, "Every agent call of the selected turn, in order. Live while the team works."),
        this.roster, this.workflow)));
    this.renderRoster([]);
  }

  show() {
    if (!this.sessionId) this.refresh();
  }

  async refresh() {
    const sessions = await api.conversations().catch((e) => { toast(e.message, "error"); return []; });
    clear(this.list, sessions.length ? sessions.map((c) =>
      h("button", { class: `conv ${c.session_id === this.sessionId ? "active" : ""}`, onclick: () => this.open(c.session_id) },
        h("b", {}, c.title || "Untitled"), h("span", { class: "small muted" }, `${c.turns} turn(s) · ${fmtTime(c.created_at)}`)))
      : h("p", { class: "muted small" }, "No conversations yet."));
    if (!this.sessionId) {
      if (sessions.length) this.open(sessions[0].session_id);
      else this.newSession();
    }
  }

  async newSession() {
    const { session_id: id } = await api.newConversation();
    this.sessionId = id;
    this.turns = [];
    this.selected = null;
    this.renderMessages();
    this.renderWorkflow(null);
  }

  async open(id) {
    const conversation = await api.conversation(id).catch((e) => { toast(e.message, "error"); return null; });
    if (!conversation) return;
    this.sessionId = id;
    this.turns = conversation.turns;
    this.selected = this.turns.length - 1;
    this.refresh();
    this.renderMessages();
    this.renderWorkflow(this.turns[this.selected]?.steps || null);
  }

  async send() {
    const text = this.input.value.trim();
    if (!text || this.ctx.busy) {
      if (this.ctx.busy) toast("The team is busy with another job.", "error");
      return;
    }
    this.input.value = "";
    this.live = { question: text, steps: [], answer: "" };
    this.selected = null;
    this.renderMessages();
    this.renderWorkflow([]);
    await this.ctx.startJob(() => api.send(this.sessionId, text), "chat");
    this.live = null;
    await this.open(this.sessionId);
    this.refresh();
  }

  renderJob(job) {
    if (!job.turn || job.turn.session_id !== this.sessionId) return;
    this.live = { ...job.turn, runs: job.runs, status: job.status };
    this.sendBtn.disabled = job.status === "running";
    this.renderMessages();
    this.renderWorkflow(job.turn.steps, job);
  }

  renderMessages() {
    const bubbles = this.turns.flatMap((t, i) => [
      h("div", { class: "msg user" }, t.question),
      h("div", { class: `msg bot ${i === this.selected ? "selected" : ""}`, title: "Show how this answer was produced",
        onclick: () => { this.selected = i; this.renderMessages(); this.renderWorkflow(t.steps); } },
      md(t.answer), h("div", { class: "via" }, routeLine(t.steps))),
    ]);
    if (this.live) {
      bubbles.push(h("div", { class: "msg user" }, this.live.question));
      const working = this.live.steps.filter((s) => s.status === "running").map((s) => AGENT_LABEL[s.node] || s.node);
      bubbles.push(h("div", { class: "msg bot thinking" },
        this.live.answer ? md(this.live.answer) : h("span", {}, h("span", { class: "spinner" }), ` ${working.join(", ") || "Starting"} working…`)));
    }
    clear(this.messages, bubbles.length ? bubbles : empty("Ask a question or give an instruction. The supervisor decides which agent handles it."));
    this.messages.scrollTop = this.messages.scrollHeight;
  }

  renderRoster(steps) {
    const used = new Set(steps.filter((s) => s.node in AGENT_LABEL).map((s) => s.node));
    const active = steps.find((s) => s.status === "running")?.node;
    const agents = this.ctx.overview.agents.map((a) => a.name);
    const node = (name, desc) => h("div", { class: `rnode ${used.has(name) ? "used" : ""} ${active === name ? "active" : ""}`, title: desc || "" },
      `${AGENT_ICON[name] || "🤖"} ${AGENT_LABEL[name] || name}`);
    clear(this.roster,
      h("div", { class: "rrow" }, h("div", { class: "rnode used" }, "👤 You"), h("span", { class: "arrow" }, "→"), node("recall"), h("span", { class: "arrow" }, "→"), node("supervisor")),
      h("div", { class: "rfan" }, this.ctx.overview.agents.map((a) => node(a.name, a.description))),
      h("div", { class: "rrow" }, node("responder"), h("span", { class: "arrow" }, "→"), h("div", { class: "rnode used" }, "👤 You")),
      agents.includes("genie_agent") ? null : h("p", { class: "small muted" }, "Genie agent is off: set GENIE_SPACE_ID in .env."));
  }

  renderWorkflow(steps, job) {
    this.renderRoster(steps || []);
    if (!steps) { clear(this.workflow, empty("Select an answer to see its workflow.")); return; }
    clear(this.workflow, steps.length ? steps.map((s, i) => this.stepCard(s, i, job)) : h("p", { class: "muted small" }, "Waiting for the first agent…"));
  }

  stepCard(step, index, job) {
    const head = h("div", { class: "shead" },
      h("span", { class: "sn" }, index + 1), h("b", {}, `${AGENT_ICON[step.node] || "🤖"} ${AGENT_LABEL[step.node] || step.node}`),
      h("span", { class: `sstate ${step.status || "done"}` }, step.status === "running" ? "working" : "done"));
    return h("div", { class: `scard node-${step.node} ${step.status === "running" ? "running" : ""}` }, head, this.stepBody(step, job));
  }

  stepBody(s, job) {
    const ctx = this.ctx;
    if (s.node === "recall") {
      return h("div", {}, h("div", { class: "small muted" }, `${s.history_messages ?? 0} earlier message(s) given as context`),
        idList(s.recalled, ctx, "No execution memory matched this message."));
    }
    if (s.node === "supervisor") {
      if (!s.next) return h("p", { class: "muted small" }, "Deciding who should act…");
      return h("div", {},
        h("div", { class: "forward" }, "→ ", h("b", {}, AGENT_LABEL[s.next] || s.next)),
        s.task ? h("div", { class: "small" }, h("b", {}, "Task: "), s.task) : null,
        s.reason ? h("div", { class: "small muted" }, h("b", {}, "Why: "), s.reason) : null);
    }
    if (s.node === "data_engineer") {
      const live = job?.runs?.[job.runs.length - 1];
      return h("div", {},
        s.task ? h("div", { class: "small" }, h("b", {}, "Instruction: "), s.task) : null,
        live && s.status === "running" ? h("div", { class: "mini" },
          Object.entries(live.stages).map(([stage, st]) => h("span", { class: `pillstage ${st}` }, stage)),
          h("div", { class: "small muted" }, live.events.length ? `#${live.events.at(-1).step} ${live.events.at(-1).summary}` : "starting…"),
          h("button", { class: "btn small-btn", onclick: () => { ctx.switchTab("run"); ctx.views.run.renderJob(ctx.job); } }, "Watch the run live →")) : null,
        s.run_id ? h("div", { class: "small" }, h("b", {}, "Run: "),
          h("button", { class: "idlink", onclick: () => ctx.openRun(s.run_id) }, s.run_id), ` in ${s.project} · ${s.tool_calls} tool calls`) : null,
        s.recalled?.length ? [h("div", { class: "small", style: "margin-top:4px" }, h("b", {}, "Memory used:")), idList(s.recalled, ctx)] : null,
        s.failures?.length ? h("div", { class: "small bad" }, `Failures: ${s.failures.map((f) => f.slice(0, 90)).join(" · ")}`) : (s.run_id ? h("div", { class: "small good" }, "No failures") : null),
        s.checks?.length ? checksList(s.checks) : null,
        s.written?.length ? [h("div", { class: "small", style: "margin-top:4px" }, h("b", {}, "Memory written:")), idList(s.written, ctx)] : null);
    }
    if (s.node === "genie_agent") {
      return h("div", {},
        s.task ? h("div", { class: "small" }, h("b", {}, "Question to Genie: "), s.task) : null,
        s.status && s.status !== "running" && s.status !== "done" ? h("div", { class: "small muted" }, `Genie status: ${s.status}`) : null,
        s.sql ? h("pre", { class: "code" }, s.sql) : null,
        s.columns ? rowsTable(s.columns, s.rows, s.truncated) : null,
        s.output ? h("div", { class: "small" }, s.output) : null,
        s.genie_link ? h("a", { href: s.genie_link, target: "_blank", rel: "noopener", class: "small" }, "Open in Genie ↗") : null);
    }
    if (s.node === "memory_analyst") {
      return h("div", {},
        s.task ? h("div", { class: "small" }, h("b", {}, "Task: "), s.task) : null,
        (s.tool_calls || []).map((c) => h("details", { class: "toolcall" },
          h("summary", {}, h("code", {}, `${c.tool}(${Object.values(c.args || {}).join(", ")})`)),
          h("pre", {}, c.result))),
        s.output ? md(s.output) : null);
    }
    if (s.node === "responder") return s.output ? h("div", { class: "small muted" }, "Wrote the reply shown in the chat.") : h("p", { class: "muted small" }, "Writing the reply…");
    return h("pre", {}, JSON.stringify(s, null, 2));
  }
}

function routeLine(steps) {
  const agents = (steps || []).filter((s) => ["data_engineer", "genie_agent", "memory_analyst"].includes(s.node)).map((s) => `${AGENT_ICON[s.node]} ${AGENT_LABEL[s.node]}`);
  return `via ${agents.length ? agents.join(" → ") : "supervisor only"} · click for workflow`;
}

function rowsTable(columns, rows, truncated) {
  const shown = (rows || []).slice(0, 12);
  return h("div", { class: "rows" },
    h("table", { class: "grid" },
      h("thead", {}, h("tr", {}, columns.map((c) => h("th", {}, c)))),
      h("tbody", {}, shown.map((r) => h("tr", {}, r.map((v) => h("td", {}, v ?? "")))))),
    (rows || []).length > shown.length || truncated ? h("div", { class: "small muted" }, `Showing ${shown.length} of ${rows.length}${truncated ? "+" : ""} rows`) : null);
}
