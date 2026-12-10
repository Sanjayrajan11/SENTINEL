"""Patch Deadline Clock: days left until the CISA KEV due date (IST calendar date)."""
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def today_ist(now=None):
    return (now or datetime.now(timezone.utc)).astimezone(IST).date()


def deadline(due, today):
    if due is None:
        return {"days_left": None, "status": "UNKNOWN: no due date"}
    days = (due - today).days
    if days < 0:
        st = "OVERDUE"
    elif days <= 7:
        st = "DUE_7D"
    elif days <= 14:
        st = "DUE_14D"
    else:
        st = "OK"
    return {"days_left": days, "status": st, "due_date": str(due)}
