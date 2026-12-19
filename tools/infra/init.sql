-- Section 4 schema, copied exactly from project_brief.md, plus an
-- append-only audit_log table required by Section 9's audit checklist.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS "pgcrypto"; -- for gen_random_uuid()

CREATE TABLE incidents (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_hash varchar(128) NOT NULL,
  created_utc timestamptz NOT NULL DEFAULT now(),
  sos jsonb NOT NULL,
  geom geometry(Point, 4326),
  accuracy_m double precision,
  status varchar(32) DEFAULT 'new'
);

CREATE TABLE tiles (
  tile_id text PRIMARY KEY,
  sensor text,
  acquisition_utc timestamptz,
  bbox geometry(Polygon, 4326),
  resolution_m double precision,
  s3_url text
);

CREATE TABLE candidates (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  incident_id uuid REFERENCES incidents(id),
  geom geometry(Point, 4326),
  score double precision,
  uncertainty_m double precision,
  detection_json jsonb,
  crop_s3 text,
  created_utc timestamptz DEFAULT now()
);

CREATE INDEX ON incidents USING GIST (geom);
CREATE INDEX ON tiles USING GIST (bbox);
CREATE INDEX ON candidates USING GIST (geom);

-- Section 9: "Audit logs append-only (a Postgres table with no
-- UPDATE/DELETE grants is enough for T1)".
CREATE TABLE audit_log (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  incident_id uuid,
  candidate_id uuid,
  operator_id varchar(128),
  action varchar(32),
  detail jsonb,
  created_utc timestamptz NOT NULL DEFAULT now()
);
REVOKE UPDATE, DELETE ON audit_log FROM PUBLIC;

-- Auth, RBAC, session management, and relief-pledge verification tables
CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email varchar(255) UNIQUE NOT NULL,
  password_hash varchar(255) NOT NULL,
  role varchar(32) NOT NULL DEFAULT 'operator',
  encrypted_contact text,
  is_active boolean NOT NULL DEFAULT true,
  created_utc timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE user_sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid REFERENCES users(id) ON DELETE CASCADE NOT NULL,
  token_jti varchar(64) UNIQUE NOT NULL,
  csrf_token varchar(64) NOT NULL,
  expires_utc timestamptz NOT NULL,
  revoked boolean NOT NULL DEFAULT false,
  created_utc timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE donations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  reference_id varchar(128) UNIQUE NOT NULL,
  amount_cents integer NOT NULL,
  currency varchar(8) NOT NULL DEFAULT 'USD',
  provider varchar(32) NOT NULL,
  status varchar(32) NOT NULL DEFAULT 'verified',
  created_utc timestamptz NOT NULL DEFAULT now()
);

-- Query performance indexes
CREATE INDEX ix_incidents_status_created ON incidents (status, created_utc DESC);
CREATE INDEX ix_candidates_incident_score ON candidates (incident_id, score DESC);
CREATE INDEX ix_audit_incident_created ON audit_log (incident_id, created_utc DESC);
CREATE INDEX ix_sessions_jti ON user_sessions (token_jti);

-- Least-privilege application role (no DDL, no audit_log UPDATE/DELETE)
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'floodrescue_app') THEN
    CREATE ROLE floodrescue_app LOGIN PASSWORD 'floodrescue_app_change_me';
  END IF;
END $$;
GRANT USAGE ON SCHEMA public TO floodrescue_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON incidents, tiles, candidates, users, user_sessions, donations TO floodrescue_app;
GRANT SELECT, INSERT ON audit_log TO floodrescue_app;

-- Disaster management tables: watch zones, hazard alerts, shelters, citizen reports
CREATE TABLE watch_zones (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid REFERENCES users(id) ON DELETE CASCADE NOT NULL,
  name varchar(120) NOT NULL,
  lat double precision NOT NULL,
  lon double precision NOT NULL,
  radius_km double precision NOT NULL DEFAULT 15.0,
  min_severity varchar(24) NOT NULL DEFAULT 'moderate',
  created_utc timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE hazard_alerts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  source varchar(48) NOT NULL,
  hazard_type varchar(48) NOT NULL,
  severity varchar(24) NOT NULL,
  title varchar(200) NOT NULL,
  summary text NOT NULL,
  lat double precision NOT NULL,
  lon double precision NOT NULL,
  radius_km double precision NOT NULL DEFAULT 25.0,
  active boolean NOT NULL DEFAULT true,
  created_utc timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE shelters (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name varchar(160) NOT NULL,
  lat double precision NOT NULL,
  lon double precision NOT NULL,
  capacity integer NOT NULL DEFAULT 100,
  occupied integer NOT NULL DEFAULT 0,
  status varchar(32) NOT NULL DEFAULT 'open',
  supplies varchar(255),
  updated_utc timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE citizen_reports (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  report_type varchar(32) NOT NULL,
  lat double precision NOT NULL,
  lon double precision NOT NULL,
  severity varchar(24) NOT NULL DEFAULT 'moderate',
  description text NOT NULL,
  reporter_alias varchar(64),
  verified boolean NOT NULL DEFAULT false,
  created_utc timestamptz NOT NULL DEFAULT now()
);

GRANT SELECT, INSERT, UPDATE, DELETE ON watch_zones, hazard_alerts, shelters, citizen_reports TO floodrescue_app;
