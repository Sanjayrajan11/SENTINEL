-- SENTINEL Module D: Power BI DirectQuery layer (star-style). Idempotent; applied by `engine.py --load-config`.
-- Read by the read-only role sentinel_report. Only new pbi_* views and asset/assumption tables; Module A tables untouched.

CREATE TABLE IF NOT EXISTS asset_svg (asset_key text PRIMARY KEY, kind text NOT NULL, item_key text NOT NULL, label text,
  data_uri text NOT NULL, svg_chars integer, loaded_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS cfg_cf_options (service_id text NOT NULL, option_id text NOT NULL, name text, kind text,
  activation_hours numeric, residual_fraction numeric, switching_amount numeric, switching_currency text, feasible boolean,
  safety_ok boolean, confidence numeric, approval_role text, label text, PRIMARY KEY (service_id, option_id));
CREATE TABLE IF NOT EXISTS cfg_exposure (service_id text PRIMARY KEY, amount numeric, currency text, affected_fraction numeric, label text);

-- Dimensions -----------------------------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW pbi_dim_date AS
SELECT d::date AS date_key, extract(year FROM d)::int AS year, extract(month FROM d)::int AS month_no,
       to_char(d, 'Mon YYYY') AS month_label, extract(isodow FROM d)::int AS weekday_no, to_char(d, 'Dy') AS weekday,
       date_trunc('week', d)::date AS week_start
FROM generate_series(date '2019-01-01', (now() AT TIME ZONE 'Asia/Kolkata')::date + 31, interval '1 day') d;

CREATE OR REPLACE VIEW pbi_dim_vendor AS
SELECT v.vendor_id, v.name AS vendor_name, v.category, 'provider_' || v.vendor_id AS provider_asset_key FROM vendors v;

CREATE OR REPLACE VIEW pbi_dim_node AS
SELECT node_id, name AS node_name, node_type, mode, vendor_id, criticality, sla_restore_hours FROM cfg_nodes;

CREATE OR REPLACE VIEW pbi_dim_state AS
SELECT * FROM (VALUES ('HEALTHY', 0, 'risk_healthy'), ('NO_REPORTED_ISSUE', 1, 'risk_healthy'), ('UNKNOWN', 2, 'risk_unknown'),
                      ('AT_RISK', 3, 'risk_degraded'), ('DEGRADED', 4, 'risk_degraded'), ('CRITICAL', 5, 'risk_critical'))
       AS t(state, state_rank, risk_asset_key);

CREATE OR REPLACE VIEW pbi_assets AS SELECT asset_key, kind, item_key, label, data_uri FROM asset_svg;

-- Facts ----------------------------------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW pbi_fact_incident AS
SELECT f.vendor_id, f.incident_id, f.title, coalesce(f.impact, 'unknown') AS impact, f.status, f.started_at, f.resolved_at,
       (f.started_at AT TIME ZONE 'Asia/Kolkata')::date AS start_date_key, f.is_open, f.is_maintenance, f.is_feed_event,
       f.severity_rank, f.duration_hours, f.duration_basis, f.start_basis, f.url
FROM v_incident_facts f;

-- Live vendor state for the provider/risk image switching (same rules as the engine: stale source -> UNKNOWN).
CREATE OR REPLACE VIEW pbi_vendor_live AS
WITH comp AS (
  SELECT vendor_id, max(CASE status WHEN 'major_outage' THEN 5 WHEN 'partial_outage' THEN 4 WHEN 'degraded_performance' THEN 4
                                   WHEN 'under_maintenance' THEN 3 WHEN 'operational' THEN 0 ELSE 2 END) AS r, count(*) AS n
  FROM vendor_components GROUP BY vendor_id),
src AS (
  SELECT CASE source_id WHEN 'slack_status' THEN 'slack' WHEN 'aws_rss' THEN 'aws' WHEN 'azure_rss' THEN 'azure'
              WHEN 'gcp_incidents' THEN 'gcp' ELSE replace(source_id, 'sp_', '') END AS vendor_id, health, last_success_at
  FROM v_source_health WHERE source_id LIKE 'sp_%' OR source_id IN ('slack_status','aws_rss','azure_rss','gcp_incidents')),
opn AS (SELECT vendor_id, count(*) AS open_n, max(severity_rank) AS worst, bool_or(severity_rank IS NULL) AS unknown_sev
        FROM v_incident_facts WHERE is_open GROUP BY vendor_id)
SELECT v.vendor_id, v.name AS vendor_name, s.health AS source_health, s.last_success_at, coalesce(o.open_n, 0) AS open_incidents,
       CASE WHEN s.health IS DISTINCT FROM 'OK' THEN 'UNKNOWN'
            WHEN c.r = 5 OR o.worst >= 2 THEN 'CRITICAL'
            WHEN c.r = 4 OR o.worst = 1 OR o.unknown_sev THEN 'DEGRADED'      -- open incident of unknown severity: reported issue, never 'no issue'
            WHEN c.r = 3 OR o.open_n > 0 THEN 'AT_RISK'                        -- only informational (severity 0) incidents open
            WHEN c.n IS NULL THEN 'NO_REPORTED_ISSUE'
            ELSE 'HEALTHY' END AS live_state,
       'provider_' || v.vendor_id AS provider_asset_key
FROM vendors v LEFT JOIN comp c USING (vendor_id) LEFT JOIN src s USING (vendor_id) LEFT JOIN opn o USING (vendor_id);

CREATE OR REPLACE VIEW pbi_fact_kev AS
SELECT m.*, (m.date_added) AS added_date_key, s.score AS impact_score, s.status AS score_status
FROM v_kev_stack_matches m
LEFT JOIN v_eng_scores_latest s ON s.item_type = 'kev' AND s.item_id = m.cve_id AND s.service_id = m.service_id;

CREATE OR REPLACE VIEW pbi_node_state AS
SELECT n.node_id, d.node_name, d.node_type, n.state, n.classification, n.depth, n.redundancy_in_use,
       array_to_string(n.cause_leaves, ', ') AS root_causes, array_to_string(n.unknown_leaves, ', ') AS unknown_inputs,
       st.state_rank, st.risk_asset_key, r.run_at AS computed_at
FROM v_eng_node_state_latest n JOIN v_eng_latest r USING (eng_run_id)
LEFT JOIN pbi_dim_node d USING (node_id) LEFT JOIN pbi_dim_state st ON st.state = n.state;

CREATE OR REPLACE VIEW pbi_blast AS
SELECT b.client_id, d.node_name AS client_name, b.state, array_to_string(b.affected_services, ', ') AS affected_services,
       array_to_string(b.root_causes, ', ') AS root_causes, b.elapsed_hours, b.hours_to_sla_breach, d.sla_restore_hours,
       b.detail->>'classification' AS classification
FROM v_eng_blast_latest b LEFT JOIN pbi_dim_node d ON d.node_id = b.client_id;

CREATE OR REPLACE VIEW pbi_decision_ranking AS
SELECT d.service_id, (r->>'rank')::int AS rank, r->>'id' AS option_id, r->>'name' AS option_name,
       (r->>'est_total_cost_inr')::numeric AS est_total_cost_inr, (r->>'break_even_hours')::numeric AS break_even_hours,
       (d.detail->'inputs'->>'expected_remaining_hours')::numeric AS expected_hours, d.detail->'inputs'->>'hours_basis' AS hours_basis,
       d.detail->>'reason' AS reason, d.robust, 'scenario estimate' AS label
FROM v_eng_decisions_latest d, jsonb_array_elements(d.detail->'ranking') r;

CREATE OR REPLACE VIEW pbi_sla AS
SELECT s.sla_id, s.month, s.status, s.uptime_pct, s.credit_pct, s.credit_inr, s.detail->>'eligibility' AS eligibility,
       s.detail->>'claim_deadline' AS claim_deadline, s.detail->>'downtime_basis' AS downtime_basis,
       coalesce(s.detail->>'reason', '') AS reason, c.vendor_id, c.service, c.source_url, 'scenario estimate' AS label
FROM v_eng_sla_latest s LEFT JOIN cfg_sla_catalog c USING (sla_id);

CREATE OR REPLACE VIEW pbi_recommendations AS SELECT seq, rec_type, priority, text FROM v_eng_recs_latest;

CREATE OR REPLACE VIEW pbi_source_health AS
SELECT h.source_id, h.name, h.kind, h.health, h.last_success_at, h.minutes_since_success, h.last_rows, h.last_error,
       h.expected_interval_min FROM v_source_health h;

CREATE OR REPLACE VIEW pbi_ingest_runs AS
SELECT run_id, started_at, finished_at, status, sources_ok, sources_failed,
       extract(epoch FROM (finished_at - started_at))::int AS duration_s, (started_at AT TIME ZONE 'Asia/Kolkata')::date AS run_date_key
FROM ingest_runs;

CREATE OR REPLACE VIEW pbi_cf_options AS
SELECT o.*, e.amount AS exposure_amount, e.currency AS exposure_currency, e.affected_fraction,
       (SELECT rate FROM v_fx_latest WHERE base = o.switching_currency) AS switching_fx_rate,
       (SELECT rate FROM v_fx_latest WHERE base = e.currency) AS exposure_fx_rate
FROM cfg_cf_options o LEFT JOIN cfg_exposure e USING (service_id);

-- One-row KPI view for cards (same numbers the Streamlit Today page shows from the same tables).
CREATE OR REPLACE VIEW pbi_kpi AS
SELECT (SELECT count(*) FROM pbi_blast WHERE state IN ('DEGRADED','CRITICAL')) AS clients_impacted,
       (SELECT count(*) FROM cfg_nodes WHERE node_type = 'client') AS clients_total,
       (SELECT count(*) FROM pbi_node_state WHERE node_type = 'service' AND state IN ('DEGRADED','CRITICAL')) AS services_impacted,
       (SELECT count(*) FROM v_incident_facts WHERE is_open) AS active_incidents,
       (SELECT count(*) FROM v_kev_stack_matches) AS kev_matches,
       (SELECT count(*) FROM v_kev_stack_matches WHERE date_added >= (now() AT TIME ZONE 'Asia/Kolkata')::date - 30) AS kev_added_30d,
       (SELECT count(*) FILTER (WHERE health = 'OK') FROM v_source_health) AS sources_ok,
       (SELECT count(*) FROM v_source_health) AS sources_total,
       (SELECT max(finished_at) FROM ingest_runs WHERE status IN ('ok','partial')) AS last_ingest_at,
       (SELECT max(run_at) FROM eng_runs) AS last_engine_at,
       now() AS queried_at;

-- MTTR per vendor, pre-aggregated in SQL (median/p90 are not DirectQuery-foldable DAX functions on PostgreSQL).
CREATE OR REPLACE VIEW pbi_vendor_mttr AS
SELECT t.vendor_id, t.incidents_30d, t.open_now, t.history_days, t.history_quality, t.uptime_status,
       m.resolved_incidents, m.mttr_median_hours, m.mttr_p90_hours, m.durations_from_publication_time
FROM v_vendor_trust t LEFT JOIN v_vendor_mttr m USING (vendor_id);
