// Thin API client. All paths are relative so they work behind the Vite proxy
// in dev and same-origin in production.

const BASE = "/api";

async function handle(res) {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch (_) {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  health: () => fetch(`${BASE}/health`).then(handle),

  listProjects: () => fetch(`${BASE}/projects`).then(handle),

  getProject: (id) => fetch(`${BASE}/projects/${id}`).then(handle),

  getStatus: (id) => fetch(`${BASE}/projects/${id}/status`).then(handle),

  createProject: (file) => {
    const form = new FormData();
    form.append("file", file);
    return fetch(`${BASE}/projects`, { method: "POST", body: form }).then(handle);
  },

  analyze: (id) =>
    fetch(`${BASE}/projects/${id}/analyze`, { method: "POST" }).then(handle),

  render: (id, opts) =>
    fetch(`${BASE}/projects/${id}/render`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(opts),
    }).then(handle),

  autoplan: (id, opts) =>
    fetch(`${BASE}/projects/${id}/autoplan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(opts),
    }).then(handle),

  aiStatus: () => fetch(`${BASE}/ai/status`).then(handle),

  tiktokSettings: () => fetch(`${BASE}/settings/tiktok`).then(handle),
  aiSettings: () => fetch(`${BASE}/settings/ai`).then(handle),

  exportUrl: (filename) => `${BASE}/exports/${encodeURIComponent(filename)}`,
};
