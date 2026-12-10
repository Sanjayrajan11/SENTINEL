"""SLA credits: 2 hand-checked calculations (docs/HAND_CHECKS.md); currency rule; UNKNOWN handling."""
from datetime import date, datetime, timezone
import yaml
from pathlib import Path
from sentinel_engine import sla
from sentinel_engine.money import FxRate, to_inr, fmt_inr, pick_rate

CAT = {e["id"]: e for e in yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "sla_catalog.yaml").read_text(encoding="utf-8"))["entries"]}
FX = [FxRate("USD", 92.5, date(2026, 12, 9), "ecb_via_frankfurter", False)]
U = lambda *a: datetime(*a, tzinfo=timezone.utc)

def test_sla1_aws_ec2_region_overlapping_intervals():
    iv = [(U(2026, 12, 3, 10), U(2026, 12, 3, 12, 30)), (U(2026, 12, 3, 12), U(2026, 12, 3, 13))]
    r = sla.sla_credit(CAT["aws_ec2_region"], 2026, 12, {"amount": 3500, "currency": "USD"}, FX, intervals=iv)
    assert r["downtime_minutes"] == 180.0 and r["month_minutes"] == 44640
    assert r["uptime_pct"] == 99.5968 and r["credit_pct"] == 10
    assert r["estimated_credit"]["original_amount"] == 350.0 and r["estimated_credit"]["inr"] == 32375.0
    assert r["claim_deadline"] == "2027-02-28" and r["eligibility"].startswith("POTENTIALLY ELIGIBLE")

def test_sla2_gcp_multizone_user_entered_downtime():
    r = sla.sla_credit(CAT["gcp_gce_multizone"], 2026, 11, {"amount": 2200, "currency": "USD"}, FX, user_downtime_min=2400)
    assert r["uptime_pct"] == 94.4444 and r["credit_pct"] == 100 and r["downtime_basis"] == "user-entered"
    assert r["estimated_credit"]["inr"] == 203500.0 and r["claim_deadline"] == "2027-01-29"

def test_meeting_commitment_gives_no_credit():
    r = sla.sla_credit(CAT["aws_ec2_region"], 2026, 12, {"amount": 3500, "currency": "USD"}, FX, intervals=[])
    assert r["uptime_pct"] == 100.0 and r["credit_pct"] == 0 and r["eligibility"].startswith("NOT ELIGIBLE")

def test_aws_min_credit_rule():
    r = sla.sla_credit(CAT["aws_ec2_region"], 2026, 12, {"amount": 5, "currency": "USD"}, FX, user_downtime_min=180)
    assert r["estimated_credit"]["original_amount"] == 0.5 and r["eligibility"].startswith("NOT ELIGIBLE")

def test_unpublished_and_no_downtime_are_unknown():
    assert sla.sla_credit(CAT["azure_vm_zones"], 2026, 12, None, FX)["status"] == "UNKNOWN"
    assert sla.sla_credit(CAT["github_enterprise"], 2026, 12, None, FX)["status"] == "UNKNOWN"
    assert sla.sla_credit(CAT["aws_ec2_region"], 2026, 12, {"amount": 1, "currency": "USD"}, FX)["status"] == "UNKNOWN"

def test_tier_boundaries():
    e = CAT["aws_ec2_region"]
    assert sla.credit_pct(e, 99.99) == 0 and sla.credit_pct(e, 99.0) == 10 and sla.credit_pct(e, 98.999) == 30 and sla.credit_pct(e, 94.9) == 100

def test_currency_rule_official_rate_preferred_and_unknown_never_zero():
    rates = FX + [FxRate("USD", 92.7148, date(2026, 12, 10), "fbil_via_rbi_homepage", True)]
    c = to_inr(100, "USD", rates)
    assert c["inr"] == 9271.48 and c["fx"]["official_rbi_fbil"] and c["original_amount"] == 100
    assert to_inr(100, "SGD", rates)["inr"] is None and to_inr(None, "INR", rates)["status"].startswith("UNKNOWN")
    assert pick_rate(rates, "usd").official

def test_inr_format():
    assert fmt_inr(1234567.5) == "₹12,34,567.50" and fmt_inr(999) == "₹999.00" and fmt_inr(None) == "UNKNOWN"
    assert fmt_inr(-32375) == "-₹32,375.00"
