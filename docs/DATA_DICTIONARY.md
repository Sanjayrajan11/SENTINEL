# Data dictionary (database `sentinel`, tablespace on D:)

Module A (observed): `sources`, `ingest_runs`, `source_fetch_log`, `kev_entries`, `vulnerabilities`, `epss_scores`, `vendors`,
`vendor_status`, `vendor_components`, `vendor_incidents` (raw payload kept as jsonb, row_hash for idempotent upsert), `fx_rates`
(FBIL via RBI flagged official; ECB labelled fallback). Views: `v_source_health`, `v_kev_enriched`, `v_open_incidents`.

Module B: config `cfg_meta`, `cfg_nodes`, `cfg_edges`, `cfg_software`, `cfg_sla_catalog`; engine snapshots `eng_runs`,
`eng_node_state`, `eng_blast_radius`, `eng_impact_scores`, `eng_decisions`, `eng_sla_credits`, `eng_recommendations`;
`decision_log` (human approvals, never executed). Views: `v_incident_facts`, `v_incident_quality`, `v_vendor_mttr`, `v_vendor_gaps`,
`v_vendor_incident_daily`, `v_vendor_severity_mix`, `v_vendor_trust`, `v_kev_stack_matches`, `v_kev_weekly`, `v_fx_latest`, `v_eng_*_latest`.

Module D: `asset_svg`, `cfg_cf_options`, `cfg_exposure`; Power BI views `pbi_*` (see sql/powerbi.sql).

Timestamps: timestamptz (UTC stored, IST shown). Money: amount + currency kept; INR via dated rate. Unknown = NULL, never 0.
