// Thin client for the /api routes; errors surface the server's `detail` message.
async function call(method, path, body) {
  const response = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
    throw new Error(detail || response.statusText);
  }
  return data;
}

const q = (params) => new URLSearchParams(params).toString();

export const api = {
  overview: () => call("GET", "/api/overview"),
  startRun: (scenario, useMemory) => call("POST", "/api/runs", { scenario, use_memory: useMemory }),
  startProof: (resetFirst) => call("POST", "/api/proof", { reset_first: resetFirst }),
  job: (id) => call("GET", `/api/jobs/${id}`),
  runs: () => call("GET", "/api/runs"),
  run: (id) => call("GET", `/api/runs/${id}`),
  bundle: () => call("GET", "/api/bundle"),
  concept: (id) => call("GET", `/api/concepts/${encodeURIComponent(id)}`),
  file: (path) => call("GET", `/api/files?${q({ path })}`),
  search: (text) => call("GET", `/api/search?${q({ q: text })}`),
  review: (id, reviewer) => call("POST", `/api/concepts/${encodeURIComponent(id)}/review`, { reviewer }),
  revise: (id, editor, section, text) =>
    call("POST", `/api/concepts/${encodeURIComponent(id)}/revise`, { editor, section, text }),
  claims: () => call("GET", "/api/claims"),
  reset: () => call("POST", "/api/reset"),
  conversations: () => call("GET", "/api/conversations"),
  newConversation: () => call("POST", "/api/conversations"),
  conversation: (id) => call("GET", `/api/conversations/${id}`),
  send: (id, message) => call("POST", `/api/conversations/${id}/messages`, { message }),
};
