"""Module C smoke on the laptop: load the dataset BOTH ways in the same 15-minute window and compare.
  db   = laptop PostgreSQL views via read-only role (what Power BI also reads)
  live = public sources fetched now with the Module A adapters (what Streamlit Cloud does)
Writes logs/module_c_smoke.json. Differences are expected only from fetch timing; they are listed, not hidden."""
import json, sys, time
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT))
import yaml, dataset, engine
from sentinel_engine import config as cfgmod

cfg = cfgmod.load(ROOT / "config")
out, now = {"run_at": datetime.now(timezone.utc).isoformat()}, datetime.now(timezone.utc)
for mode in ("db", "live"):
    t0 = time.time()
    try:
        ds = dataset.load(cfg["stack"], mode)
        snap = engine.compute(cfg, ds.obs, now)
        out[mode] = {"ok": True, "seconds": round(time.time() - t0, 1), "data_as_of": str(ds.fetched_at),
                     "sources_ok": int((ds.health.health == "OK").sum()), "sources": len(ds.health),
                     "failed_sources": ds.health[ds.health.health != "OK"][["source_id", "error"]].astype(str).values.tolist(),
                     "open_incidents_by_vendor": ds.facts[ds.facts.is_open].groupby("vendor_id").size().to_dict() if not ds.facts.empty else {},
                     "kev_total": ds.kev_total, "kev_matches": int(len(ds.kev_matches)),
                     "states": snap["summary"]["states"], "impacted_clients": snap["summary"]["impacted_clients"], "notes": ds.notes}
    except Exception as e:
        out[mode] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
if out["db"].get("ok") and out["live"].get("ok"):
    d, l = out["db"], out["live"]
    out["cross_check"] = {"kev_matches_equal": d["kev_matches"] == l["kev_matches"], "kev_total": [d["kev_total"], l["kev_total"]],
                          "open_incidents_db_vs_live": [d["open_incidents_by_vendor"], l["open_incidents_by_vendor"]],
                          "states_equal": d["states"] == l["states"],
                          "note": "db reflects the last 15-minute ingestion; live is fetched now - differences must be explained by that timing"}
(ROOT / "logs" / "module_c_smoke.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
print(json.dumps({k: (v if k == "cross_check" else {x: v.get(x) for x in ("ok", "seconds", "sources_ok", "sources", "kev_matches", "impacted_clients", "error")})
                  for k, v in out.items() if k != "run_at"}, indent=1, default=str))
sys.exit(0 if out["db"].get("ok") and out["live"].get("ok") else 1)
