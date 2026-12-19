import React, { useCallback, useEffect, useState } from "react";
import { MapContainer, TileLayer, Circle, CircleMarker, Popup } from "react-leaflet";
import {
  createCitizenReport,
  createWatchZone,
  deleteWatchZone,
  getAuth,
  listAlerts,
  listCitizenReports,
  listShelters,
  listWatchZones,
  syncExternalAlerts,
} from "../api.js";
import { t } from "../i18n.js";

// Color-blind-safe sequential Viridis-inspired severity palette (avoiding rainbow scale)
function alertColor(severity) {
  switch (severity) {
    case "extreme":
      return "#8E24AA";
    case "severe":
      return "#31688E";
    case "moderate":
      return "#35B779";
    default:
      return "#FDE725";
  }
}

export default function DisasterHubPage({ lang = "en" }) {
  const [alerts, setAlerts] = useState([]);
  const [shelters, setShelters] = useState([]);
  const [reports, setReports] = useState([]);
  const [zones, setZones] = useState([]);
  const [showAlerts, setShowAlerts] = useState(true);
  const [showShelters, setShowShelters] = useState(true);
  const [showReports, setShowReports] = useState(true);
  const [error, setError] = useState(null);
  const [syncMsg, setSyncMsg] = useState(null);

  // Quick citizen report / safety check-in state
  const [repType, setRepType] = useState("safe_checkin");
  const [repDesc, setRepDesc] = useState("");
  const [repAlias, setRepAlias] = useState("");
  const [repLat, setRepLat] = useState(12.9351);
  const [repLon, setRepLon] = useState(77.6785);
  const [repBusy, setRepBusy] = useState(false);

  // Watch zone state
  const [zoneName, setZoneName] = useState("");
  const [zoneRadius, setZoneRadius] = useState(10);

  const auth = getAuth();
  const canSync = auth?.user && ["authority", "operator", "admin"].includes(auth.user.role);

  const load = useCallback(async () => {
    try {
      const [al, sh, cr] = await Promise.all([
        listAlerts(),
        listShelters(12.9351, 77.6785),
        listCitizenReports(),
      ]);
      setAlerts(al);
      setShelters(sh);
      setReports(cr);
      if (getAuth()?.access_token) {
        const wz = await listWatchZones().catch(() => []);
        setZones(wz);
      }
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleSync() {
    setSyncMsg("Syncing USGS / GDACS / SACHET feeds…");
    try {
      const res = await syncExternalAlerts();
      setSyncMsg(`Synced (${res.imported} new alerts imported).`);
      await load();
    } catch (err) {
      setSyncMsg(err.message);
    }
  }

  async function handleReportSubmit(e) {
    e.preventDefault();
    if (!repDesc.trim()) {
      setError("Please add a brief description or safety note.");
      return;
    }
    setRepBusy(true);
    setError(null);
    try {
      await createCitizenReport({
        report_type: repType,
        lat: Number(repLat),
        lon: Number(repLon),
        severity: repType === "need_rescue" ? "extreme" : repType === "safe_checkin" ? "advisory" : "moderate",
        description: repDesc,
        reporter_alias: repAlias || null,
      });
      setRepDesc("");
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setRepBusy(false);
    }
  }

  async function handleAddZone(e) {
    e.preventDefault();
    if (!zoneName.trim()) return;
    try {
      await createWatchZone({
        name: zoneName,
        lat: Number(repLat),
        lon: Number(repLon),
        radius_km: Number(zoneRadius),
        min_severity: "moderate",
      });
      setZoneName("");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="triage-layout">
      <div className="triage-header">
        <div>
          <h1>{t(lang, "navMap")}</h1>
          <p className="muted">
            Real-time multi-source hazard overlays, evacuation shelters, watch zones, and citizen safety check-ins.
          </p>
        </div>
        <div className="triage-header-actions">
          <label className="filter-pill">
            <input type="checkbox" checked={showAlerts} onChange={(e) => setShowAlerts(e.target.checked)} /> Alerts ({alerts.length})
          </label>
          <label className="filter-pill">
            <input type="checkbox" checked={showShelters} onChange={(e) => setShowShelters(e.target.checked)} /> Shelters ({shelters.length})
          </label>
          <label className="filter-pill">
            <input type="checkbox" checked={showReports} onChange={(e) => setShowReports(e.target.checked)} /> Citizen Reports ({reports.length})
          </label>
          {canSync && (
            <button type="button" className="btn small primary" onClick={handleSync}>
              Sync External Feeds
            </button>
          )}
        </div>
      </div>

      {syncMsg && <div className="panel" style={{ padding: "10px 14px" }}>{syncMsg}</div>}
      {error && <div className="error-banner" role="alert">{error}</div>}

      <div className="incident-body">
        <div className="map-pane">
          <MapContainer center={[12.97, 77.63]} zoom={11} scrollWheelZoom style={{ height: "100%", width: "100%" }}>
            <TileLayer
              attribution="&copy; OpenStreetMap contributors"
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            {showAlerts &&
              alerts.map((a) => (
                <Circle
                  key={a.alert_id}
                  center={[a.lat, a.lon]}
                  radius={a.radius_km * 1000}
                  pathOptions={{ color: alertColor(a.severity), fillOpacity: 0.16, weight: 2 }}
                >
                  <Popup>
                    <strong>[{a.source}] {a.title}</strong>
                    <br />
                    {a.hazard_type} · {a.severity} · {a.summary}
                  </Popup>
                </Circle>
              ))}
            {showShelters &&
              shelters.map((s) => (
                <CircleMarker
                  key={s.shelter_id}
                  center={[s.lat, s.lon]}
                  radius={8}
                  pathOptions={{ color: "#3FBF8F", fillColor: "#3FBF8F", fillOpacity: 0.9 }}
                >
                  <Popup>
                    <strong>Shelter: {s.name}</strong>
                    <br />
                    Status: {s.status} ({s.occupied}/{s.capacity})
                    <br />
                    {s.supplies}
                  </Popup>
                </CircleMarker>
              ))}
            {showReports &&
              reports.map((r) => (
                <CircleMarker
                  key={r.report_id}
                  center={[r.lat, r.lon]}
                  radius={6}
                  pathOptions={{
                    color: r.report_type === "safe_checkin" ? "#4FA3D1" : "#E8A33D",
                    fillColor: r.report_type === "safe_checkin" ? "#4FA3D1" : "#E8A33D",
                    fillOpacity: 0.9,
                  }}
                >
                  <Popup>
                    <strong>{r.report_type.replace("_", " ")}</strong> {r.verified ? "(verified)" : ""}
                    <br />
                    {r.description}
                  </Popup>
                </CircleMarker>
              ))}
          </MapContainer>
        </div>

        <aside className="candidate-panel">
          <h2>{t(lang, "imSafeTitle")}</h2>
          <form onSubmit={handleReportSubmit} className="form-grid" style={{ marginTop: 8, marginBottom: 18 }}>
            <label className="field">
              <span>Type</span>
              <select value={repType} onChange={(e) => setRepType(e.target.value)}>
                <option value="safe_checkin">I am Safe (Check-in)</option>
                <option value="flood_depth">Flood Depth Observation</option>
                <option value="road_blocked">Road Blocked</option>
                <option value="power_out">Power / Telecom Outage</option>
                <option value="need_rescue">Need Immediate Assistance</option>
              </select>
            </label>
            <label className="field">
              <span>Alias (optional)</span>
              <input type="text" value={repAlias} onChange={(e) => setRepAlias(e.target.value)} placeholder="e.g. Asha" />
            </label>
            <label className="field">
              <span>Lat</span>
              <input type="number" step="0.0001" value={repLat} onChange={(e) => setRepLat(e.target.value)} />
            </label>
            <label className="field">
              <span>Lon</span>
              <input type="number" step="0.0001" value={repLon} onChange={(e) => setRepLon(e.target.value)} />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>Details</span>
              <input
                type="text"
                value={repDesc}
                onChange={(e) => setRepDesc(e.target.value)}
                placeholder="Safe at community hall / water knee-deep on main road"
                required
              />
            </label>
            <button type="submit" className="btn primary small" disabled={repBusy} style={{ gridColumn: "1 / -1" }}>
              {repBusy ? "Submitting…" : "Submit Report / Check-in"}
            </button>
          </form>

          <h2>{t(lang, "sheltersTitle")}</h2>
          {shelters.map((s) => {
            const pct = Math.min(100, Math.round((s.occupied / Math.max(1, s.capacity)) * 100));
            return (
              <div key={s.shelter_id} className="candidate-card" style={{ "--accent": "#3FBF8F" }}>
                <div className="candidate-card-head">
                  <strong>{s.name}</strong>
                  <span className="rank" style={{ marginLeft: "auto" }}>
                    {s.distance_km != null ? `${s.distance_km} km` : s.status}
                  </span>
                </div>
                <div className="bar-track" style={{ marginBottom: 6 }}>
                  <div className="bar-fill" style={{ width: `${pct}%` }} />
                </div>
                <p className="candidate-meta">
                  {s.occupied}/{s.capacity} occupied · {s.status} · {s.supplies}
                </p>
              </div>
            );
          })}

          {auth?.access_token && (
            <>
              <h2>{t(lang, "watchZonesTitle")}</h2>
              <form onSubmit={handleAddZone} className="form-grid" style={{ marginTop: 6, marginBottom: 10 }}>
                <label className="field">
                  <span>Zone name</span>
                  <input type="text" value={zoneName} onChange={(e) => setZoneName(e.target.value)} placeholder="Home / Family" required />
                </label>
                <label className="field">
                  <span>Radius (km)</span>
                  <input type="number" min="1" max="500" value={zoneRadius} onChange={(e) => setZoneRadius(e.target.value)} />
                </label>
                <button type="submit" className="btn small" style={{ gridColumn: "1 / -1" }}>
                  + Add Watch Zone
                </button>
              </form>
              <ul className="audit-log" style={{ borderTop: "none", marginTop: 0 }}>
                {zones.map((z) => (
                  <li key={z.zone_id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span>{z.name} ({z.radius_km} km)</span>
                    <button type="button" className="btn small ghost-danger" onClick={() => deleteWatchZone(z.zone_id).then(load)}>
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </aside>
      </div>
    </div>
  );
}
