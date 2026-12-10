"""Counterfactual engine: 2 hand-checked rankings (docs/HAND_CHECKS.md), exclusions, sensitivity, break-even."""
import pytest
from sentinel_engine import counterfactual as cf

PAY = [dict(id="fallback_gcp", name="f", kind="fallback", activation_hours=0.5, residual_fraction=0.1, switching_cost_inr=40000,
            feasible=True, safety_ok=True, confidence=0.7, approval_role="Delivery Head", rollback=["r1"]),
       dict(id="partial_queue", name="p", kind="partial", activation_hours=0.25, residual_fraction=0.45, switching_cost_inr=5000,
            feasible=True, safety_ok=True, confidence=0.8)]

def test_ranking1_payments_fallback_wins():
    ranked, excl = cf.rank(PAY, 200000, 3.0)
    assert [r["id"] for r in ranked] == ["fallback_gcp", "partial_queue", "wait"]
    assert [r["est_total_cost_inr"] for r in ranked] == [190000.0, 302500.0, 600000.0]
    assert ranked[0]["break_even_hours"] == pytest.approx(0.7222, abs=1e-4)
    assert ranked[1]["break_even_hours"] == pytest.approx(0.2955, abs=1e-4)

def test_ranking2_cicd_short_outage_wait_wins():
    opt = [dict(id="self_hosted_runner", name="r", kind="fallback", activation_hours=1.0, residual_fraction=0.2,
                switching_cost_inr=150 * 92.5, feasible=True, safety_ok=True, confidence=0.6)]
    ranked, _ = cf.rank(opt, 400 * 92.5 * 0.5, 0.75)
    assert [r["id"] for r in ranked] == ["wait", "self_hosted_runner"]
    assert [r["est_total_cost_inr"] for r in ranked] == [13875.0, 27750.0]
    assert ranked[1]["break_even_hours"] == pytest.approx(1.9375)
    d = cf.decide("cicd", opt, 18500, 0.75, "test")
    assert "Waiting is cheapest" in d["reason"] and d["approval"]["status"] == "PENDING_HUMAN_APPROVAL"

def test_unsafe_and_infeasible_excluded_with_reason():
    opts = PAY + [dict(id="unsafe", name="u", activation_hours=0, residual_fraction=0, switching_cost_inr=0, feasible=True,
                       safety_ok=False, confidence=1, safety_note="weakens access control"),
                  dict(id="nope", name="n", activation_hours=0, residual_fraction=0, switching_cost_inr=0, feasible=False,
                       safety_ok=True, confidence=1)]
    ranked, excl = cf.rank(opts, 200000, 3.0)
    assert {e["id"] for e in excl} == {"unsafe", "nope"} and all("unsafe" != r["id"] for r in ranked)
    assert "weakens access control" in next(e for e in excl if e["id"] == "unsafe")["reason"]

def test_unknown_switching_cost_is_not_ranked():
    ranked, excl = cf.rank([dict(PAY[0], switching_cost_inr=None)], 200000, 3.0)
    assert excl[0]["reason"].startswith("switching cost UNKNOWN")

def test_break_even_consistency():
    rate = 200000; o = PAY[0]; h = cf.break_even_hours(o, rate)
    assert cf._cost(o, rate, h) == pytest.approx(rate * h)    # at break-even both cost the same

def test_sensitivity_detects_flip_when_outage_is_short():
    # H = 0.3 h sits next to partial_queue's break-even (0.2955 h): halving H must flip the choice to 'wait'
    d = cf.decide("payments", PAY, 200000, 0.3, "test")
    assert d["ranking"][0]["id"] == "partial_queue" and d["ranking"][0]["est_total_cost_inr"] == 59500.0
    flips = [s for s in d["sensitivity"] if s["top_changes"]]
    assert flips and not d["robust"]
    assert any(f["assumption"] == "expected remaining outage hours" and f["multiplier"] == 0.5 and f["top_choice"] == "wait" for f in flips)
    d06 = cf.decide("payments", PAY, 200000, 0.6, "test")      # H = 0.6 h: partial stays first under every +/-50% change
    assert d06["ranking"][0]["id"] == "partial_queue" and d06["robust"]
    d2 = cf.decide("payments", PAY, 200000, 3.0, "test")
    assert d2["ranking"][0]["id"] == "fallback_gcp"

def test_remaining_hours_basis():
    assert cf.remaining_hours(0.5, 2.0, 6.0, 2.0)[:2] == (1.5, "observed vendor median MTTR minus elapsed")
    assert cf.remaining_hours(3.0, 2.0, 6.0, 2.0)[0] == 3.0
    assert cf.remaining_hours(None, None, None, 2.0)[1].startswith("user default")
