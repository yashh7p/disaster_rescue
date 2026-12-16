import React from "react";

export default function PrivacyPage() {
  return (
    <article className="panel" style={{ maxWidth: 820, margin: "0 auto" }}>
      <h1>Privacy Policy</h1>
      <p className="muted">Section 0 Privacy-First &amp; Data Minimization</p>
      <p>
        FloodRescue processes SOS distress signals only when <code>consent_flag</code> is explicitly{" "}
        <code>true</code>. User identifiers are hashed (<code>user_hash</code>) prior to ingestion,
        and optional operator contact fields are encrypted at rest.
      </p>
      <p>
        Operators may permanently delete and anonymize their account at any time from the{" "}
        <strong>Account</strong> page. Append-only audit logs retain non-PII action records for
        accountability.
      </p>
    </article>
  );
}
