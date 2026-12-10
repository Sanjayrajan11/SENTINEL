"""SLA recovery intelligence. Uses only officially published SLA terms (config/sla_catalog.yaml).
Observed downtime comes from public status feeds: a proxy, NOT the vendor's official SLA measurement."""
import calendar
from datetime import date, datetime, timedelta, timezone
from .money import to_inr


def month_bounds(year, month):
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
    return start, end


def downtime_minutes(intervals, start, end):
    """Union of [s, e) intervals clipped to the month. Overlaps are counted once."""
    clipped = sorted((max(s, start), min(e, end)) for s, e in intervals if e > start and s < end and e > s)
    total, cur_s, cur_e = 0.0, None, None
    for s, e in clipped:
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += (cur_e - cur_s).total_seconds()
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += (cur_e - cur_s).total_seconds()
    return total / 60.0


def credit_pct(entry, uptime):
    if uptime >= entry["commitment_pct"]:
        return 0
    for lo, hi, pct in entry["tiers"]:
        if lo <= uptime < hi:
            return pct
    return 0


def claim_deadline(entry, year, month):
    rule = (entry.get("claim_window") or {}).get("rule")
    _, last = calendar.monthrange(year, month)
    if rule == "end_of_second_billing_cycle_after_incident":
        y, m = year + (month + 2 - 1) // 12, (month + 2 - 1) % 12 + 1
        return date(y, m, calendar.monthrange(y, m)[1]), "end of the second billing cycle after the incident (calendar-month billing assumed)"
    if rule == "days_after_eligibility":
        d = entry["claim_window"]["days"]
        return date(year, month, last) + timedelta(days=d), f"{d} days after eligibility (eligibility taken as the end of the billing month - interpretation)"
    return None, "UNKNOWN"


def sla_credit(entry, year, month, spend, rates, intervals=None, user_downtime_min=None, evidence=None):
    """spend: {'amount':..,'currency':..} monthly bill of the covered service (user-entered).
    Exactly one downtime basis is used: observed intervals, else user-entered minutes."""
    out = {"sla_id": entry["id"], "vendor": entry.get("vendor"), "service": entry.get("service"),
           "month": f"{year}-{month:02d}", "label": "scenario estimate", "source_url": entry.get("source_url")}
    if entry.get("status") != "PUBLISHED":
        out.update(status="UNKNOWN", reason=entry.get("note") or "no officially published SLA terms")
        return out
    start, end = month_bounds(year, month)
    total = (end - start).total_seconds() / 60.0
    if intervals is not None:
        dt, basis = downtime_minutes(intervals, start, end), "observed (public status feed - proxy, not the vendor's official measurement)"
    elif user_downtime_min is not None:
        dt, basis = float(user_downtime_min), "user-entered"
    else:
        out.update(status="UNKNOWN", reason="no downtime data (feed has no start/end times and none was entered)")
        return out
    uptime = (total - dt) / total * 100.0
    pct = credit_pct(entry, uptime)
    credit_orig = round(spend["amount"] * pct / 100.0, 2) if spend and spend.get("amount") is not None else None
    conv = to_inr(credit_orig, spend.get("currency", "INR") if spend else "INR", rates)
    deadline, rule_text = claim_deadline(entry, year, month)
    eligible = pct > 0
    notes = []
    mc = entry.get("min_credit")
    if eligible and mc and credit_orig is not None and spend.get("currency", "").upper() == mc["currency"] and credit_orig <= mc["amount"]:
        eligible = False
        notes.append(mc["rule"])
    if entry.get("max_credit_rule"):
        notes.append(entry["max_credit_rule"])
    out.update(status="OK", downtime_minutes=round(dt, 2), downtime_basis=basis, month_minutes=total,
               uptime_pct=round(uptime, 4), commitment_pct=entry["commitment_pct"], credit_pct=pct,
               eligibility=("POTENTIALLY ELIGIBLE - vendor's own measurement decides" if eligible else "NOT ELIGIBLE (by this data)"),
               spend=spend, estimated_credit=conv, claim_deadline=str(deadline) if deadline else None,
               claim_rule=rule_text, claim_must_include=entry.get("claim_must_include", []), notes=notes,
               evidence_pack=evidence or [])
    return out
