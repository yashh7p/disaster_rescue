import React, { Suspense, lazy, useState } from "react";
import ReactDOM from "react-dom/client";
import { HashRouter, Routes, Route, Navigate } from "react-router-dom";
import App from "./App.jsx";
import { getAuth } from "./api.js";
import "./styles.css";

const IncidentsList = lazy(() => import("./pages/IncidentsList.jsx"));
const IncidentPage = lazy(() => import("./pages/IncidentPage.jsx"));
const SosSimulator = lazy(() => import("./pages/SosSimulator.jsx"));
const LoginPage = lazy(() => import("./pages/LoginPage.jsx"));
const AccountPage = lazy(() => import("./pages/AccountPage.jsx"));
const PrivacyPage = lazy(() => import("./pages/PrivacyPage.jsx"));
const TermsPage = lazy(() => import("./pages/TermsPage.jsx"));

function Root() {
  const [auth, setAuth] = useState(() => getAuth());

  return (
    <HashRouter>
      <Suspense fallback={<div className="panel"><p className="muted">Loading view…</p></div>}>
        <Routes>
          <Route path="/" element={<App auth={auth} />}>
            <Route index element={<Navigate to="/incidents" replace />} />
            <Route path="incidents" element={<IncidentsList />} />
            <Route path="simulate" element={<SosSimulator />} />
            <Route path="incident/:id" element={<IncidentPage />} />
            <Route path="login" element={<LoginPage onAuthChange={setAuth} />} />
            <Route path="account" element={<AccountPage onAuthChange={setAuth} />} />
            <Route path="privacy" element={<PrivacyPage />} />
            <Route path="terms" element={<TermsPage />} />
          </Route>
        </Routes>
      </Suspense>
    </HashRouter>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <Root />
  </React.StrictMode>
);
