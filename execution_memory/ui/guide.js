// How it works: the model behind the demo, in the article's terms.
import { h } from "./dom.js";

export class GuideView {
  constructor(root, ctx) {
    const o = ctx.overview;
    root.append(h("div", { class: "guide stack" },
      h("div", { class: "grid3" },
        h("div", { class: "card" },
          h("h3", {}, "Three extraction layers"),
          h("div", { class: "layer" }, h("b", {}, "1 · Event capture. "), "Every task, tool call, result, error, decision and check is recorded as a numbered trace step while it happens."),
          h("div", { class: "layer" }, h("b", {}, "2 · LLM extraction. "), "After the run, an extractor proposes facts, decisions and strategies, each citing the trace steps behind it."),
          h("div", { class: "layer" }, h("b", {}, "3 · Consolidation. "), "Deterministic rules refuse ungrounded candidates, merge with existing memory, apply checks and write OKF files.")),
        h("div", { class: "card" },
          h("h3", {}, "Memory types"),
          h("ul", {},
            h("li", {}, h("b", {}, "fact: "), "what the agent learned about a system (created_at is UTC)."),
            h("li", {}, h("b", {}, "decision: "), "what it chose, the alternatives and why, recorded when decided."),
            h("li", {}, h("b", {}, "episode: "), "what happened in one run; the evidence behind everything else."),
            h("li", {}, h("b", {}, "strategy: "), "a reusable lesson; stored at agent scope so it can transfer."))),
        h("div", { class: "card" },
          h("h3", {}, "Trust rules"),
          h("ul", {},
            h("li", {}, "The tier is derived from ", h("code", {}, "verified"), ", never stored."),
            h("li", {}, "No actor may verify memory its own producer wrote."),
            h("li", {}, "Editing content clears verification."),
            h("li", {}, `A strategy needs ${o.strategy_min_episodes} supporting runs before it is stable.`),
            h("li", {}, "Every memory has a review date (", h("code", {}, "stale_after"), ")."))),
      ),
      h("div", { class: "grid2" },
        h("div", { class: "card" },
          h("h3", {}, "Bundle layout"),
          h("pre", { class: "code" },
            `${o.tenant}/\n  index.md\n  projects/revenue-analytics/   facts/ decisions/ episodes/\n`
            + "  projects/catalog-sync/        facts/ decisions/ episodes/\n"
            + `  agents/${o.agent.split("/")[0]}/       strategies/   ← shared by every project\n`
            + "  references/traces/<run>.md    ← sources point to #step-N"),
          h("p", { class: "small muted" }, "IDs follow {type}.{system}.{subject}[.{date}][.{session}] and are the file names, "
            + "so exact, glob and keyword lookups are all cheap.")),
        h("div", { class: "card" },
          h("h3", {}, "What is real and what is simulated"),
          h("ul", {},
            h("li", {}, h("b", {}, "Real: "), `every LLM call (${o.model} through the Databricks AI Gateway), the agents' choices and recoveries, the OKF files, the trust rules`, o.genie_verifier_enabled ? ", the Genie check." : "."),
            h("li", {}, h("b", {}, "Simulated: "), `analytics-db is local SQLite with PostgreSQL-like limits: row-by-row INSERT times out after ${o.insert_timeout_rows.toLocaleString()} rows. Dashboard latency comes from a cost model with a ${o.budget_seconds}s budget.`),
            h("li", {}, h("b", {}, "Deliberate: "), "the runbooks say “insert”. That outdated advice is what memory has to beat.")))),
    ));
  }
}
