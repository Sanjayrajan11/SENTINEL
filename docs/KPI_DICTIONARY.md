# KPI dictionary

| KPI | Definition / formula | Source | Class | Unknown handling |
|---|---|---|---|---|
| Client projects impacted | Clients whose cascade state is DEGRADED or CRITICAL | eng_node_state / pbi_blast | inferred from observed | UNKNOWN clients counted separately |
| Services impacted | Business services DEGRADED or CRITICAL | eng_node_state | inferred | - |
| Active vendor incidents | Unresolved, non-feed incidents seen in the last 2 h | v_incident_facts.is_open | observed | feed events never counted as open |
| Impact score (0-100) | 30 severity + 25 exploitation + 25 criticality + 20 exposure, NA weight shared out | scoring.py | inferred + assumption | severity unknown or confidence < 0.6 -> suppressed |
| MTTR median / p90 (h) | percentile_cont(0.5 / 0.9) of resolved unplanned incident durations | v_vendor_mttr | observed | quarantined timings excluded |
| Incidents 30 d | Unplanned incidents started in the last 30 days | v_vendor_trust | observed | history window shown |
| Uptime % | Not reported | - | - | UNKNOWN until continuous observation exists |
| KEV matches | KEV CVEs whose vendor = and product contains a stack software entry | v_kev_stack_matches | observed + assumption (stack) | - |
| Patch Deadline Clock | CISA due date - today (IST); OVERDUE / DUE_7D / DUE_14D / OK | v_kev_stack_matches | observed | no due date -> UNKNOWN |
| Scenario exposure (INR) | INR/h x affected fraction x hours | blast.py | scenario estimate | no rate or input -> UNKNOWN |
| Option cost (INR) | switching + R x (min(act,H) + residual x max(H-act,0)) | counterfactual.py, DAX | scenario estimate | unknown switching cost -> not ranked |
| Break-even hours | act + switching / (R x (1 - residual)) | counterfactual.py, DAX | scenario estimate | residual 1 or R 0 -> none |
| Monthly uptime (SLA) | (month min - downtime) / month min x 100; downtime = union of intervals | sla.py | observed proxy or user-entered | no times -> UNKNOWN |
| Estimated SLA credit (INR) | tier % x monthly spend, converted with dated rate | sla.py | scenario estimate | unpublished terms -> UNKNOWN |
| Sources healthy | Sources whose last success is within 3 x expected interval | v_source_health | observed | - |
| Quarantined timings | Incidents whose source resolution precedes start/publication | v_incident_quality | observed anomaly | excluded from MTTR |
