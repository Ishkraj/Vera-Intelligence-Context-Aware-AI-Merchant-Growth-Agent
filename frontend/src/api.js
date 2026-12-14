const API_BASE = "";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || data.reason || `HTTP ${res.status}`);
  }
  return data;
}

export const api = {
  overview: () => request("/api/lab/overview"),
  merchantDetail: (merchantId) => request(`/api/lab/merchant/${encodeURIComponent(merchantId)}`),
  proactive: (payload) =>
    request("/api/lab/playground/proactive", { method: "POST", body: JSON.stringify(payload) }),
  reply: (payload) =>
    request("/api/lab/playground/reply", { method: "POST", body: JSON.stringify(payload) }),
  resetLab: () => request("/api/lab/playground/reset", { method: "POST" }),
  updateDraftStatus: (draftId, status, note) =>
    request(`/api/lab/drafts/${encodeURIComponent(draftId)}/status`, {
      method: "POST",
      body: JSON.stringify({ status, note }),
    }),
  generateDraft: (merchantId, draftType, title) =>
    request(`/api/lab/merchant/${encodeURIComponent(merchantId)}/generate-draft`, {
      method: "POST",
      body: JSON.stringify({ draft_type: draftType, title }),
    }),
  mutateContext: (payload) =>
    request("/api/lab/context-lab/mutate", { method: "POST", body: JSON.stringify(payload) }),
  runEvalScenarios: () => request("/api/lab/eval-lab/scenarios"),
  baselineComparison: () => request("/api/lab/eval-lab/baseline-comparison"),
};
