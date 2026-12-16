import React from "react";
import { Outlet, NavLink, Link } from "react-router-dom";

export default function App({ auth }) {
  return (
    <div className="shell">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true" />
          <div className="brand-text">
            <span className="brand-name">FloodRescue</span>
            <span className="brand-sub">Operator Console · Tier 1 MVP</span>
          </div>
        </div>
        <nav className="topnav" aria-label="Primary navigation">
          <NavLink to="/incidents" className={({ isActive }) => (isActive ? "active" : "")}>
            Incidents
          </NavLink>
          <NavLink to="/simulate" className={({ isActive }) => (isActive ? "active" : "")}>
            Send SOS
          </NavLink>
          {auth?.user ? (
            <NavLink to="/account" className={({ isActive }) => (isActive ? "active" : "")}>
              {auth.user.role}: {auth.user.email.split("@")[0]}
            </NavLink>
          ) : (
            <NavLink to="/login" className={({ isActive }) => (isActive ? "active" : "")}>
              Sign In
            </NavLink>
          )}
        </nav>
      </header>
      <main id="main-content" className="content" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="footer">
        <span>
          Synthetic / replayed data only · Section 0: no asset is ever auto-dispatched by this system.
        </span>{" "}
        · <Link to="/privacy">Privacy Policy</Link> · <Link to="/terms">Terms of Service</Link>
      </footer>
    </div>
  );
}
