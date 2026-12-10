-- SENTINEL Module B analytics. Idempotent; applied by `engine.py --load-config`, never by the 15-minute ingest.
-- Only adds new cfg_* / eng_* tables and v_* views; never alters Module A tables.

-- ---------------------------------------------------------------- configuration (loaded from config/*.yaml)
CREATE TABLE IF NOT EXISTS cfg_meta (k text PRIMARY KEY, v text, loaded_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS cfg_nodes (
  node_id text PRIMARY KEY, name text NOT NULL, node_type text NOT NULL,   -- component | node | service | client
  mode text NOT NULL, vendor_id text, criticality smallint, sla_restore_hours numeric, match_patterns text[]);
CREATE TABLE IF NOT EXISTS cfg_edges (parent_id text NOT NULL, child_id text NOT NULL, PRIMARY KEY (parent_id, child_id));
CREATE TABLE IF NOT EXISTS cfg_software (service_id text NOT NULL, vendor text NOT NULL, product text NOT NULL, PRIMARY KEY (service_id, vendor, product));
CREATE TABLE IF NOT EXISTS cfg_sla_catalog (sla_id text PRIMARY KEY, vendor_id text, service text, status text NOT NULL,
  commitment_pct numeric, tiers jsonb, claim_window jsonb, source_url text, terms_dated text, note text);

-- ---------------------------------------------------------------- engine outputs (append-only snapshots)
CREATE TABLE IF NOT EXISTS eng_runs (eng_run_id bigserial PRIMARY KEY, run_at timestamptz NOT NULL DEFAULT now(),
  data_status text, config_label text, summary jsonb);
CREATE TABLE IF NOT EXISTS eng_node_state (eng_run_id bigint REFERENCES eng_runs, node_id text, node_type text, state text,
  classification text, depth int, redundancy_in_use boolean, cause_leaves text[], unknown_leaves text[], evidence jsonb,
  PRIMARY KEY (eng_run_id, node_id));
CREATE TABLE IF NOT EXISTS eng_blast_radius (eng_run_id bigint REFERENCES eng_runs, client_id text, state text,
  affected_services text[], root_causes text[], elapsed_hours numeric, hours_to_sla_breach numeric, detail jsonb,
  PRIMARY KEY (eng_run_id, client_id));
CREATE TABLE IF NOT EXISTS eng_impact_scores (eng_run_id bigint REFERENCES eng_runs, item_type text, item_id text, service_id text,
  score numeric, confidence numeric, status text, contributions jsonb, PRIMARY KEY (eng_run_id, item_type, item_id, service_id));
CREATE TABLE IF NOT EXISTS eng_decisions (eng_run_id bigint REFERENCES eng_runs, service_id text, top_option text,
  robust boolean, detail jsonb, PRIMARY KEY (eng_run_id, service_id));
CREATE TABLE IF NOT EXISTS eng_sla_credits (eng_run_id bigint REFERENCES eng_runs, sla_id text, month text, status text,
  uptime_pct numeric, credit_pct numeric, credit_inr numeric, detail jsonb, PRIMARY KEY (eng_run_id, sla_id, month));
CREATE TABLE IF NOT EXISTS eng_recommendations (eng_run_id bigint REFERENCES eng_runs, seq int, rec_type text, priority text,
  text text, detail jsonb, PRIMARY KEY (eng_run_id, seq));
-- Human decisions are recorded here by the UI (Module C). The engine never executes an option.
CREATE TABLE IF NOT EXISTS decision_log (id bigserial PRIMARY KEY, decided_at timestamptz NOT NULL DEFAULT now(),
  service_id text NOT NULL, option_id text NOT NULL, approved_by text NOT NULL, approver_role text, rationale text,
  rollback_steps jsonb, eng_run_id bigint);

-- ---------------------------------------------------------------- incident facts
-- RSS feed events have no start/end, so they get no duration and are never "open".
-- start_basis: some feeds publish no start time (e.g. the OpenAI status feed has no started_at); then started_at holds the
-- PUBLICATION time. If the source's resolution time is earlier than that, the incident was posted retroactively: the duration
-- is UNKNOWN (quarantined, listed in v_incident_quality) - never negative, never zero.
-- New columns are appended at the END so CREATE OR REPLACE VIEW can upgrade an existing installation.
CREATE OR REPLACE VIEW v_incident_facts AS
SELECT i.vendor_id, i.incident_id, i.title, lower(i.impact) AS impact, i.status, i.started_at, i.resolved_at, i.url,
       (i.status = 'feed_event') AS is_feed_event,
       (lower(coalesce(i.impact,'')) = 'maintenance') AS is_maintenance,
       (i.resolved_at IS NULL AND i.status <> 'feed_event' AND i.last_seen_at > now() - interval '2 hours') AS is_open,
       CASE lower(i.impact) WHEN 'critical' THEN 3 WHEN 'major' THEN 2 WHEN 'high' THEN 3 WHEN 'medium' THEN 2
                            WHEN 'minor' THEN 1 WHEN 'low' THEN 1 WHEN 'none' THEN 0 END AS severity_rank,
       CASE WHEN i.status = 'feed_event' OR i.started_at IS NULL THEN NULL
            WHEN i.resolved_at IS NOT NULL AND i.resolved_at < i.started_at THEN NULL
            WHEN i.resolved_at IS NOT NULL THEN extract(epoch FROM (i.resolved_at - i.started_at)) / 3600.0
            WHEN i.started_at > now() THEN NULL
            WHEN i.last_seen_at > now() - interval '2 hours' THEN extract(epoch FROM (now() - i.started_at)) / 3600.0
       END AS duration_hours,
       CASE WHEN i.status = 'feed_event' THEN 'no duration (feed event)'
            WHEN i.started_at IS NULL THEN 'UNKNOWN: no start or publication time'
            WHEN i.resolved_at IS NOT NULL AND i.resolved_at < i.started_at
                 THEN 'UNKNOWN: source resolution time precedes its start/publication time (posted retroactively) - quarantined'
            WHEN i.resolved_at IS NOT NULL THEN 'resolved'
            WHEN i.started_at > now() THEN 'UNKNOWN: start time is in the future'
            WHEN i.last_seen_at > now() - interval '2 hours' THEN 'open: measured to now (UTC)'
            ELSE 'unresolved but no longer listed: duration UNKNOWN' END AS duration_basis,
       CASE WHEN i.status = 'feed_event' THEN 'feed publication time'
            WHEN i.raw ? 'begin' THEN 'source start (begin)'
            WHEN i.raw ? 'started_at' AND i.raw->>'started_at' IS NOT NULL THEN 'source start (started_at)'
            WHEN i.raw ? 'date_created' THEN 'publication time (date_created; start not published)'
            ELSE 'publication time (created_at; start not published)' END AS start_basis
FROM vendor_incidents i;

-- Incidents whose source timestamps cannot give a duration. Raw source values are shown so each row can be traced.
CREATE OR REPLACE VIEW v_incident_quality AS
SELECT f.vendor_id, f.incident_id, f.title, f.start_basis, f.duration_basis,
       i.raw->>'started_at' AS raw_started_at, i.raw->>'created_at' AS raw_created_at, i.raw->>'resolved_at' AS raw_resolved_at,
       i.started_at, i.resolved_at, i.url
FROM v_incident_facts f JOIN vendor_incidents i USING (vendor_id, incident_id)
WHERE f.duration_basis LIKE 'UNKNOWN%';

-- MTTR per vendor from resolved, unplanned incidents with a valid duration.
CREATE OR REPLACE VIEW v_vendor_mttr AS
SELECT vendor_id,
       count(*) AS resolved_incidents,
       round(avg(duration_hours)::numeric, 2) AS mttr_mean_hours,
       round((percentile_cont(0.5) WITHIN GROUP (ORDER BY duration_hours))::numeric, 2) AS mttr_median_hours,
       round((percentile_cont(0.9) WITHIN GROUP (ORDER BY duration_hours))::numeric, 2) AS mttr_p90_hours,
       min(started_at) AS window_start, max(started_at) AS window_end,
       count(*) FILTER (WHERE start_basis LIKE 'publication%') AS durations_from_publication_time
FROM v_incident_facts
WHERE resolved_at IS NOT NULL AND NOT is_maintenance AND duration_hours IS NOT NULL
GROUP BY vendor_id;

-- Time between consecutive incidents (window function LAG).
CREATE OR REPLACE VIEW v_vendor_gaps AS
SELECT vendor_id, incident_id, started_at,
       extract(epoch FROM (started_at - lag(started_at) OVER (PARTITION BY vendor_id ORDER BY started_at))) / 3600.0 AS hours_since_previous,
       row_number() OVER (PARTITION BY vendor_id ORDER BY started_at DESC) AS recency_rank
FROM v_incident_facts WHERE started_at IS NOT NULL AND NOT is_maintenance;

-- Daily incident counts with rolling 7 / 30 day sums (zero-filled only INSIDE each vendor's observed window).
CREATE OR REPLACE VIEW v_vendor_incident_daily AS
WITH win AS (
  SELECT vendor_id, min(started_at)::date AS d0 FROM v_incident_facts WHERE started_at IS NOT NULL GROUP BY vendor_id),
days AS (
  SELECT w.vendor_id, gs::date AS day FROM win w, generate_series(w.d0, (now() AT TIME ZONE 'UTC')::date, interval '1 day') gs),
cnt AS (
  SELECT vendor_id, started_at::date AS day, count(*) AS n FROM v_incident_facts
  WHERE started_at IS NOT NULL AND NOT is_maintenance GROUP BY 1, 2)
SELECT d.vendor_id, d.day, coalesce(c.n, 0) AS incidents,
       sum(coalesce(c.n, 0)) OVER (PARTITION BY d.vendor_id ORDER BY d.day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS rolling_7d,
       sum(coalesce(c.n, 0)) OVER (PARTITION BY d.vendor_id ORDER BY d.day ROWS BETWEEN 29 PRECEDING AND CURRENT ROW) AS rolling_30d,
       count(*) OVER (PARTITION BY d.vendor_id ORDER BY d.day ROWS BETWEEN 29 PRECEDING AND CURRENT ROW) AS days_in_30d_window
FROM days d LEFT JOIN cnt c USING (vendor_id, day);

-- Severity mix with share of each vendor's total (window SUM).
CREATE OR REPLACE VIEW v_vendor_severity_mix AS
SELECT vendor_id, coalesce(impact, 'unknown') AS impact, count(*) AS incidents,
       round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY vendor_id), 1) AS pct_of_vendor
FROM v_incident_facts WHERE NOT is_maintenance GROUP BY 1, 2;

-- Vendor Trust: history window is always stated; uptime % is UNKNOWN because SENTINEL does not yet hold a
-- continuous per-component observation history (status APIs return only recent incidents).
CREATE OR REPLACE VIEW v_vendor_trust AS
WITH src AS (
  SELECT v.vendor_id, bool_and(h.health = 'OK') AS source_ok, max(h.last_success_at) AS last_success_at
  FROM vendors v LEFT JOIN sources s ON
       (s.source_id = 'sp_' || v.vendor_id OR s.source_id = v.vendor_id || '_status' OR s.source_id = v.vendor_id || '_rss'
        OR s.source_id = v.vendor_id || '_incidents')
  LEFT JOIN v_source_health h ON h.source_id = s.source_id GROUP BY v.vendor_id),
f AS (
  SELECT vendor_id, count(*) AS incidents_total,
         count(*) FILTER (WHERE started_at > now() - interval '30 days') AS incidents_30d,
         count(*) FILTER (WHERE is_open) AS open_now,
         count(*) FILTER (WHERE severity_rank >= 2) AS major_or_worse,
         min(started_at) AS history_from, max(started_at) AS history_to,
         bool_or(is_feed_event) AS feed_only_events
  FROM v_incident_facts WHERE NOT is_maintenance GROUP BY vendor_id)
SELECT v.vendor_id, v.name, v.category, src.source_ok, src.last_success_at,
       coalesce(f.incidents_total, 0) AS incidents_total, coalesce(f.incidents_30d, 0) AS incidents_30d,
       coalesce(f.open_now, 0) AS open_now, f.major_or_worse, f.history_from, f.history_to,
       round(extract(epoch FROM (now() - f.history_from)) / 86400.0) AS history_days,
       m.mttr_median_hours, m.mttr_p90_hours, m.resolved_incidents,
       CASE WHEN src.source_ok IS NOT TRUE THEN 'UNKNOWN: source not healthy'
            WHEN f.history_from IS NULL THEN 'UNKNOWN: no incident history returned'
            WHEN f.history_to < now() - interval '180 days' THEN 'LIMITED: status API returns only old incidents'
            WHEN m.resolved_incidents IS NULL OR m.resolved_incidents < 5 THEN 'LIMITED: fewer than 5 resolved incidents'
            ELSE 'ADEQUATE for MTTR/frequency' END AS history_quality,
       NULL::numeric AS uptime_pct,
       'UNKNOWN: no continuous component observation history yet' AS uptime_status
FROM vendors v LEFT JOIN src USING (vendor_id) LEFT JOIN f USING (vendor_id) LEFT JOIN v_vendor_mttr m USING (vendor_id);

-- ---------------------------------------------------------------- KEV vs configured stack
CREATE OR REPLACE VIEW v_kev_stack_matches AS
SELECT s.service_id, n.name AS service_name, n.criticality, k.cve_id, k.vendor_project, k.product, k.vuln_name,
       k.date_added, k.due_date, k.ransomware_use, k.required_action,
       v.cvss_score, v.cvss_severity, v.cvss_version, e.epss, e.percentile AS epss_percentile,
       (k.due_date - (now() AT TIME ZONE 'Asia/Kolkata')::date) AS days_left,
       CASE WHEN k.due_date IS NULL THEN 'UNKNOWN'
            WHEN k.due_date < (now() AT TIME ZONE 'Asia/Kolkata')::date THEN 'OVERDUE'
            WHEN k.due_date - (now() AT TIME ZONE 'Asia/Kolkata')::date <= 7 THEN 'DUE_7D'
            WHEN k.due_date - (now() AT TIME ZONE 'Asia/Kolkata')::date <= 14 THEN 'DUE_14D' ELSE 'OK' END AS clock_status
FROM cfg_software s
JOIN kev_entries k ON lower(k.vendor_project) = lower(s.vendor) AND k.product ILIKE '%' || s.product || '%'
JOIN cfg_nodes n ON n.node_id = s.service_id
LEFT JOIN vulnerabilities v ON v.cve_id = k.cve_id
LEFT JOIN LATERAL (SELECT epss, percentile FROM epss_scores x WHERE x.cve_id = k.cve_id ORDER BY score_date DESC LIMIT 1) e ON true;

-- Weekly KEV additions with 4-week rolling sum and running total.
CREATE OR REPLACE VIEW v_kev_weekly AS
WITH w AS (SELECT date_trunc('week', date_added)::date AS week, count(*) AS added
           FROM kev_entries WHERE date_added IS NOT NULL GROUP BY 1)
SELECT week, added,
       sum(added) OVER (ORDER BY week ROWS BETWEEN 3 PRECEDING AND CURRENT ROW) AS rolling_4w,
       sum(added) OVER (ORDER BY week) AS running_total
FROM w;

-- Best available INR rate per currency: official RBI/FBIL first, then newest.
CREATE OR REPLACE VIEW v_fx_latest AS
SELECT DISTINCT ON (base) base, quote, rate, rate_date, source, is_official_rbi_fbil
FROM fx_rates WHERE quote = 'INR' ORDER BY base, is_official_rbi_fbil DESC, rate_date DESC;

-- ---------------------------------------------------------------- latest engine snapshot helpers
CREATE OR REPLACE VIEW v_eng_latest AS SELECT * FROM eng_runs ORDER BY eng_run_id DESC LIMIT 1;
CREATE OR REPLACE VIEW v_eng_node_state_latest AS SELECT s.* FROM eng_node_state s JOIN v_eng_latest l USING (eng_run_id);
CREATE OR REPLACE VIEW v_eng_blast_latest AS SELECT b.* FROM eng_blast_radius b JOIN v_eng_latest l USING (eng_run_id);
CREATE OR REPLACE VIEW v_eng_scores_latest AS SELECT s.* FROM eng_impact_scores s JOIN v_eng_latest l USING (eng_run_id);
CREATE OR REPLACE VIEW v_eng_decisions_latest AS SELECT d.* FROM eng_decisions d JOIN v_eng_latest l USING (eng_run_id);
CREATE OR REPLACE VIEW v_eng_sla_latest AS SELECT s.* FROM eng_sla_credits s JOIN v_eng_latest l USING (eng_run_id);
CREATE OR REPLACE VIEW v_eng_recs_latest AS SELECT r.* FROM eng_recommendations r JOIN v_eng_latest l USING (eng_run_id);
