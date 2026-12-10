# Deploy the SENTINEL Streamlit app (public link, Module C)

The cloud app never reaches the laptop database: with no `report.cred`/`sentinel.cred` present it fetches the public sources
live with the Module A adapters (`src/live_fetch.py`) and caches for 30 minutes.

1. Public GitHub repo: https://github.com/Sanjayrajan11/SENTINEL (owner). Push D:\sentinel **without** secrets: `.gitignore` excludes `*.cred`,
   `logs/`, `data/`, `pgdata/`, `.venv/`, `backups/`.
2. https://share.streamlit.io -> New app -> repo `Sanjayrajan11/SENTINEL`, branch `main`, file `streamlit_app.py`,
   Python 3.12. Optional secret: `NVD_API_KEY` (raises NVD rate limits; not required).
3. Deployed: https://sentinel-business-intelligence.streamlit.app/ (repo Sanjayrajan11/SENTINEL, main, streamlit_app.py). Open the URL on the phone and in a second browser. Check Data Health: every source OK or its error shown.
4. Plan B if deploy fails: fix with the exact error first; if still blocked, record it, use
   `D:\sentinel\.venv\Scripts\streamlit run D:\sentinel\streamlit_app.py` plus a screen recording, and mark the public link BLOCKED.


## Verify auto-refresh on the cloud (evidence procedure)
1. Open the public URL, sidebar "Auto-refresh" = every 5 min. Note "Last refresh" and "next in".
2. Leave the tab open without clicking for 6 minutes. "Last refresh" must advance by one window and Data Health fetched-at times change.
3. Stop the fetch path (not needed) - a failed refetch keeps the previous snapshot and shows a stale-data warning.
