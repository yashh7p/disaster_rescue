import React, { useEffect, useState, useCallback, useRef } from "react";
import { useParams, Link } from "react-router-dom";
import { MapContainer, TileLayer, Circle, CircleMarker, Polygon, Popup, useMap } from "react-leaflet";
import {
  getIncident,
  getIncidentAudit,
  verifyCandidate,
  logWouldDispatch,
  reprocessIncident,
} from "../api.js";

const OPERATOR_ID = "demo-operator";

function scoreColor(score) {
  if (score >= 0.75) return "#3FBF8F"; // high confidence - flood-teal green
  if (score >= 0.5) return "#E8A33D"; // amber - needs review
  return "#D64545"; // red - low confidence
}

function geojsonPolygonToLatLngs(geojson) {
  if (!geojson || geojson.type !== "Polygon" || !Array.isArray(geojson.coordinates)) {
    return null;
  }
  const ring = geojson.coordinates[0];
  if (!Array.isArray(ring) || ring.length < 3) return null;
  return ring.map(([lon, lat]) => [lat, lon]);
}

function MapBoundsUpdater({ sosLat, sosLon, candidates }) {
  const map = useMap();
  const fittedRef = useRef("");

  useEffect(() => {
    if (sosLat == null || sosLon == null) return;
    const key = `${sosLat},${sosLon}:${candidates.length}`;
    if (fittedRef.current === key) return;
    fittedRef.current = key;

    const points = [[sosLat, sosLon], ...candidates.map((c) => [c.lat, c.lon])];
    if (points.length > 1) {
      map.fitBounds(points, { padding: [48, 48], maxZoom: 17 });
    } else {
      map.setView([sosLat, sosLon], 16);
    }
  }, [map, sosLat, sosLon, candidates]);

  return null;
}

export default function IncidentPage() {
  const { id } = useParams();
  const [incident, setIncident] = useState(null);
  const [auditLog, setAuditLog] = useState([]);
  const [error, setError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [reprocessing, setReprocessing] = useState(false);

  const load = useCallback(async () => {
    try {
      const [data, audit] = await Promise.all([
        getIncident(id),
        getIncidentAudit(id).catch(() => []),
      ]);
      setIncident(data);
      setAuditLog(audit);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!incident) return;
    if (incident.status === "verified" || incident.status === "rejected") {
      return;
    }
    const interval = setInterval(load, 2500);
    return () => clearInterval(interval);
  }, [incident, load]);

  if (error) {
    return (
      <div className="panel">
        <p className="error-banner">{error}</p>
        <Link to="/incidents" className="btn small">
          ← Back to Incidents
        </Link>
      </div>
    );
  }
  if (!incident) return <div className="panel"><p className="muted">Loading incident…</p></div>;

  const sos = incident.sos;
  const sosLat = sos?.coords?.lat ?? sos?.cell_info?.cell_center?.lat;
  const sosLon = sos?.coords?.lon ?? sos?.cell_info?.cell_center?.lon;
  const accuracy = sos?.accuracy_m ?? sos?.cell_info?.cell_uncertainty_m ?? 50;
  const candidates = [...incident.candidates].sort((a, b) => b.score - a.score).slice(0, 5);

  async function act(candidateId, verified) {
    setBusyId(candidateId);
    setActionError(null);
    try {
      await verifyCandidate(id, { candidate_id: candidateId, operator_id: OPERATOR_ID, verified });
      await load();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusyId(null);
    }
  }

  async function dispatchAction(candidateId, action, note) {
    setBusyId(candidateId);
    setActionError(null);
    try {
      await logWouldDispatch(id, {
        candidate_id: candidateId,
        operator_id: OPERATOR_ID,
        action,
        note,
      });
      await load();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusyId(null);
    }
  }

  async function handleReprocess() {
    setReprocessing(true);
    setActionError(null);
    try {
      await reprocessIncident(id);
      await load();
    } catch (err) {
      setActionError(err.message);
    } finally {
      setReprocessing(false);
    }
  }

  return (
    <div className="incident-layout">
      <div className="incident-header">
        <div>
          <div className="breadcrumb">
            <Link to="/incidents">← All Incidents</Link>
          </div>
          <h1>Incident {incident.incident_id.slice(0, 8)}</h1>
          <p className="muted">
            {sos.source} · {sos.comm_type} · consent {sos.consent_flag ? "yes" : "no"}
            {sos.battery_pct != null && ` · battery ${sos.battery_pct}%`}
          </p>
        </div>
        <div className="header-actions">
          {(incident.status === "needs_imagery" || incident.status === "new") && (
            <button
              type="button"
              className="btn small"
              disabled={reprocessing}
              onClick={handleReprocess}
            >
              {reprocessing ? "Queueing…" : "Reprocess"}
            </button>
          )}
          <div className={`status-pill status-${incident.status}`}>{incident.status.replace(/_/g, " ")}</div>
        </div>
      </div>

      {actionError && <div className="error-banner">{actionError}</div>}

      <div className="incident-body">
        <div className="map-pane">
          {sosLat != null && sosLon != null ? (
            <MapContainer center={[sosLat, sosLon]} zoom={16} scrollWheelZoom style={{ height: "100%", width: "100%" }}>
              <TileLayer
                attribution="&copy; OpenStreetMap contributors"
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
              <MapBoundsUpdater sosLat={sosLat} sosLon={sosLon} candidates={candidates} />
              <Circle
                center={[sosLat, sosLon]}
                radius={accuracy}
                pathOptions={{ color: "#4FA3D1", fillOpacity: 0.08, weight: 1.5, dashArray: "4 4" }}
              />
              <CircleMarker
                center={[sosLat, sosLon]}
                radius={7}
                pathOptions={{ color: "#4FA3D1", fillColor: "#4FA3D1", fillOpacity: 1 }}
              >
                <Popup>
                  SOS ping ({sos.comm_type}) ± {Math.round(accuracy)}m
                </Popup>
              </CircleMarker>
              {candidates.map((c, idx) => {
                const poly = geojsonPolygonToLatLngs(c.bounding_box_geojson);
                const color = scoreColor(c.score);
                return (
                  <React.Fragment key={c.candidate_id}>
                    <Circle
                      center={[c.lat, c.lon]}
                      radius={c.uncertainty_m}
                      pathOptions={{ color, fillOpacity: 0.06, weight: 1 }}
                    />
                    {poly && (
                      <Polygon
                        positions={poly}
                        pathOptions={{ color, weight: 1.5, fillOpacity: 0.15 }}
                      />
                    )}
                    <CircleMarker
                      center={[c.lat, c.lon]}
                      radius={6}
                      pathOptions={{ color, fillColor: color, fillOpacity: 0.9 }}
                    >
                      <Popup>
                        #{idx + 1} · score {(c.score * 100).toFixed(0)}% · ±{Math.round(c.uncertainty_m)}m · {c.detection_class}
                      </Popup>
                    </CircleMarker>
                  </React.Fragment>
                );
              })}
            </MapContainer>
          ) : (
            <div className="panel" style={{ height: "100%" }}>
              <p className="muted">No geolocated coordinates available for this incident.</p>
            </div>
          )}
        </div>

        <aside className="candidate-panel">
          <h2>Top candidates</h2>
          {candidates.length === 0 && (
            <p className="muted">
              No candidates yet — worker is still processing (or none found; system degrades to manual triage per Section 0).
            </p>
          )}
          {candidates.map((c, i) => (
            <article key={c.candidate_id} className="candidate-card" style={{ "--accent": scoreColor(c.score) }}>
              <div className="candidate-card-head">
                <span className="rank">#{i + 1}</span>
                <span className="score">{(c.score * 100).toFixed(0)}%</span>
                {c.candidate_id === incident.top_candidate_id && <span className="top-badge">top pick</span>}
              </div>
              <dl className="score-breakdown">
                {Object.entries(c.confidence_components)
                  .filter(([k]) => ["image_confidence", "location_likelihood", "temporal_consistency"].includes(k))
                  .map(([k, v]) => (
                    <div key={k} className="score-row">
                      <dt>{k.replace(/_/g, " ")}</dt>
                      <div className="bar-track">
                        <div className="bar-fill" style={{ width: `${Math.min(100, v * 100)}%` }} />
                      </div>
                      <dd>{typeof v === "number" ? v.toFixed(3) : v}</dd>
                    </div>
                  ))}
              </dl>
              <p className="candidate-meta">
                {c.detection_class} · ±{Math.round(c.uncertainty_m)}m uncertainty · model {c.model_version}
              </p>
              <div className="candidate-actions">
                <button className="btn small ghost-danger" disabled={busyId === c.candidate_id} onClick={() => act(c.candidate_id, false)}>
                  Reject
                </button>
                <button className="btn small primary" disabled={busyId === c.candidate_id} onClick={() => act(c.candidate_id, true)}>
                  Verify
                </button>
              </div>
              <div className="dispatch-actions">
                <button
                  className="btn small ghost"
                  disabled={busyId === c.candidate_id}
                  onClick={() => dispatchAction(c.candidate_id, "request_drone", "Operator requested drone confirmation pass (Tier 1 stub)")}
                >
                  Request drone
                </button>
                <button
                  className="btn small ghost"
                  disabled={busyId === c.candidate_id}
                  onClick={() => dispatchAction(c.candidate_id, "would_dispatch_boat", "Would-dispatch boat logged (Tier 1 stub)")}
                >
                  Would dispatch boat
                </button>
              </div>
            </article>
          ))}

          {incident.recommended_action && (
            <p className="recommendation">
              System recommendation: <strong>{incident.recommended_action.replace(/_/g, " ")}</strong> — shown only;
              nothing is dispatched automatically (Section 0).
            </p>
          )}

          {auditLog.length > 0 && (
            <div className="audit-log">
              <h3>Persisted audit log</h3>
              <ul>
                {auditLog.map((entry) => (
                  <li key={entry.audit_id}>
                    <span className="mono">{entry.created_utc ? entry.created_utc.slice(11, 19) : "—"}</span>{" "}
                    <strong>{entry.action}</strong>
                    {entry.operator_id && ` by ${entry.operator_id}`}
                    {entry.candidate_id && ` · ${entry.candidate_id.slice(0, 8)}`}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
