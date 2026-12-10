# Hand checks (Module B acceptance)

Computed by hand below, then asserted in `tests/test_scoring.py`, `tests/test_counterfactual.py`, `tests/test_sla_money.py`
and again on the laptop build by `tests/acceptance.py --module B` (check B4). Inputs are the shipped example assumptions.

## Scores (weights 30/25/25/20)
1. Payments CRITICAL outage. Exploitation not applicable -> weights over 75: severity 30/75x100 = 40, criticality 33.33,
   exposure 26.67. Factors: severity 1.0, criticality 3/3 = 1.0, exposure 1/3 (1 of 3 clients).
   40 + 33.33 + 26.67/3 = 40 + 33.33 + 8.89 = **82.2**
2. KEV CVE on Auth: CVSS 9.8 -> 0.98; EPSS percentile 0.95 -> 0.6 + 0.4 x 0.95 = 0.98; criticality 1.0; exposure 2/3.
   30 x 0.98 + 25 x 0.98 + 25 x 1 + 20 x 0.6667 = 29.4 + 24.5 + 25 + 13.33 = **92.2**
3. CI/CD DEGRADED: severity 0.6, criticality 2/3, exposure 1/3, weights 40/33.33/26.67.
   24 + 22.22 + 8.89 = **55.1**

## Decision rankings
1. Payments, R = 2,50,000 x 0.8 = 2,00,000 INR/h, H = 3 h.
   wait = 2,00,000 x 3 = **6,00,000**; fallback_gcp = 40,000 + 2,00,000 x (0.5 + 0.1 x 2.5) = **1,90,000**;
   partial_queue = 5,000 + 2,00,000 x (0.25 + 0.45 x 2.75) = **3,02,500**. Rank: fallback < partial < wait.
   Break-even fallback = 0.5 + 40,000 / (2,00,000 x 0.9) = **0.7222 h**.
2. CI/CD, USD 400/h at 92.5 = 37,000 INR/h x 0.5 = 18,500 INR/h, H = 0.75 h.
   wait = **13,875**; self_hosted_runner = 150 x 92.5 + 18,500 x 0.75 (activation 1 h > H) = 13,875 + 13,875 = **27,750**.
   Rank: wait first. Break-even = 1 + 13,875 / (18,500 x 0.8) = **1.9375 h**.
   (With the live FBIL rate 92.7148 the same order holds: 13,907.22 vs 27,814.44.)

## SLA credits
1. AWS EC2 Region-Level, Dec 2026 = 31 x 1,440 = 44,640 min. Downtime 10:00-12:30 and 12:00-13:00 UTC on 3 Dec overlap ->
   union 10:00-13:00 = 180 min. Uptime = 44,460 / 44,640 = **99.5968 %** -> tier 99.0-<99.99 = **10 %**.
   Spend USD 3,500 -> credit USD 350 x 92.5 = **INR 32,375**. Claim by end of Feb 2027 = **2027-02-28**.
2. GCP Compute Engine multi-zone, Nov 2026 = 43,200 min, user-entered downtime 2,400 min ->
   40,800 / 43,200 = **94.4444 %** -> < 95 % = **100 %**. Spend USD 2,200 -> **INR 2,03,500** (cap = amount paid, not exceeded).
   Claim within 60 days of 30 Nov 2026 = **2027-01-29**.
