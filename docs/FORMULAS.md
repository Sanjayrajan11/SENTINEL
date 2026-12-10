# SENTINEL Module B formulas

Every output carries its class: **observed** (from live sources), **assumption** (user-entered, the sample ships
"example assumption, replace with your own"), **scenario estimate** (money computed from assumptions), **inferred** (exposure
propagated through the dependency graph). Unknown inputs never become zero.

## Business Digital Twin and cascade (`graph.py`, `observe.py`)
Leaf states from live data: Statuspage component status (operational HEALTHY, degraded/partial DEGRADED, major_outage CRITICAL,
maintenance AT_RISK) worsened by open incidents naming the component (minor DEGRADED, major/critical CRITICAL).
Feed vendors (AWS, Azure, GCP, Slack): an open/recent event naming the component -> DEGRADED/CRITICAL, otherwise
NO_REPORTED_ISSUE (not proof of availability). Stale source -> UNKNOWN. No matching component on a status page -> UNKNOWN.
State order: HEALTHY < NO_REPORTED_ISSUE < UNKNOWN < AT_RISK < DEGRADED < CRITICAL.
- ALL (AND) node = worst child.  ANY (OR, redundancy) node = best child; if the best child is fine but another child is
  DEGRADED/CRITICAL -> AT_RISK (redundancy in use).
- Loops are reported by validation and cut during evaluation (node -> UNKNOWN). Shared dependencies are counted once
  (root causes are a set); every path from root cause to node is returned with its depth.

## Impact score 0-100 (`scoring.py`)
Weights: severity 30, exploitation 25, criticality 25, exposure 20. Factors 0..1:
severity = incident CRITICAL 1.0 / DEGRADED 0.6 / AT_RISK 0.3, or CVSS/10; exploitation = 0.6 + 0.4 x EPSS percentile
for a KEV CVE (1.0 if known ransomware use; EPSS missing -> 0.6); criticality = service criticality / 3; exposure = share of
client projects depending on the service. Not-applicable factor (exploitation for an outage) -> its weight is shared out
proportionally. Unknown factor -> no points, lower confidence. Severity unknown or confidence < 0.6 -> score suppressed.

## Patch Deadline Clock
days_left = CISA due date - today (IST). OVERDUE < 0, DUE_7D <= 7, DUE_14D <= 14, else OK. "Past due" means past the US
federal deadline; SENTINEL does not know whether the asset is patched.

## Scenario exposure (INR)
exposure = INR per hour (converted if entered in another currency) x affected fraction x hours. Label: scenario estimate.

## Counterfactual decision engine
R = INR/h x affected fraction; H = expected remaining outage (observed vendor median MTTR minus elapsed; then p90; else the
user default). cost(wait) = R x H; cost(option) = switching cost + R x (min(activation, H) + residual x max(H - activation, 0)).
Break-even H* = activation + switching cost / (R x (1 - residual)). Infeasible or unsafe options are excluded with a reason.
Sensitivity: every assumption x0.5 and x1.5; 'robust' only if the top choice never changes. Output is a recommendation with the
approval role and rollback steps; the engine never executes anything.

## Currency rule
Original amount + currency kept; INR conversion uses the official RBI/FBIL reference rate (date + source shown) when stored,
else the newest labelled non-official rate; no rate -> UNKNOWN.

## SLA recovery
Only officially published terms (`config/sla_catalog.yaml`, source URL + terms date). Monthly uptime = (month minutes -
downtime) / month minutes x 100, downtime = union of overlapping intervals, clipped to the month. Credit % from the tier table,
credit = tier % x monthly spend. Downtime basis is always stated: observed from public status feeds (proxy, not the vendor's
measurement) or user-entered. AWS feed has no start/end times -> UNKNOWN unless entered. Azure: tiers not verified from the
official document -> UNKNOWN. SaaS vendors with enterprise-only SLAs -> UNKNOWN unless the user enters a contract SLA.
Claim deadline: AWS = end of the second billing cycle after the incident; GCP = 60 days after eligibility (taken as month end).

## SQL analytics (`sql/analytics.sql`)
v_incident_facts (durations; open incidents measured to now UTC; feed events have none), v_vendor_mttr (mean/median/p90 via
percentile_cont), v_vendor_gaps (LAG), v_vendor_incident_daily (rolling 7/30-day SUM OVER), v_vendor_severity_mix (share via
window SUM), v_vendor_trust (history window stated; uptime UNKNOWN until continuous observation history exists),
v_kev_stack_matches (+ deadline clock), v_kev_weekly (rolling 4-week, running total), v_fx_latest.
