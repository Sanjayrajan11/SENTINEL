"""Counterfactual decision engine. Compares 'wait' with fallback / partial-continuity options.
It never executes anything: output is a recommendation that needs named human approval.

For an hourly exposure rate R (INR/h, already x affected fraction) and expected remaining outage H hours:
  cost(wait)   = R x H
  cost(option) = switching_cost + R x ( min(activation, H) + residual x max(H - activation, 0) )
  break-even H* (option cheaper than wait when H > H*) = activation + switching_cost / (R x (1 - residual))
Options that are infeasible or fail the safety check are listed but excluded from the ranking.
All money is a scenario estimate built from user assumptions.
"""
import copy
from .money import fmt_inr

SENS_FACTORS = (0.5, 1.5)


def _cost(opt, rate, hours):
    if opt["id"] == "wait":
        return rate * hours
    act = opt["activation_hours"]
    return opt["switching_cost_inr"] + rate * (min(act, hours) + opt["residual_fraction"] * max(hours - act, 0.0))


def break_even_hours(opt, rate):
    r = opt["residual_fraction"]
    if rate <= 0 or r >= 1:
        return None
    return opt["activation_hours"] + opt["switching_cost_inr"] / (rate * (1 - r))


def rank(options, rate, hours):
    """options: list of dicts (id, name, activation_hours, residual_fraction, switching_cost_inr, feasible, safety_ok, confidence).
    Returns (ranked, excluded). 'wait' is always included."""
    allopts = [{"id": "wait", "name": "Wait for vendor recovery", "kind": "wait", "feasible": True, "safety_ok": True,
                "confidence": 1.0, "activation_hours": 0.0, "residual_fraction": 1.0, "switching_cost_inr": 0.0}] + list(options)
    ranked, excluded = [], []
    for o in allopts:
        row = {k: o.get(k) for k in ("id", "name", "kind", "confidence", "activation_hours", "residual_fraction",
                                     "switching_cost_inr", "approval_role", "rollback", "safety_note")}
        if o.get("switching_cost_inr") is None and o["id"] != "wait":
            row["reason"] = "switching cost UNKNOWN (no dated FX rate) - cannot rank"
            excluded.append(row)
            continue
        if not o.get("feasible", False):
            row["reason"] = "not feasible"
            excluded.append(row)
            continue
        if not o.get("safety_ok", False):
            row["reason"] = "fails safety check" + (f": {o['safety_note']}" if o.get("safety_note") else "")
            excluded.append(row)
            continue
        row["est_total_cost_inr"] = round(_cost(o, rate, hours), 2)
        row["break_even_hours"] = None if o["id"] == "wait" else (
            None if break_even_hours(o, rate) is None else round(break_even_hours(o, rate), 4))
        ranked.append(row)
    ranked.sort(key=lambda x: (x["est_total_cost_inr"], -(x["confidence"] or 0)))
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    return ranked, excluded


def sensitivity(options, rate, hours):
    """Vary each assumption x0.5 and x1.5 and report whether the top choice changes."""
    base_top = rank(options, rate, hours)[0][0]["id"]
    out = []
    tests = [("expected remaining outage hours", None, "hours"), ("hourly exposure rate", None, "rate")]
    for o in options:
        for f in ("switching_cost_inr", "activation_hours", "residual_fraction"):
            tests.append((f"{o['id']}.{f}", o["id"], f))
    for label, oid, field in tests:
        for m in SENS_FACTORS:
            opts, r, h = copy.deepcopy(options), rate, hours
            if field == "hours":
                h = hours * m
            elif field == "rate":
                r = rate * m
            else:
                for x in opts:
                    if x["id"] == oid and x.get(field) is not None:
                        x[field] = min(1.0, x[field] * m) if field == "residual_fraction" else x[field] * m
            rk = rank(opts, r, h)[0]
            out.append({"assumption": label, "multiplier": m, "top_choice": rk[0]["id"],
                        "top_changes": rk[0]["id"] != base_top, "top_cost_inr": rk[0]["est_total_cost_inr"]})
    return out


def decide(service_id, options, rate, hours, hours_basis):
    ranked, excluded = rank(options, rate, hours)
    top = ranked[0]
    wait = next(r for r in ranked if r["id"] == "wait")
    if top["id"] == "wait":
        alt = [r for r in ranked if r["id"] != "wait"]
        reason = (f"Waiting is cheapest: est. {fmt_inr(wait['est_total_cost_inr'])}. "
                  + (f"Best alternative '{alt[0]['id']}' pays off only if the outage lasts longer than "
                     f"{alt[0]['break_even_hours']:.2f} h (expected {hours:.2f} h)." if alt and alt[0]["break_even_hours"] else ""))
    else:
        reason = (f"'{top['id']}' ranks first: est. {fmt_inr(top['est_total_cost_inr'])} vs wait {fmt_inr(wait['est_total_cost_inr'])}; "
                  f"it pays off when the outage lasts longer than {top['break_even_hours']:.2f} h (expected {hours:.2f} h, {hours_basis}).")
    sens = sensitivity(options, rate, hours)
    return {"service": service_id, "label": "scenario estimate from example assumptions - recommendation only, never executed",
            "inputs": {"rate_inr_per_hour": round(rate, 2), "expected_remaining_hours": round(hours, 4), "hours_basis": hours_basis},
            "ranking": ranked, "excluded": excluded, "reason": reason, "sensitivity": sens,
            "robust": not any(s["top_changes"] for s in sens),
            "approval": {"status": "PENDING_HUMAN_APPROVAL", "required_role": top.get("approval_role"),
                         "rollback": top.get("rollback") or []}}


def remaining_hours(elapsed_h, mttr_median_h, mttr_p90_h, default_h):
    """Expected remaining outage. Observed vendor MTTR first; otherwise the user's default assumption."""
    if mttr_median_h is not None and elapsed_h is not None and elapsed_h < mttr_median_h:
        return mttr_median_h - elapsed_h, "observed vendor median MTTR minus elapsed", 0.7
    if mttr_p90_h is not None and elapsed_h is not None and elapsed_h < mttr_p90_h:
        return mttr_p90_h - elapsed_h, "observed vendor p90 MTTR minus elapsed (already past median)", 0.5
    return default_h, "user default assumption (no usable observed MTTR)", 0.3
