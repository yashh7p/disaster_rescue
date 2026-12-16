import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { login, register } from "../api.js";

export default function LoginPage({ onAuthChange }) {
  const navigate = useNavigate();
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("operator@floodrescue.local");
  const [password, setPassword] = useState("FloodRescue!2026");
  const [role, setRole] = useState("operator");
  const [contact, setContact] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!email.includes("@")) {
      setError("Please enter a valid email address.");
      return;
    }
    if (password.length < 8 && mode === "register") {
      setError("Password must be at least 8 characters.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const data =
        mode === "login"
          ? await login(email, password)
          : await register(email, password, role, contact);
      onAuthChange?.(data);
      navigate("/incidents");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="panel simulate" role="region" aria-labelledby="auth-heading">
      <h1 id="auth-heading">{mode === "login" ? "Operator Sign In" : "Register Operator"}</h1>
      <p className="muted">
        Role-based access control protects incident triage, verification, and audit logs.
      </p>

      <div className="filter-bar" style={{ marginTop: 12 }}>
        <button
          type="button"
          className={`filter-pill ${mode === "login" ? "active" : ""}`}
          onClick={() => { setMode("login"); setError(null); }}
        >
          Sign In
        </button>
        <button
          type="button"
          className={`filter-pill ${mode === "register" ? "active" : ""}`}
          onClick={() => { setMode("register"); setEmail(""); setPassword(""); setError(null); }}
        >
          Create Account
        </button>
      </div>

      <form onSubmit={handleSubmit} className="form-grid" noValidate>
        <label className="field" style={{ gridColumn: "1 / -1" }}>
          <span>Email</span>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoComplete="email"
          />
        </label>

        <label className="field" style={{ gridColumn: "1 / -1" }}>
          <span>Password</span>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={mode === "register" ? 8 : 1}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
          />
        </label>

        {mode === "register" && (
          <>
            <label className="field">
              <span>Role</span>
              <select value={role} onChange={(e) => setRole(e.target.value)}>
                <option value="operator">operator</option>
                <option value="viewer">viewer (read-only)</option>
              </select>
            </label>
            <label className="field">
              <span>Contact (encrypted at rest)</span>
              <input
                type="text"
                placeholder="+91-..."
                value={contact}
                onChange={(e) => setContact(e.target.value)}
              />
            </label>
          </>
        )}

        {error && (
          <div className="error-banner" role="alert">
            {error}
          </div>
        )}

        <button className="btn primary" type="submit" disabled={busy} style={{ gridColumn: "1 / -1" }}>
          {busy ? "Authenticating…" : mode === "login" ? "Sign In" : "Create Account"}
        </button>
      </form>
    </div>
  );
}
