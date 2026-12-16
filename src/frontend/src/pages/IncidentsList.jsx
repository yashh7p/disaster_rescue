import React, { useEffect, useState, useCallback } from "react";
import { Link } from "react-router-dom";
import { listIncidents, getHealth } from "../api.js";

const STATUS_FILTERS = [
  { value: "", label: "All" },
  { value: "candidate_ready", label: "Candidate Ready" },
  { value: "new", label: "Processing" },
  { value: "needs_imagery", label: "Needs Imagery" },
  { value: "verified", label: "Verified" },
  { value: "rejected", label: "Rejected" },
];

export default function IncidentsList() {
  const [incidents, setIncidents] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [health, setHealth] = useState(null);

  const load = useCallback(async () => {
    try {
      const [rows, h] = await Promise.all([
        listIncidents(statusFilter),
        getHealth().catch(() => null),
      ]);
      setIncidents(rows);
      if (h) setHealth(h);
      setError(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    setLoading(true);
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [load]);

  return (
    <div className="triage-layout">
      <div className="triage-header">
        <div>
          <h1>Incident Triage Queue</h1>
          <p className="muted">
            Incoming SOS pings ranked by fused confidence. Select an incident to review candidates on the map.
          </p>
        </div>
        <div className="triage-header-actions">
          {health && (
            <span className={`health-badge ${health.status === "ok" ? "ok" : "degraded"}`}>
              API {health.status} · DB {health.db ? "up" : "down"} · Redis {health.redis ? "up" : "down"}
            </span>
          )}
          <Link to="/simulate" className="btn primary">
            + Send SOS
          </Link>
        </div>
      </div>

      <div className="filter-bar">
        {STATUS_FILTERS.map((f) => (
          <button
            key={f.value}
            type="button"
            className={`filter-pill ${statusFilter === f.value ? "active" : ""}`}
            onClick={() => setStatusFilter(f.value)}
          >
            {f.label}
          </button>
        ))}
      </div>

      {error && <div className="error-banner">{error}</div>}

      {loading ? (
        <div className="panel">
          <p className="muted">Loading incidents…</p>
        </div>
      ) : incidents.length === 0 ? (
        <div className="panel empty-state">
          <p className="muted">No incidents match this filter yet.</p>
          <Link to="/simulate" className="btn primary">
            Simulate an SOS ping
          </Link>
        </div>
      ) : (
        <div className="panel table-wrap">
          <table className="triage-table">
            <thead>
              <tr>
                <th>Incident</th>
                <th>Status</th>
                <th>Source / Comm</th>
                <th>Location</th>
                <th>Candidates</th>
                <th>Top Score</th>
                <th>Created (UTC)</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {incidents.map((inc) => (
                <tr key={inc.incident_id}>
                  <td className="mono">{inc.incident_id.slice(0, 8)}</td>
                  <td>
                    <span className={`status-pill status-${inc.status}`}>
                      {inc.status.replace(/_/g, " ")}
                    </span>
                  </td>
                  <td className="mono">
                    {inc.source || "—"} / {inc.comm_type || "—"}
                  </td>
                  <td className="mono">
                    {inc.lat != null && inc.lon != null
                      ? `${inc.lat.toFixed(4)}, ${inc.lon.toFixed(4)}`
                      : "—"}
                    {inc.accuracy_m != null && ` (±${Math.round(inc.accuracy_m)}m)`}
                  </td>
                  <td className="mono">{inc.candidate_count}</td>
                  <td className="mono">
                    {inc.top_score != null ? `${(inc.top_score * 100).toFixed(0)}%` : "—"}
                  </td>
                  <td className="mono muted">
                    {inc.created_utc ? inc.created_utc.slice(0, 19).replace("T", " ") : "—"}
                  </td>
                  <td className="text-right">
                    <Link to={`/incident/${inc.incident_id}`} className="btn small">
                      Review
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
