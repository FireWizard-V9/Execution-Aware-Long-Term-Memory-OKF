// Shared renderers for trace events and stage outputs, used by the live view and run history.
import { actorChip, h, md } from "./dom.js";

const KIND_LABEL = {
  task: "task", tool_call: "tool call", tool_result: "result", tool_error: "error",
  decision: "decision", verification: "check",
};

function detailBlock(event) {
  const d = event.detail || {};
  if (event.kind === "tool_call") {
    const sql = d.sql;
    const rest = Object.fromEntries(Object.entries(d).filter(([k]) => k !== "sql"));
    return [
      Object.keys(rest).length ? h("pre", {}, JSON.stringify(rest)) : null,
      sql ? h("pre", { class: "code" }, sql) : null,
    ];
  }
  if (event.kind === "tool_result") return h("pre", {}, String(d.result ?? ""));
  if (event.kind === "tool_error") return h("pre", { class: "bad" }, String(d.error ?? ""));
  if (event.kind === "decision") {
    return h("div", { class: "small" },
      h("div", {}, h("b", {}, "Alternatives: "), (d.alternatives || []).join(" · ") || "—"),
      h("div", {}, h("b", {}, "Rationale: "), d.rationale || "—"));
  }
  return null;
}

export function eventRow(event, fresh = false) {
  return h("div", { class: `event ${fresh ? "flash" : ""}`, id: `ev-${event.step}` },
    h("div", { class: "step" }, `#${event.step}`),
    h("div", {},
      h("div", {}, h("span", { class: `kind k-${event.kind}` }, KIND_LABEL[event.kind] || event.kind), h("b", {}, event.summary)),
      h("div", { class: "small muted", style: "margin-top:2px" }, actorChip(event.actor)),
      detailBlock(event),
    ),
  );
}

export function checksList(checks) {
  if (!checks?.length) return h("p", { class: "muted" }, "No checks ran.");
  return h("div", {}, checks.map((c) =>
    h("div", { class: "check" },
      h("span", { class: c.passed ? "ok" : "no" }, c.passed ? "✓" : "✗"),
      actorChip(c.actor), h("span", {}, c.detail))));
}

export function idList(ids, ctx, empty = "none") {
  if (!ids?.length) return h("p", { class: "muted small" }, empty);
  return h("div", {}, ids.map((id) =>
    h("div", {}, h("button", { class: "idlink", onclick: () => ctx.openConcept(id) }, id))));
}

// Renders whatever a graph stage returned, keyed by stage name.
export function stageOutput(stage, output, ctx) {
  if (!output) return h("p", { class: "muted" }, "This stage has not produced output yet.");
  if (stage === "recall") {
    return h("div", { class: "output" },
      h("h4", {}, `Memory recalled (${(output.recalled || []).length})`),
      idList(output.recalled, ctx, "Nothing recalled: the agent starts from zero."),
      h("h4", {}, "What the planner and engineer were given"),
      h("pre", { class: "code" }, output.memory || ""));
  }
  if (stage === "plan") return h("div", { class: "output" }, h("h4", {}, "Plan"), md(output.plan));
  if (stage === "engineer") return h("div", { class: "output" }, h("h4", {}, "Engineer's summary"), md(output.summary));
  if (stage === "review") return h("div", { class: "output" }, h("h4", {}, "Independent checks"), checksList(output.checks));
  if (stage === "curate") {
    const c = output.consolidation || {};
    return h("div", { class: "output" },
      h("h4", {}, "Episode written"), idList(c.episode ? [c.episode] : [], ctx),
      h("h4", {}, `Memories written or merged (${(c.written || []).length})`), idList(c.written, ctx),
      h("h4", {}, "Strategies credited with this episode"), idList(c.credited, ctx, "none: no applied strategy was confirmed"),
      h("h4", {}, `Candidates rejected (${(c.rejected || []).length})`),
      (c.rejected || []).length
        ? h("ul", { class: "small" }, c.rejected.map(([title, why]) => h("li", {}, `“${title}”: ${why}`)))
        : h("p", { class: "muted small" }, "none"));
  }
  return h("pre", {}, JSON.stringify(output, null, 2));
}
