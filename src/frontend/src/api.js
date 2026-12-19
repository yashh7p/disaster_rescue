const BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const AUTH_KEY = "floodrescue_auth";

export function getAuth() {
  try {
    const raw = sessionStorage.getItem(AUTH_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function setAuth(data) {
  sessionStorage.setItem(AUTH_KEY, JSON.stringify(data));
}

export function clearAuth() {
  sessionStorage.removeItem(AUTH_KEY);
}

function authHeaders(extra = {}) {
  const auth = getAuth();
  const headers = { ...extra };
  if (auth?.access_token) {
    headers.Authorization = `Bearer ${auth.access_token}`;
  }
  if (auth?.csrf_token) {
    headers["X-CSRF-Token"] = auth.csrf_token;
  }
  return headers;
}

async function handleJson(res, fallbackMsg) {
  if (res.status === 401) {
    clearAuth();
  }
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(detail.detail || `${fallbackMsg} (${res.status})`);
  }
  return res.json();
}

export async function login(email, password) {
  const res = await fetch(`${BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ email, password }),
  });
  const data = await handleJson(res, "Login failed");
  setAuth(data);
  return data;
}

export async function register(email, password, role = "operator", contact = "") {
  const res = await fetch(`${BASE}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ email, password, role, contact: contact || null }),
  });
  const data = await handleJson(res, "Registration failed");
  setAuth(data);
  return data;
}

export async function logout() {
  try {
    await fetch(`${BASE}/api/auth/logout`, {
      method: "POST",
      headers: authHeaders(),
      credentials: "include",
    });
  } finally {
    clearAuth();
  }
}

export async function deleteAccount() {
  const res = await fetch(`${BASE}/api/auth/account`, {
    method: "DELETE",
    headers: authHeaders(),
    credentials: "include",
  });
  const data = await handleJson(res, "Failed to delete account");
  clearAuth();
  return data;
}

export async function getHealth() {
  const res = await fetch(`${BASE}/health`);
  return handleJson(res, "Health check failed");
}

export async function listIncidents(status = "", limit = 20, offset = 0) {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  const res = await fetch(`${BASE}/api/incidents?${params.toString()}`, {
    headers: authHeaders(),
    credentials: "include",
  });
  const items = await handleJson(res, "Failed to list incidents");
  const total = Number(res.headers.get("X-Total-Count") || items.length);
  return { items, total };
}

export async function getIncident(id) {
  const res = await fetch(`${BASE}/api/incidents/${id}`, {
    headers: authHeaders(),
    credentials: "include",
  });
  return handleJson(res, "Failed to load incident");
}

export async function getIncidentAudit(id) {
  const res = await fetch(`${BASE}/api/incidents/${id}/audit`, {
    headers: authHeaders(),
    credentials: "include",
  });
  return handleJson(res, "Failed to load audit log");
}

export async function reprocessIncident(id) {
  const res = await fetch(`${BASE}/api/incidents/${id}/reprocess`, {
    method: "POST",
    headers: authHeaders(),
    credentials: "include",
  });
  return handleJson(res, "Failed to reprocess incident");
}

export async function verifyCandidate(incidentId, { candidate_id, operator_id, verified }) {
  const res = await fetch(`${BASE}/api/incidents/${incidentId}/verify`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    credentials: "include",
    body: JSON.stringify({ candidate_id, operator_id, verified }),
  });
  return handleJson(res, "Failed to record verification");
}

export async function logWouldDispatch(incidentId, body) {
  const res = await fetch(`${BASE}/api/incidents/${incidentId}/dispatch_log`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    credentials: "include",
    body: JSON.stringify(body),
  });
  return handleJson(res, "Failed to log dispatch");
}

export async function submitSos(sos) {
  const res = await fetch(`${BASE}/api/sos`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(sos),
  });
  return handleJson(res, "Failed to submit SOS");
}

// --- Offline SOS Queue (#14 Network Connectivity Resilience) ---
const OFFLINE_SOS_KEY = "floodrescue_offline_sos";

export function getOfflineSosQueue() {
  try {
    return JSON.parse(localStorage.getItem(OFFLINE_SOS_KEY) || "[]");
  } catch {
    return [];
  }
}

export function queueOfflineSos(sos) {
  const q = getOfflineSosQueue();
  q.push(sos);
  localStorage.setItem(OFFLINE_SOS_KEY, JSON.stringify(q));
  return q.length;
}

export async function flushOfflineSosQueue() {
  const q = getOfflineSosQueue();
  if (!q.length) return 0;
  const remaining = [];
  let sent = 0;
  for (const item of q) {
    try {
      await submitSos(item);
      sent += 1;
    } catch {
      remaining.push(item);
    }
  }
  localStorage.setItem(OFFLINE_SOS_KEY, JSON.stringify(remaining));
  return sent;
}

// --- Disaster Alerts, Watch Zones, Shelters & Citizen Reports ---

export async function listAlerts(params = {}) {
  const qs = new URLSearchParams();
  if (params.severity) qs.set("severity", params.severity);
  if (params.hazard_type) qs.set("hazard_type", params.hazard_type);
  const res = await fetch(`${BASE}/api/alerts?${qs.toString()}`);
  return handleJson(res, "Failed to load hazard alerts");
}

export async function syncExternalAlerts() {
  const res = await fetch(`${BASE}/api/alerts/sync-external`, {
    method: "POST",
    headers: authHeaders(),
    credentials: "include",
  });
  return handleJson(res, "Failed to sync external feeds");
}

export async function listWatchZones() {
  const res = await fetch(`${BASE}/api/watch-zones`, {
    headers: authHeaders(),
    credentials: "include",
  });
  return handleJson(res, "Failed to load watch zones");
}

export async function createWatchZone(body) {
  const res = await fetch(`${BASE}/api/watch-zones`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    credentials: "include",
    body: JSON.stringify(body),
  });
  return handleJson(res, "Failed to create watch zone");
}

export async function deleteWatchZone(id) {
  const res = await fetch(`${BASE}/api/watch-zones/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
    credentials: "include",
  });
  return handleJson(res, "Failed to delete watch zone");
}

export async function listShelters(lat, lon) {
  const qs = lat != null && lon != null ? `?lat=${lat}&lon=${lon}` : "";
  const res = await fetch(`${BASE}/api/shelters${qs}`);
  return handleJson(res, "Failed to load shelters");
}

export async function listCitizenReports() {
  const res = await fetch(`${BASE}/api/citizen-reports`);
  return handleJson(res, "Failed to load citizen reports");
}

export async function createCitizenReport(body) {
  const res = await fetch(`${BASE}/api/citizen-reports`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return handleJson(res, "Failed to submit citizen report");
}
