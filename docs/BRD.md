# Business Requirements Document - SENTINEL (draft for Module E review)

**Scope.** Live vendor-disruption and exploited-vulnerability impact for an IT services company's configured stack; decision
support and SLA recovery; Streamlit public app; Power BI live command center. Out of scope (P1/P2): alerts, incident replay,
resilience score history, ML forecasting, multi-tenancy, SSO, pilots.

**Stakeholders.** Delivery head (decides fallback), account managers (client communication), security lead (KEV patching),
IT leadership (vendor renewal), analyst (owner of the tool).

## Functional requirements
| ID | Requirement | Acceptance evidence |
|---|---|---|
| FR1 | Ingest listed public sources every 15 min with logging, retries, idempotent upsert | Module A A1-A10 PASS (10 Dec 16:13) |
| FR2 | Propagate vendor component state through AND/OR dependencies to services and clients | tests: cycle, shared dependency, redundancy |
| FR3 | Impact score 0-100 with per-factor contributions; suppress when severity unknown | 3 hand-checked scores |
| FR4 | Patch Deadline Clock for KEV matches | v_kev_stack_matches + tests |
| FR5 | Counterfactual ranking with break-even, sensitivity, approval, rollback; never execute | 2 hand-checked rankings |
| FR6 | SLA credit eligibility, estimate in INR, claim deadline, evidence pack; UNKNOWN when unpublished | 2 hand-checked credits |
| FR7 | 8-page Streamlit app; editing stack/assumptions changes results | AppTest suite |
| FR8 | Power BI DirectQuery with auto page refresh, 7 pages, image switching | Module D checklist (pending Desktop) |

## Non-functional requirements
Zero paid services; all files on D:; no secrets in code/logs/git; read-only reporting role; unknown never zero; every money
figure a scenario estimate with currency and dated rate; accessibility (alt text, tab order, text + colour status).
