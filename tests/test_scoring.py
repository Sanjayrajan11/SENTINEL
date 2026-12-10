"""Impact score: 3 hand-checked scores (docs/HAND_CHECKS.md), NA redistribution, suppression."""
import pytest
from sentinel_engine.scoring import impact_score, NA, exploitation_factor

def test_score1_critical_payments_incident():
    s = impact_score({"severity": 1.0, "exploitation": NA, "criticality": 1.0, "exposure": 1 / 3})
    assert s["score"] == 82.2 and s["status"] == "OK" and s["confidence"] == 1.0
    assert s["contributions"]["severity"]["weight"] == 40.0 and s["contributions"]["exposure"]["points"] == 8.89

def test_score2_kev_on_auth():
    e = exploitation_factor(True, 0.95, "Unknown")
    assert e == pytest.approx(0.98)
    s = impact_score({"severity": 0.98, "exploitation": e, "criticality": 1.0, "exposure": 2 / 3})
    assert s["score"] == 92.2

def test_score3_degraded_cicd():
    s = impact_score({"severity": 0.6, "exploitation": NA, "criticality": 2 / 3, "exposure": 1 / 3})
    assert s["score"] == 55.1

def test_unknown_factor_lowers_confidence_never_zero():
    s = impact_score({"severity": 0.9, "exploitation": 0.6, "criticality": None, "exposure": 0.5})
    assert s["confidence"] == 0.75 and s["status"].startswith("PARTIAL")
    assert s["contributions"]["criticality"]["points"] is None

def test_severity_unknown_suppresses():
    s = impact_score({"severity": None, "exploitation": 1.0, "criticality": 1.0, "exposure": 1.0})
    assert s["score"] is None and s["status"].startswith("SUPPRESSED")

def test_low_confidence_suppresses():
    s = impact_score({"severity": 1.0, "exploitation": None, "criticality": None, "exposure": None})
    assert s["score"] is None and "confidence" in s["status"]

def test_ransomware_known_is_max_and_not_in_kev_is_unknown():
    assert exploitation_factor(True, 0.1, "Known") == 1.0
    assert exploitation_factor(True, None, None) == 0.6
    assert exploitation_factor(False) is None
