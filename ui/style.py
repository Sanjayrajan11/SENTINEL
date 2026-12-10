"""Shared look: midnight navy, cyan accents, status shown as text AND colour (never colour alone)."""
import html
import streamlit as st

NAVY, CARD, CYAN, TEXT, MUTED = "#0B1426", "#111D35", "#22D3EE", "#E6EDF7", "#8EA3C4"
STATE_COLOR = {"HEALTHY": "#10B981", "NO_REPORTED_ISSUE": "#5EEAD4", "UNKNOWN": "#94A3B8", "AT_RISK": "#F59E0B",
               "DEGRADED": "#F97316", "CRITICAL": "#EF4444", "OVERDUE": "#EF4444", "DUE_7D": "#F97316", "DUE_14D": "#F59E0B",
               "OK": "#10B981", "PASS": "#10B981", "FAILED": "#EF4444", "STALE": "#F59E0B"}
STATE_LABEL = {"NO_REPORTED_ISSUE": "NO REPORTED ISSUE", "AT_RISK": "AT RISK", "DUE_7D": "DUE ≤7D", "DUE_14D": "DUE ≤14D"}

CSS = f"""
<style>
.block-container {{padding-top: 1.6rem; max-width: 1400px;}}
.s-card {{background:{CARD}; border:1px solid #1E2C4D; border-radius:14px; padding:16px 18px; height:100%;}}
.s-kpi-l {{color:{MUTED}; font-size:.78rem; letter-spacing:.06em; text-transform:uppercase;}}
.s-kpi-v {{color:{TEXT}; font-size:1.9rem; font-weight:700; line-height:1.2;}}
.s-kpi-s {{color:{MUTED}; font-size:.78rem;}}
.s-chip {{display:inline-block; padding:2px 10px; border-radius:999px; font-size:.75rem; font-weight:700; letter-spacing:.03em;}}
.s-tag {{display:inline-block; padding:1px 8px; border-radius:6px; font-size:.7rem; border:1px solid #33456B; color:{MUTED}; margin-left:6px;}}
.s-hdr {{display:flex; align-items:baseline; gap:12px; margin-bottom:.2rem;}}
.s-hdr h1 {{font-size:1.65rem; margin:0;}}
.s-sub {{color:{MUTED}; margin-bottom:1rem;}}
.s-banner {{background:#1A2547; border-left:4px solid {CYAN}; padding:8px 14px; border-radius:8px; color:{TEXT}; font-size:.85rem; margin-bottom:12px;}}
.s-warn {{border-left-color:#F59E0B;}}
</style>"""


def setup():
    st.markdown(CSS, unsafe_allow_html=True)


def chip(state):
    s = str(state)
    c = STATE_COLOR.get(s, "#94A3B8")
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
    fig.update_layout(template="plotly_dark", paper_bgcolor=CARD, plot_bgcolor=CARD, height=h, margin=dict(l=10, r=10, t=36, b=10),
                      font=dict(color=TEXT), legend=dict(orientation="h", y=-0.15))
    return fig
