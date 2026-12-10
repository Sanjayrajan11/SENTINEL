"""Impact score 0-100 with documented weights and per-factor contributions.

Factors (each normalised to 0..1):
  severity      incident: CRITICAL 1.0, DEGRADED 0.6, AT_RISK 0.3 | CVE: CVSS base score / 10
  exploitation  CVE in CISA KEV: 0.6 + 0.4 x EPSS percentile (EPSS missing -> 0.6, noted); known ransomware use -> 1.0
                incident: not applicable (NA) -> its weight is shared out proportionally
  criticality   business criticality of the service (1..3) / 3   [user assumption from stack.yaml]
  exposure      share of configured client projects that depend on the service
Unknown factor (None) -> contributes nothing, lowers confidence. Severity unknown or confidence < 0.6 -> score suppressed.
"""
NA = "NA"
WEIGHTS = {"severity": 30, "exploitation": 25, "criticality": 25, "exposure": 20}
INCIDENT_SEVERITY = {"CRITICAL": 1.0, "DEGRADED": 0.6, "AT_RISK": 0.3}
MIN_CONFIDENCE = 0.6


def impact_score(factors, weights=WEIGHTS, min_confidence=MIN_CONFIDENCE):
    applicable = {k: w for k, w in weights.items() if factors.get(k) != NA}
    total = sum(applicable.values())
    contrib, score, known = {}, 0.0, 0.0
    for k, w in applicable.items():
        eff = w * 100.0 / total
        v = factors.get(k)
        if v is None:
            contrib[k] = {"value": None, "weight": round(eff, 2), "points": None, "note": "UNKNOWN - lowers confidence"}
            continue
        v = max(0.0, min(1.0, float(v)))
        pts = eff * v
        contrib[k] = {"value": round(v, 4), "weight": round(eff, 2), "points": round(pts, 2)}
        score += pts
        known += eff
    for k in weights:
        if k not in applicable:
            contrib[k] = {"value": NA, "weight": 0, "points": 0, "note": "not applicable - weight shared out"}
    confidence = round(known / 100.0, 3)
    res = {"score": round(score, 1), "confidence": confidence, "contributions": contrib}
    if factors.get("severity") is None:
        res.update(score=None, status="SUPPRESSED: severity unknown")
    elif confidence < min_confidence:
        res.update(score=None, status=f"SUPPRESSED: confidence {confidence} < {min_confidence}")
    elif confidence < 1:
        res["status"] = "PARTIAL: lower bound, some factors unknown"
    else:
        res["status"] = "OK"
    return res


def exploitation_factor(in_kev, epss_percentile=None, ransomware_use=None):
    if not in_kev:
        return None
    if (ransomware_use or "").strip().lower() == "known":
        return 1.0
    if epss_percentile is None:
        return 0.6
    return 0.6 + 0.4 * float(epss_percentile)


def criticality_factor(c):
    return None if c is None else float(c) / 3.0


def exposure_factor(affected_clients, total_clients):
    return None if not total_clients else affected_clients / float(total_clients)
