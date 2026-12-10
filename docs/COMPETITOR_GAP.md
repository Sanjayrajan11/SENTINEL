# Competitor gap note (researched 10 Dec 2026)

SENTINEL is positioned as an affordable, explainable business-impact layer - not a world-first invention. Mature tools already do
parts of this, often better at scale. Findings from public product documentation:

| Tool | What it already does (public docs) | Where SENTINEL is different |
|---|---|---|
| StatusGator | Aggregates official status pages of thousands of cloud services (vendor counts on its pages range from 1,500 to 7,000+ over time), shared status pages, notifications to Slack/Teams/SMS; collects status by scraping, documented and undocumented APIs. | Maps a vendor component to *your* business services, client projects and SLA clock; money in INR as labelled scenario estimates; decision ranking; SLA-credit evidence packs. |
| PagerDuty | Business services model capabilities across technical services; Service Graph shows dependencies; internal status dashboard for business responders. Status dashboard on Business / Enterprise plans. | Works from public vendor feeds without an incident-management account; adds KEV exposure, counterfactual cost ranking and SLA recovery. Does not page anyone or run response workflows. |
| ServiceNow (Service Mapping + Vulnerability Response) | CMDB-based service maps; vulnerability prioritisation by business impact; a CISA KEV integration. | No CMDB or discovery needed: a small YAML stack for small and mid IT firms; transparent formulas; free stack. ServiceNow is far deeper for enterprises with a CMDB. |
| Datadog (External Provider Status, Updog.ai) | Detects third-party degradations from live traffic, sometimes before providers update their pages; shows which of your services are affected. | SENTINEL only sees what vendors publish (it cannot detect unreported degradations) - stated in Data Health. It adds client SLA exposure, KEV, decision and SLA-credit views without an APM agent. |

Honest limits: no traffic-based detection, no auto-discovery, no paging, no uptime % until continuous observation history exists,
AWS feed has no durations, Azure SLA tiers not yet verified.

Sources: StatusGator product listings (SourceForge, Capterra, statusgator.com blog), PagerDuty support docs (Business Services,
Service Graph, Mobile Status Dashboard), ServiceNow docs (Service Mapping in Vulnerability Response, CISA KEV integration,
Security Operations data sheet), Datadog docs and blog (External Provider Status, Updog.ai).
