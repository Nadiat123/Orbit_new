// Thin fetch wrapper around the FastAPI backend. All requests go to /api, which
// the Vite dev server proxies to http://127.0.0.1:8000.

export class ApiError extends Error {
  constructor(message, { status, code, detail } = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

function messageFrom(body, status) {
  const d = body?.detail;
  if (!d) return `Request failed (${status})`;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    // Pydantic validation errors
    return d.map((e) => `${(e.loc || []).filter((x) => x !== "body").join(".")}: ${e.msg}`).join("; ");
  }
  return d.message || `Request failed (${status})`;
}

async function request(path, { method = "GET", json, form, query } = {}) {
  let url = `/api${path}`;
  if (query) {
    const qs = new URLSearchParams(Object.entries(query).filter(([, v]) => v != null && v !== ""));
    if ([...qs].length) url += `?${qs}`;
  }
  const init = { method, headers: {} };
  if (json !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(json);
  } else if (form) {
    init.body = form;
  }
  let res;
  try {
    res = await fetch(url, init);
  } catch {
    throw new ApiError("Can't reach the ORBIT backend. Is it running on port 8000?", { status: 0, code: "offline" });
  }
  if (res.status === 204) return null;
  const text = await res.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!res.ok) {
    if (res.status >= 500 && !body) {
      throw new ApiError("The backend isn't responding. Start it with uvicorn (see README).", { status: res.status, code: "offline" });
    }
    throw new ApiError(messageFrom(body, res.status), {
      status: res.status,
      code: body?.detail?.code,
      detail: body?.detail,
    });
  }
  return body;
}

export const api = {
  activateHandheldSurvey: (sessionId) => request("/device/survey/activate", {method: "POST", json: {session_id: sessionId}}),
  handheldStatus: () => request("/device/survey/status"),
  savedWifi: () => request("/device/network/saved"),
  setSurveyMode: (id, data) => request(`/sessions/${id}/survey-mode`, { method: "PUT", json: data }),

  listSessions: () => request("/sessions"),
  createSession: (data) => request("/sessions", { method: "POST", json: data }),
  getSession: (id) => request(`/sessions/${id}`),
  updateSession: (id, data) => request(`/sessions/${id}`, { method: "PATCH", json: data }),
  deleteSession: (id) => request(`/sessions/${id}`, { method: "DELETE" }),

  uploadFloorplan: (id, file, confirmReplace = false) => {
    const form = new FormData();
    form.append("file", file);
    return request(`/sessions/${id}/floorplan`, { method: "POST", form, query: { confirm_replace: confirmReplace || null } });
  },
  setCalibration: (id, data) => request(`/sessions/${id}/calibration`, { method: "PUT", json: data }),
  clearCalibration: (id) => request(`/sessions/${id}/calibration`, { method: "DELETE" }),

  listPoints: (id) => request(`/sessions/${id}/points`),
  addPoint: (id, x, y) => request(`/sessions/${id}/points`, { method: "POST", json: { x, y } }),
  deletePoint: (id, pid) => request(`/sessions/${id}/points/${pid}`, { method: "DELETE" }),

  listMeasurements: (id, query) => request(`/sessions/${id}/measurements`, { query }),
  deleteMeasurement: (id, mid) => request(`/sessions/${id}/measurements/${mid}`, { method: "DELETE" }),
  listNetworks: (id) => request(`/sessions/${id}/networks`),

  exportCsvUrl: (id) => `/api/sessions/${id}/export.csv`,
};
