"""Money and currency. Display in INR; keep the original amount and currency; never guess a rate."""
from dataclasses import dataclass
from datetime import date
from typing import Optional

SCENARIO = "scenario estimate"


@dataclass(frozen=True)
class FxRate:
    base: str            # e.g. USD
    rate: float          # INR per 1 unit of base
    rate_date: date
    source: str          # e.g. fbil_via_rbi_homepage
    official: bool       # True only for RBI/FBIL reference rates


def pick_rate(rates: list, base: str) -> Optional[FxRate]:
    """Prefer the official RBI/FBIL rate, then the newest date. Returns None if no rate exists."""
    cands = [r for r in rates if r.base.upper() == base.upper()]
    if not cands:
        return None
    return sorted(cands, key=lambda r: (r.official, r.rate_date), reverse=True)[0]


def to_inr(amount: Optional[float], currency: str, rates: list) -> dict:
    """Convert to INR. Unknown amount or missing rate -> inr=None with a reason (never 0)."""
    cur = (currency or "").upper()
    out = {"original_amount": amount, "original_currency": cur, "inr": None, "fx": None, "status": "OK"}
    if amount is None:
        out["status"] = "UNKNOWN: amount not entered"
        return out
    if cur == "INR":
        out["inr"] = round(float(amount), 2)
        return out
    r = pick_rate(rates, cur)
    if r is None:
        out["status"] = f"UNKNOWN: no dated {cur}->INR rate available"
        return out
    out["inr"] = round(float(amount) * r.rate, 2)
    out["fx"] = {"rate": r.rate, "date": str(r.rate_date), "source": r.source,
                 "official_rbi_fbil": r.official,
                 "label": "RBI/FBIL reference rate" if r.official else "non-official reference rate (fallback)"}
    return out


def fmt_inr(x: Optional[float]) -> str:
    """Indian digit grouping: 1234567.5 -> '₹12,34,567.50'. None -> 'UNKNOWN'."""
    if x is None:
        return "UNKNOWN"
    neg = x < 0
    s = f"{abs(x):.2f}"
    whole, frac = s.split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return ("-" if neg else "") + "₹" + whole + "." + frac
