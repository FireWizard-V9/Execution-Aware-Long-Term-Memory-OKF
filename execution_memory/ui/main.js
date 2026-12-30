// App shell: tabs, the shared context every view uses, and polling of the active job.
import { api } from "./api.js";
import { clear, h, toast } from "./dom.js";
import { BundleView } from "./bundle.js";
import { ChatView } from "./conversation.js";
import { GuideView } from "./guide.js";
import { HistoryView } from "./history.js";
import { ProofView } from "./proof.js";
import { RunView } from "./run.js";

const POLL_MS = 1000;

const ctx = {
  overview: null,
  job: null,
  views: {},
  switchTab(name) {
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === `tab-${name}`));
    history.replaceState(null, "", `#${name}`);
    ctx.views[name]?.show?.();
  },
  openConcept(id) {
    ctx.switchTab("bundle");
    ctx.views.bundle.openConcept(id);
  },
  openFile(path, step) {
    ctx.switchTab("bundle");
    ctx.views.bundle.openFile(path, step);
  },
  openRun(id) {
    ctx.switchTab("history");
    ctx.views.history.openRun(id);
  },
  async startJob(request, tab = "run") {
    try {
      const { job_id: jobId } = await request();
      ctx.switchTab(tab);
      if (tab === "run") toast("Run started: watch the agents work below.", "success");
      await follow(jobId);
    } catch (error) {
      toast(error.message, "error");
    }
  },
  get busy() {
    return Boolean(ctx.job && ["queued", "running"].includes(ctx.job.status));
  },
  refreshAll() {
    Object.values(ctx.views).forEach((v) => v.refresh?.());
  },
};

async function follow(jobId) {
  let lastRuns = 0;
  for (;;) {
    try {
      ctx.job = await api.job(jobId);
    } catch (error) {
      toast(error.message, "error");
      return;
    }
    renderStatus();
    if (ctx.job.kind === "chat") ctx.views.chat.renderJob(ctx.job);
    ctx.views.run.renderJob(ctx.job);
    const finishedRuns = ctx.job.runs.filter((r) => r.status !== "running").length;
    if (finishedRuns !== lastRuns) {
      lastRuns = finishedRuns;
      ctx.views.proof.refresh();
      ctx.views.bundle.refresh();
      ctx.views.history.refresh();
    }
    if (!ctx.busy) break;
    await new Promise((resolve) => setTimeout(resolve, POLL_MS));
  }
  if (ctx.job.status === "failed") toast(`${ctx.job.kind === "chat" ? "Turn" : "Run"} failed: ${ctx.job.error}`, "error");
  else if (ctx.job.kind !== "chat") toast("All runs finished. The proof page is up to date.", "success");
  ctx.refreshAll();
  renderStatus();
}

function renderStatus() {
  const o = ctx.overview;
  if (!o) return;
  const dot = (on) => h("span", { class: `dot ${on ? "on" : ""}` });
  clear(
    document.getElementById("status"),
    h("span", { class: "pill" }, dot(true), `Model · ${o.model}`),
    h("span", { class: "pill" }, dot(true), `Agent · ${o.agent}`),
    h("span", { class: "pill" }, dot(o.genie_agent_enabled), o.genie_agent_enabled ? "Genie agent on" : "Genie agent off"),
    h("span", { class: "pill" }, dot(o.genie_verifier_enabled), o.genie_verifier_enabled ? "Genie verifier on" : "Genie verifier off"),
    ctx.busy ? h("span", { class: "pill busy" }, h("span", { class: "dot" }), `Running · ${ctx.job.label}`) : null,
  );
}

async function start() {
  try {
    ctx.overview = await api.overview();
  } catch (error) {
    toast(`Cannot reach the API: ${error.message}`, "error");
    return;
  }
  ctx.views = {
    proof: new ProofView(document.getElementById("tab-proof"), ctx),
    chat: new ChatView(document.getElementById("tab-chat"), ctx),
    run: new RunView(document.getElementById("tab-run"), ctx),
    bundle: new BundleView(document.getElementById("tab-bundle"), ctx),
    history: new HistoryView(document.getElementById("tab-history"), ctx),
    guide: new GuideView(document.getElementById("tab-guide"), ctx),
  };
  document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => ctx.switchTab(b.dataset.tab)));
  renderStatus();
  ctx.refreshAll();
  const hash = decodeURIComponent(location.hash.slice(1));
  if (hash.startsWith("concept=")) ctx.openConcept(hash.slice("concept=".length));
  else if (hash.startsWith("run=")) ctx.openRun(hash.slice("run=".length));
  else ctx.switchTab(hash || "proof");
  if (ctx.overview.active_job) follow(ctx.overview.active_job);
}

start();
