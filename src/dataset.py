"""One dataset for every UI (Streamlit pages; Power BI reads the same SQL views).
  mode 'db'   laptop: read-only role sentinel_report (falls back to sentinel_app) -> SQL views (path 2 in README)
  mode 'live' Streamlit Cloud: fetch public sources now with the Module A adapters -> Python twins of the views (path 1)
Both modes return observed data only; configuration and assumptions come from config/*.yaml (or the user's edits)."""
import os, time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Dataset:
    mode: str
    fetched_at: datetime
    health: pd.DataFrame              # source_id, vendor_id, health, last_success_at, rows, error, note
    facts: pd.DataFrame               # incident facts (all incidents)
    components: list                  # vendor component rows
    kev_matches: pd.DataFrame
    kev_weekly: pd.DataFrame
    kev_total: int
    mttr: pd.DataFrame
    trust: pd.DataFrame
    daily: pd.DataFrame
    severity_mix: pd.DataFrame
    fx: list                          # FxRate
    obs: dict                         # input for engine.compute
    notes: list = field(default_factory=list)


# ------------------------------------------------------------------ laptop: PostgreSQL views
def _connect_readonly():
    import psycopg
    cred = ROOT / "report.cred"
    if cred.exists():
        return psycopg.connect(host="localhost", dbname="sentinel", user="sentinel_report",
                               password=cred.read_text(encoding="ascii").strip(), connect_timeout=10), "sentinel_report (read-only)"
    import ingest
    return ingest.connect(), "sentinel_app"


def load_db():
    from sentinel_engine import data
    from sentinel_engine.money import FxRate
    conn, who = _connect_readonly()
    with conn:
        obs = data.read_observed(conn)
        q = lambda sql: _df(conn, sql)
        health = q("""SELECT h.source_id, h.health, h.last_success_at, h.last_rows AS rows, h.last_error AS error, s.note,
                             h.minutes_since_success FROM v_source_health h JOIN sources s USING (source_id) ORDER BY 1""")
        facts = q("SELECT * FROM v_incident_facts")
        km = q("SELECT * FROM v_kev_stack_matches")
        kw = q("SELECT * FROM v_kev_weekly ORDER BY week")
        mttr = q("SELECT * FROM v_vendor_mttr")
        trust = q("SELECT * FROM v_vendor_trust")
        daily = q("SELECT vendor_id, day, incidents, rolling_7d, rolling_30d FROM v_vendor_incident_daily")
        mix = q("SELECT * FROM v_vendor_severity_mix")
        kev_total = q("SELECT count(*) AS n FROM kev_entries").n[0]
        comps = obs["components"]
        run = q("SELECT max(finished_at) AS t FROM ingest_runs WHERE status IN ('ok','partial')").t[0]
    health["vendor_id"] = health.source_id.map(data.SOURCE_VENDOR)
    return Dataset("db", pd.Timestamp(run).to_pydatetime() if run is not None else datetime.now(timezone.utc), health, facts, comps,
                   km, kw, int(kev_total), mttr, trust, daily, mix, obs["fx"], obs,
                   notes=[f"Laptop database via {who}; data as of the last scheduled ingestion run."])


def _df(conn, sql):
    cur = conn.execute(sql)
    return pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])


# ------------------------------------------------------------------ cloud: live public sources
def load_live(stack):
    import live_fetch
    return live_fetch.build_dataset(stack)


def load(stack, mode=None):
    mode = os.environ.get("SENTINEL_DATA", mode or "auto")
    if mode == "fixture":                     # automated tests only: a labelled TEST FIXTURE dataset, never shown to users
        import pickle
        return pickle.loads(Path(os.environ["SENTINEL_FIXTURE"]).read_bytes())
    has_cred = (ROOT / "report.cred").exists() or (ROOT / "sentinel.cred").exists()
    if mode == "db" or (mode == "auto" and has_cred):
        try:
            return load_db()
        except Exception as e:
            if mode == "db":
                raise
            ds = load_live(stack)
            ds.notes.append(f"Laptop database not reachable ({type(e).__name__}); fetched live instead.")
            return ds
    return load_live(stack)
