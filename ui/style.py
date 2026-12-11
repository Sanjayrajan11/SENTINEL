"""Shared look: premium monochrome (black / charcoal / grey / white). Red, amber and green are reserved for operational risk and
health and are always shown as text AND colour (never colour alone)."""
import html
import streamlit as st

BLACK, CHAR, CARD, WHITE, SILVER, BORDER = "#000000", "#121212", "#1C1C1C", "#FFFFFF", "#B3B3B3", "#333333"
# kept for older call sites: NAVY = page background, CYAN = the single accent (white), TEXT / MUTED = text colours
NAVY, CYAN, TEXT, MUTED = BLACK, WHITE, WHITE, SILVER
GREEN, AMBER, RED = "#22C55E", "#F59E0B", "#EF4444"
STATE_COLOR = {"HEALTHY": GREEN, "NO_REPORTED_ISSUE": "#86EFAC", "UNKNOWN": SILVER, "AT_RISK": "#FBBF24",
               "DEGRADED": AMBER, "CRITICAL": RED, "OVERDUE": RED, "DUE_7D": AMBER, "DUE_14D": "#FBBF24",
               "OK": GREEN, "PASS": GREEN, "FAILED": RED, "STALE": AMBER}
STATE_LABEL = {"NO_REPORTED_ISSUE": "NO REPORTED ISSUE", "AT_RISK": "AT RISK", "DUE_7D": "DUE ≤7D", "DUE_14D": "DUE ≤14D"}
# neutral series colours for charts that carry no risk meaning (vendors, options, weeks)
MONO = ["#FFFFFF", "#D4D4D4", "#A3A3A3", "#7A7A7A", "#5C5C5C", "#E5E5E5", "#8F8F8F", "#BDBDBD", "#6B6B6B", "#F2F2F2"]
DASH = ["solid", "dash", "dot", "dashdot", "longdash", "longdashdot"]

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stApp, .stMarkdown, button, input, textarea {{font-family: 'Inter','Segoe UI',system-ui,-apple-system,sans-serif;}}
.stApp {{background:{BLACK};}}
[data-testid="stSidebar"] {{background:{CHAR}; border-right:1px solid {BORDER};}}
[data-testid="stHeader"] {{background:rgba(0,0,0,.85);}}
.block-container {{padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1400px;}}
h1,h2,h3,h4 {{letter-spacing:-.01em; color:{WHITE};}}
h4 {{font-size:1.05rem; font-weight:600; margin-top:.4rem;}}
hr {{border-color:{BORDER};}}
.s-card {{background:linear-gradient(180deg,#202020 0%,{CARD} 100%); border:1px solid {BORDER}; border-radius:12px; padding:16px 18px; height:100%;
          box-shadow:0 1px 0 rgba(255,255,255,.04) inset; overflow:hidden;}}
.s-kpi-l {{color:{SILVER}; font-size:.72rem; letter-spacing:.09em; text-transform:uppercase; font-weight:600;}}
.s-kpi-v {{color:{WHITE}; font-size:clamp(1.35rem, 2.2vw + .6rem, 2.1rem); font-weight:700; line-height:1.2; overflow-wrap:anywhere;}}
.s-kpi-s {{color:{SILVER}; font-size:.78rem;}}
.s-chip {{display:inline-block; padding:2px 10px; border-radius:999px; font-size:.72rem; font-weight:700; letter-spacing:.04em; white-space:nowrap;}}
.s-tag {{display:inline-block; padding:1px 8px; border-radius:6px; font-size:.7rem; border:1px solid {BORDER}; color:{SILVER}; margin-left:6px;}}
.s-hdr h1 {{font-size:clamp(1.35rem, 1.6vw + .8rem, 1.9rem); margin:0; font-weight:700;}}
.s-hdr {{border-bottom:1px solid {BORDER}; padding-bottom:.55rem; margin-bottom:.5rem;}}
.s-sub {{color:{SILVER}; margin-bottom:1rem; font-size:.95rem;}}
.s-banner {{background:{CARD}; border:1px solid {BORDER}; border-left:3px solid {WHITE}; padding:9px 14px; border-radius:8px; color:{WHITE};
            font-size:.85rem; margin-bottom:12px;}}
.s-warn {{border-left-color:{AMBER};}}
.s-pill {{display:inline-flex; align-items:center; gap:8px; padding:3px 12px; border-radius:999px; font-size:.74rem; font-weight:700; letter-spacing:.08em; border:1px solid currentColor;}}
.s-dot {{width:9px; height:9px; border-radius:50%; background:currentColor; display:inline-block;}}
.s-pill.live .s-dot {{animation:s-pulse 2s ease-out infinite;}}
@keyframes s-pulse {{0% {{box-shadow:0 0 0 0 rgba(34,197,94,.55);}} 70% {{box-shadow:0 0 0 8px rgba(34,197,94,0);}} 100% {{box-shadow:0 0 0 0 rgba(34,197,94,0);}}}}
@media (prefers-reduced-motion: reduce) {{.s-pill.live .s-dot {{animation:none;}}}}
.s-live {{display:flex; flex-wrap:wrap; gap:6px 14px; color:{SILVER}; font-size:.78rem; margin:.2rem 0 .8rem 0;}}
.s-live b {{color:{WHITE}; font-weight:600;}}
[data-testid="stMetricValue"] {{color:{WHITE};}} [data-testid="stMetricLabel"] {{color:{SILVER};}}
[data-testid="stDataFrame"] {{border:1px solid {BORDER}; border-radius:8px;}}
div[data-baseweb="select"] > div, input, textarea {{background:{CARD} !important; color:{WHITE} !important; border-color:{BORDER} !important;}}
div[data-testid="stSlider"] [data-testid="stThumbValue"], div[data-testid="stSlider"] [data-testid="stTickBarMin"],
div[data-testid="stSlider"] [data-testid="stTickBarMax"] {{color:{WHITE} !important; font-weight:600;}}
[data-testid="stExpander"] {{border:1px solid {BORDER}; border-radius:10px; background:{CHAR};}}
.stButton > button {{border:1px solid {BORDER}; border-radius:8px;}}
button[role="tab"] {{color:{SILVER};}} button[role="tab"][aria-selected="true"] {{color:{WHITE};}}
@media (max-width: 768px) {{
  .block-container {{padding: 3.2rem .8rem 2rem .8rem;}}
  .s-card {{padding:12px 13px;}}
  .s-kpi-l {{font-size:.66rem;}} .s-kpi-s {{font-size:.72rem;}}
  [data-testid="stDataFrame"], [data-testid="stDataEditor"] {{max-width:100%; overflow-x:auto;}}
  .s-live {{font-size:.72rem;}}
}}
div[data-testid="stAlert"]{{background:#1C1C1C !important;border:1px solid #333333;border-radius:10px;color:#FFFFFF}}
div[data-testid="stAlert"] *{{color:#FFFFFF}}
span[data-baseweb="tag"], [data-tag]{{background:#333333 !important;color:#FFFFFF !important;border:1px solid #4D4D4D}}
span[data-baseweb="tag"] *, [data-tag] *{{color:#FFFFFF !important}}
</style>"""


def setup():
    st.markdown(CSS, unsafe_allow_html=True)


LIVE_COLOR = {"LIVE": GREEN, "DEGRADED": AMBER, "STALE": AMBER, "OFFLINE": RED, "UNKNOWN": SILVER}


def live_state(age_min, refresh_min, n_bad=0, refresh_error=None):
    """Genuine status from data: UNKNOWN (no timestamp) / OFFLINE (> 3 h old) / STALE (older than two refresh windows or last refresh failed) /
    DEGRADED (some source not OK) / LIVE. Never decorative: a stale snapshot can never be LIVE."""
    if age_min is None:
        return "UNKNOWN"
    window = refresh_min or 45
    if age_min > 180:
        return "OFFLINE"
    if refresh_error or age_min > 2 * window:
        return "STALE"
    if n_bad:
        return "DEGRADED"
    return "LIVE"


def live_pill(state, detail=""):
    c = LIVE_COLOR.get(state, SILVER)
    cls = " live" if state == "LIVE" else ""
    return (f'<span class="s-pill{cls}" style="color:{c}" role="status" aria-label="Data status {state}"><span class="s-dot"></span>{state}</span>'
            + (f' <span class="s-tag">{html.escape(detail)}</span>' if detail else ""))


def chip(state):
    s = str(state)
    c = STATE_COLOR.get(s, SILVER)
    return f'<span class="s-chip" style="background:{c}22;color:{c};border:1px solid {c}">{html.escape(STATE_LABEL.get(s, s))}</span>'


def tag(text):
    return f'<span class="s-tag">{html.escape(text)}</span>'


def header(title, sub):
    st.markdown(f'<div class="s-hdr"><h1>{html.escape(title)}</h1></div><div class="s-sub">{html.escape(sub)}</div>', unsafe_allow_html=True)


def banner(text, warn=False):
    st.markdown(f'<div class="s-banner{" s-warn" if warn else ""}">{text}</div>', unsafe_allow_html=True)


def kpi(col, label, value, sub=""):
    col.markdown(f'<div class="s-card"><div class="s-kpi-l">{html.escape(label)}</div><div class="s-kpi-v">{html.escape(str(value))}</div>'
                 f'<div class="s-kpi-s">{html.escape(sub)}</div></div>', unsafe_allow_html=True)


def plotly_layout(fig, h=360):
    fig.update_layout(template="plotly_dark", paper_bgcolor=CARD, plot_bgcolor=CARD, height=h, margin=dict(l=10, r=10, t=40, b=10),
                      font=dict(color=WHITE, family="Inter, Segoe UI, sans-serif", size=12), colorway=MONO,
                      legend=dict(orientation="h", y=-0.18, font=dict(color=SILVER)),
                      title=dict(font=dict(size=14, color=WHITE)))
    fig.update_xaxes(gridcolor=BORDER, zerolinecolor=BORDER, linecolor=BORDER, tickfont=dict(color=SILVER))
    fig.update_yaxes(gridcolor=BORDER, zerolinecolor=BORDER, linecolor=BORDER, tickfont=dict(color=SILVER))
    return fig
