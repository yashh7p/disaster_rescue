import React from "react";

export default function TermsPage() {
  return (
    <article className="panel" style={{ maxWidth: 820, margin: "0 auto" }}>
      <h1>Terms of Service</h1>
      <p className="muted">Tier 1 Academic MVP · Human-in-the-Loop</p>
      <p>
        FloodRescue is an academic decision-support prototype. Satellite and UAV detections have
        physical resolution limits and may miss individuals under foliage or structures.
      </p>
      <p>
        No rescue asset is ever dispatched automatically by this software. All candidate locations
        require explicit human verification and external agency authorization.
      </p>
    </article>
  );
}
