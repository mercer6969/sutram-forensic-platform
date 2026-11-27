const BASE = (import.meta.env.VITE_API_BASE || "").replace(/\/$/, "");

const j = async (r) => {
  if (!r.ok) throw new Error((await r.text()) || r.statusText);
  return r.json();
};

export const api = {
  createCase: () => fetch(`${BASE}/api/cases`, { method: "POST" }).then(j),
  loadSample: () => fetch(`${BASE}/api/cases/sample`, { method: "POST" }).then(j),
  listCases: () => fetch(`${BASE}/api/cases`).then(j),
  upload: (id, files) => {
    const fd = new FormData();
    [...files].forEach((f) => fd.append("files", f));
    return fetch(`${BASE}/api/cases/${id}/files`, { method: "POST", body: fd }).then(j);
  },
  run: (id) => fetch(`${BASE}/api/cases/${id}/run`, { method: "POST" }).then(j),
  get: (id, what, qs = "") => fetch(`${BASE}/api/cases/${id}/${what}${qs}`).then(j),
  reportUrl: (id) => `${BASE}/api/cases/${id}/report`,
  timesketchUrl: (id) => `${BASE}/api/cases/${id}/timesketch.csv`,
};
