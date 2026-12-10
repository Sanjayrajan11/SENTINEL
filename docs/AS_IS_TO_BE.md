# As-Is vs To-Be: vendor incident escalation

**As-Is (typical mid-size IT services firm)**
1. A vendor (cloud, SaaS) has an incident. 2. Engineers notice via alerts or user complaints; status pages are checked by hand.
3. Delivery and account managers learn later, often from the client. 4. Nobody knows quickly which client SLAs are exposed or
what waiting costs. 5. SLA credits are rarely claimed because evidence is scattered. 6. KEV patch deadlines live in security tools,
disconnected from client impact.

**To-Be (with SENTINEL)**
1. Public vendor feeds and CISA KEV are ingested every 15 minutes (logged, health-checked). 2. The digital twin propagates the
failure to services and client projects with the path and SLA clock. 3. Today page lists impacted clients, impact score and the
action list; the playbook drafts the client message from live facts. 4. The decision engine ranks wait vs fallback by transparent
scenario cost with break-even and sensitivity; a named approver records the decision (never auto-executed). 5. SLA Recovery
computes eligibility and the claim deadline and exports an evidence pack. 6. KEV matches carry the Patch Deadline Clock.
