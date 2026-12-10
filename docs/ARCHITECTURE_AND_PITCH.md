# SENTINEL - architecture, benefits, demo and interview notes

## Architecture (two delivery paths, one engine)
1. Public sources -> `src/ingest.py` (Task Scheduler every 15 min) -> PostgreSQL 17 -> `src/engine.py` snapshot -> read-only role `sentinel_report` -> Power BI DirectQuery (1-minute auto page refresh) and the laptop Streamlit app.
2. Streamlit Community Cloud: the same adapters (`src/live_fetch.py`, 15 sources) fetch live with no database. Refresh window chosen in the sidebar; one fetch per window for all visitors; last good snapshot kept if a refetch fails.
3. Engine: dependency graph (AND/OR redundancy, loops) -> impact score -> blast radius -> counterfactual cost -> SLA credit.

## Business benefits
- Turns a vendor outage or exploited CVE into "which clients, which SLA, what to do, what waiting costs" in one screen.
- Every figure labelled observed / assumption / scenario; unknown is never shown as zero.
- Decision support only: nothing is executed automatically; fallbacks need a named approver.

## Demo script (5 minutes)
1. Today: KPIs, 3D digital twin - rotate, focus "Payments", read upstream/downstream.
2. Sidebar what-if: fail one component - watch the cascade in the 3D view reach clients (labelled SCENARIO).
3. Client Blast Radius: SLA stems, drafted client message.
4. Vulnerabilities: filters, 3D landscape (CVSS x EPSS x days to deadline), known ransomware markers.
5. Decision Engine: change hourly exposure and outage hours; the 3D surface shows where fallback beats waiting; break-even.
6. SLA Recovery: credit tier and INR figure, claim deadline.
7. Data Health: source table, refresh policy, 15 vs 16 explanation. Then show Power BI (live DirectQuery, 1-min refresh).

## Interview explanation (60 seconds)
"SENTINEL links public vendor-status and vulnerability feeds to a model of a company's services and clients. It ingests every 15 minutes into PostgreSQL, computes which client SLAs are exposed, and compares wait vs fallback options by transparent cost. I delivered it as a read-only Power BI DirectQuery command centre and a public Streamlit app with interactive 3D views. I tested it with 73 automated tests and hand-calculated checks, and the docs list what is observed versus assumed."

## Resume bullets
- Built SENTINEL, an IT-disruption to business-impact engine: 16 live public sources, PostgreSQL 17, Python, Power BI DirectQuery and a public Streamlit app.
- Modelled service dependencies (AND/OR redundancy) to compute client blast radius, SLA breach clocks and wait-vs-fallback cost ranking with break-even and sensitivity.
- Shipped interactive 3D (Plotly) twin, cascade, KEV risk landscape and exposure surfaces; configurable auto-refresh with stale-data warnings.
- Enforced read-only database role, secrets audit before every publish, 73 automated tests and a written acceptance report with PASS/UNTESTED evidence.
