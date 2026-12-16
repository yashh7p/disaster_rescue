import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { deleteAccount, getAuth, logout } from "../api.js";

export default function AccountPage({ onAuthChange }) {
  const navigate = useNavigate();
  const auth = getAuth();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  if (!auth?.user) {
    return (
      <div className="panel simulate">
        <h1>Account</h1>
        <p className="muted">You are not signed in.</p>
      </div>
    );
  }

  async function handleLogout() {
    await logout();
    onAuthChange?.(null);
    navigate("/login");
  }

  async function handleDelete() {
    setBusy(true);
    setError(null);
    try {
      await deleteAccount();
      onAuthChange?.(null);
      navigate("/login");
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <div className="panel simulate">
      <h1>Operator Account</h1>
      <p className="muted">Manage your active session, encrypted profile, or account deletion.</p>
      <dl className="score-breakdown" style={{ marginTop: 16 }}>
        <div className="score-row">
          <dt>Email</dt>
          <dd className="mono">{auth.user.email}</dd>
        </div>
        <div className="score-row">
          <dt>Role</dt>
          <dd className="mono">{auth.user.role}</dd>
        </div>
        <div className="score-row">
          <dt>Contact</dt>
          <dd className="mono">{auth.user.contact || "—"}</dd>
        </div>
      </dl>

      {error && <div className="error-banner" role="alert">{error}</div>}

      <div className="candidate-actions" style={{ marginTop: 20 }}>
        <button type="button" className="btn ghost" onClick={handleLogout}>
          Sign Out
        </button>
        {!confirming ? (
          <button type="button" className="btn ghost-danger" onClick={() => setConfirming(true)}>
            Delete Account
          </button>
        ) : (
          <button type="button" className="btn ghost-danger" disabled={busy} onClick={handleDelete}>
            {busy ? "Deleting…" : "Confirm Permanent Deletion"}
          </button>
        )}
      </div>
    </div>
  );
}
