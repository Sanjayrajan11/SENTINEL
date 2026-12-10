-- SENTINEL schema (Module A). Idempotent. All objects live in database 'sentinel' (default tablespace sentinel_ts on D:).
-- Rule: unknown is NOT zero. Missing values stay NULL; source health is tracked separately from data.

CREATE TABLE IF NOT EXISTS sources (
  source_id        text PRIMARY KEY,
  name             text NOT NULL,
  kind             text NOT NULL,              -- kev | nvd | epss | statuspage | slack | rss | gcp | fx | probe
  url              text NOT NULL,
  enabled          boolean NOT NULL DEFAULT true,
  expected_interval_min integer NOT NULL DEFAULT 15,
  cursor           text,                       -- source-specific incremental cursor
  last_hash        text,                       -- sha256 of last body (skip re-parse when unchanged)
  last_attempt_at  timestamptz,
  last_success_at  timestamptz,
  last_status      text,                       -- ok | error
  last_error       text,
  last_rows        integer,
  note             text
);

CREATE TABLE IF NOT EXISTS ingest_runs (
  run_id       bigserial PRIMARY KEY,
  started_at   timestamptz NOT NULL DEFAULT now(),
  finished_at  timestamptz,
  status       text,                           -- running | ok | partial | failed
  sources_ok   integer, sources_failed integer,
  host         text, notes text
);

CREATE TABLE IF NOT EXISTS source_fetch_log (
  id           bigserial PRIMARY KEY,
  run_id       bigint REFERENCES ingest_runs(run_id),
  source_id    text NOT NULL,
  fetched_at   timestamptz NOT NULL DEFAULT now(),
  http_status  integer, bytes bigint,
  rows_seen    integer, rows_new integer, rows_changed integer,
  duration_ms  integer, error text, note text
);
CREATE INDEX IF NOT EXISTS ix_fetchlog_src_time ON source_fetch_log(source_id, fetched_at DESC);

CREATE TABLE IF NOT EXISTS kev_entries (
  cve_id text PRIMARY KEY, vendor_project text, product text, vuln_name text,
  date_added date, short_description text, required_action text, due_date date,
  ransomware_use text, notes text, cwes text[],
  raw jsonb, row_hash text, first_seen_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_kev_added ON kev_entries(date_added DESC);
CREATE INDEX IF NOT EXISTS ix_kev_vendor ON kev_entries(vendor_project);

CREATE TABLE IF NOT EXISTS vulnerabilities (
  cve_id text PRIMARY KEY, published timestamptz, last_modified timestamptz, vuln_status text,
  description text, cvss_version text, cvss_score numeric(3,1), cvss_severity text, cvss_vector text, cwes text[],
  raw jsonb, row_hash text, first_seen_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_vuln_modified ON vulnerabilities(last_modified DESC);
CREATE INDEX IF NOT EXISTS ix_vuln_score ON vulnerabilities(cvss_score DESC);

CREATE TABLE IF NOT EXISTS epss_scores (
  cve_id text NOT NULL, score_date date NOT NULL, epss numeric(8,5), percentile numeric(8,5),
  retrieved_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (cve_id, score_date)
);

CREATE TABLE IF NOT EXISTS vendors (
  vendor_id text PRIMARY KEY, name text NOT NULL, category text, source_kind text, status_url text
);

CREATE TABLE IF NOT EXISTS vendor_status (
  vendor_id text PRIMARY KEY REFERENCES vendors(vendor_id),
  indicator text, description text, page_updated_at timestamptz, checked_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS vendor_components (
  vendor_id text NOT NULL REFERENCES vendors(vendor_id), component_id text NOT NULL,
  name text, status text, group_name text, updated_at timestamptz, checked_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (vendor_id, component_id)
);

CREATE TABLE IF NOT EXISTS vendor_incidents (
  vendor_id text NOT NULL REFERENCES vendors(vendor_id), incident_id text NOT NULL,
  title text, status text, impact text, started_at timestamptz, updated_at timestamptz, resolved_at timestamptz,
  url text, components text[], body text,
  raw jsonb, row_hash text, first_seen_at timestamptz NOT NULL DEFAULT now(), last_seen_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (vendor_id, incident_id)
);
CREATE INDEX IF NOT EXISTS ix_vinc_started ON vendor_incidents(started_at DESC);
CREATE INDEX IF NOT EXISTS ix_vinc_open ON vendor_incidents(vendor_id) WHERE resolved_at IS NULL;

CREATE TABLE IF NOT EXISTS fx_rates (
  rate_date date NOT NULL, base text NOT NULL, quote text NOT NULL, rate numeric(14,6) NOT NULL,
  source text NOT NULL, is_official_rbi_fbil boolean NOT NULL DEFAULT false, retrieved_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (rate_date, base, quote, source)
);

CREATE OR REPLACE VIEW v_source_health AS
SELECT s.source_id, s.name, s.kind, s.enabled, s.expected_interval_min,
       s.last_attempt_at, s.last_success_at, s.last_status, s.last_error, s.last_rows,
       round(extract(epoch FROM (now() - s.last_success_at))/60.0) AS minutes_since_success,
       CASE WHEN NOT s.enabled THEN 'DISABLED'
            WHEN s.last_success_at IS NULL THEN 'NEVER_SUCCEEDED'
            WHEN now() - s.last_success_at > make_interval(mins => s.expected_interval_min * 3) THEN 'STALE'
            WHEN s.last_status = 'error' THEN 'DEGRADED'
            ELSE 'OK' END AS health
FROM sources s;

CREATE OR REPLACE VIEW v_kev_enriched AS
SELECT k.cve_id, k.vendor_project, k.product, k.vuln_name, k.date_added, k.due_date, k.ransomware_use,
       v.cvss_score, v.cvss_severity, v.published,
       e.epss, e.percentile, e.score_date AS epss_date
FROM kev_entries k
LEFT JOIN vulnerabilities v USING (cve_id)
LEFT JOIN LATERAL (SELECT epss, percentile, score_date FROM epss_scores x WHERE x.cve_id = k.cve_id ORDER BY score_date DESC LIMIT 1) e ON true;

CREATE OR REPLACE VIEW v_open_incidents AS
SELECT i.*, v.name AS vendor_name FROM vendor_incidents i JOIN vendors v USING (vendor_id)
WHERE i.resolved_at IS NULL AND i.status <> 'feed_event' AND i.last_seen_at > now() - interval '2 hours';  -- RSS feed events have no resolve signal, so they are never counted as 'open'
