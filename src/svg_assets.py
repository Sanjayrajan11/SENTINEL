"""Original isometric 2.5D SVG illustrations, generated in code (no third-party art, no logos).
Kinds: page (7 page themes), provider (one per verified vendor), risk (healthy / degraded / critical / unknown).
They are labelled 'isometric 2.5D' - not true 3D - and never claim to show real infrastructure.
Writes assets/svg/<kind>_<key>.svg and assets/assets.json (key, kind, label, data URI for Power BI image URLs)."""
import json, math
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
NAVY, PANEL, GRID = "#000000", "#1C1C1C", "#333333"   # names kept; monochrome palette
RISK = {"healthy": ("#10B981", "HEALTHY", "check"), "degraded": ("#F97316", "DEGRADED", "warn"),
        "critical": ("#EF4444", "CRITICAL", "cross"), "unknown": ("#94A3B8", "UNKNOWN", "q")}
PROVIDERS = {"github": ("GitHub", "#E5E5E5"), "cloudflare": ("Cloudflare", "#D4D4D4"), "atlassian": ("Atlassian", "#BDBDBD"),
             "jira": ("Atlassian Jira", "#A3A3A3"), "openai": ("OpenAI", "#F5F5F5"), "zoom": ("Zoom", "#CFCFCF"),
             "slack": ("Slack", "#E5E5E5"), "aws": ("Amazon Web Services", "#D4D4D4"), "azure": ("Microsoft Azure", "#FFFFFF"),
             "gcp": ("Google Cloud", "#CFCFCF")}
PAGES = {"command_center": ("Executive Command Center", "#FFFFFF", "tower"), "cloud_vendor": ("Live Cloud and Vendor Intelligence", "#CFCFCF", "cloud"),
         "digital_twin": ("Business Digital Twin and Cascade", "#E5E5E5", "network"), "cyber_risk": ("Cyber Risk", "#F5F5F5", "shield"),
         "counterfactual": ("Counterfactual Decision Engine", "#D4D4D4", "scales"), "sla_recovery": ("SLA Recovery Intelligence", "#BDBDBD", "ledger"),
         "data_reliability": ("Data Reliability Center", "#BDBDBD", "pipes")}

C30, S30 = math.cos(math.radians(30)), math.sin(math.radians(30))


def iso(x, y, z, s=20, ox=0, oy=0):
    return ox + (x - y) * C30 * s, oy + (x + y) * S30 * s - z * s


def shade(hex_, f):
    h = hex_.lstrip("#"); r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(c * f))) for c in (r, g, b))


def box(x, y, z, w, d, h, color, s=20, ox=0, oy=0, op=1.0):
    P = lambda a, b, c: "%.1f,%.1f" % iso(a, b, c, s, ox, oy)
    top = [P(x, y, z + h), P(x + w, y, z + h), P(x + w, y + d, z + h), P(x, y + d, z + h)]
    left = [P(x, y + d, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x, y + d, z + h)]
    right = [P(x + w, y, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x + w, y, z + h)]
    return (f'<polygon points="{" ".join(left)}" fill="{shade(color, .62)}" opacity="{op}"/>'
            f'<polygon points="{" ".join(right)}" fill="{shade(color, .80)}" opacity="{op}"/>'
            f'<polygon points="{" ".join(top)}" fill="{color}" opacity="{op}" stroke="{shade(color, 1.25)}" stroke-width=".6"/>')


def floor(n, s, ox, oy):
    out = []
    for i in range(n + 1):
        a = iso(i, 0, 0, s, ox, oy); b = iso(i, n, 0, s, ox, oy); c = iso(0, i, 0, s, ox, oy); d = iso(n, i, 0, s, ox, oy)
        out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<line x1="{c[0]:.1f}" y1="{c[1]:.1f}" x2="{d[0]:.1f}" y2="{d[1]:.1f}" stroke="{GRID}" stroke-width="1"/>')
    return "".join(out)


def glyph(kind, cx, cy, color):
    if kind == "check":
        return f'<path d="M{cx-9},{cy} l6,7 l13,-15" fill="none" stroke="{color}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'
    if kind == "warn":
        return (f'<path d="M{cx},{cy-12} l12,21 h-24 z" fill="none" stroke="{color}" stroke-width="3.2" stroke-linejoin="round"/>'
                f'<line x1="{cx}" y1="{cy-4}" x2="{cx}" y2="{cy+3}" stroke="{color}" stroke-width="3" stroke-linecap="round"/><circle cx="{cx}" cy="{cy+6.5}" r="1.7" fill="{color}"/>')
    if kind == "cross":
        return f'<path d="M{cx-9},{cy-9} l18,18 M{cx+9},{cy-9} l-18,18" stroke="{color}" stroke-width="4" stroke-linecap="round"/>'
    return f'<text x="{cx}" y="{cy+8}" text-anchor="middle" font-family="Segoe UI,Arial" font-size="24" font-weight="700" fill="{color}">?</text>'


def frame(w, h, body, title, sub, accent):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{title}">'
            f'<title>{title} (isometric 2.5D illustration)</title>'
            f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{PANEL}"/><stop offset="1" stop-color="{NAVY}"/></linearGradient>'
            f'<radialGradient id="glow" cx=".5" cy=".55" r=".5"><stop offset="0" stop-color="{accent}" stop-opacity=".22"/><stop offset="1" stop-color="{accent}" stop-opacity="0"/></radialGradient></defs>'
            f'<rect width="{w}" height="{h}" rx="14" fill="url(#g)"/><ellipse cx="{w/2}" cy="{h*.58}" rx="{w*.45}" ry="{h*.36}" fill="url(#glow)"/>'
            f'{body}'
            f'<text x="16" y="{h-30}" font-family="Segoe UI,Arial" font-size="15" font-weight="700" fill="#FFFFFF">{title}</text>'
            f'<text x="16" y="{h-12}" font-family="Segoe UI,Arial" font-size="11" fill="#B3B3B3">{sub}</text></svg>')


def risk_svg(key):
    color, label, g = RISK[key]
    W, H = 260, 200; s, ox, oy = 22, 130, 70
    body = floor(4, s, ox, oy - 0) + box(1, 1, 0, 2, 2, 1.6, color, s, ox, oy) + box(1.35, 1.35, 1.6, 1.3, 1.3, .5, shade(color, 1.15), s, ox, oy)
    cx, cy = iso(2, 2, 2.6, s, ox, oy)
    body += f'<circle cx="{cx:.1f}" cy="{cy-24:.1f}" r="19" fill="{NAVY}" stroke="{color}" stroke-width="2.5"/>' + glyph(g, cx, cy - 24, color)
    return frame(W, H, body, label, "risk state · isometric 2.5D", color)


def provider_svg(key):
    name, color = PROVIDERS[key]
    W, H = 260, 200; s, ox, oy = 18, 130, 40
    body = floor(5, s, ox, oy)
    for i, (x, y) in enumerate([(0.6, 0.6), (2.2, 0.6), (0.6, 2.2), (2.2, 2.2)]):
        hgt = 1.4 + (sum(map(ord, key)) * (i + 3) % 5) * 0.35
        body += box(x, y, 0, 1.3, 1.3, hgt, shade(color, .75 + .08 * i), s, ox, oy)
        for k in range(int(hgt / .45)):
            a = iso(x + 1.3, y + .25, .25 + k * .45, s, ox, oy); b = iso(x + 1.3, y + 1.05, .25 + k * .45, s, ox, oy)
            body += f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{NAVY}" stroke-width="1.4" opacity=".55"/>'
    body += box(3.9, 1.4, 0, .8, .8, .5, color, s, ox, oy)
    return frame(W, H, body, name, "status source · isometric 2.5D (not a logo)", color)


def page_svg(key):
    title, color, motif = PAGES[key]
    W, H = 420, 220; s, ox, oy = 20, 210, 36
    body = floor(6, s, ox, oy)
    if motif == "tower":
        for i, h in enumerate([1.2, 2.4, 3.6, 2.0]):
            body += box(.6 + i * 1.3, 2.2, 0, 1, 1, h, shade(color, .7 + .1 * i), s, ox, oy)
    elif motif == "cloud":
        for x, y, h in [(1, 1, 1), (2.6, 1, 1.6), (1, 2.6, 1.6), (2.6, 2.6, 2.4), (4.2, 1.8, 1.2)]:
            body += box(x, y, 0, 1.2, 1.2, h, shade(color, .75), s, ox, oy)
    elif motif == "network":
        pts = [(1, 1), (4, 1), (2.5, 3), (1, 5), (4.5, 4.5)]
        for (a, b) in [(0, 2), (1, 2), (2, 3), (2, 4)]:
            p, q = iso(*pts[a], .4, s, ox, oy), iso(*pts[b], .4, s, ox, oy)
            body += f'<line x1="{p[0]:.1f}" y1="{p[1]:.1f}" x2="{q[0]:.1f}" y2="{q[1]:.1f}" stroke="{color}" stroke-width="2" opacity=".7"/>'
        for x, y in pts:
            body += box(x - .4, y - .4, 0, .8, .8, .8, color, s, ox, oy)
    elif motif == "shield":
        body += box(1.5, 1.5, 0, 3, 3, .4, shade(color, .6), s, ox, oy) + box(2.2, 2.2, .4, 1.6, 1.6, 2.2, color, s, ox, oy)
        cx, cy = iso(3, 3, 3.1, s, ox, oy)
        body += f'<path d="M{cx},{cy-18} l14,6 v9 c0,9 -7,14 -14,17 c-7,-3 -14,-8 -14,-17 v-9 z" fill="{NAVY}" stroke="{color}" stroke-width="2.4"/>'
    elif motif == "scales":
        body += box(2.6, 2.6, 0, .8, .8, 2.6, shade(color, .8), s, ox, oy) + box(.8, 1.2, 0, 1.4, 1.4, 1.0, color, s, ox, oy) + box(4.0, 3.4, 0, 1.4, 1.4, 1.8, shade(color, .7), s, ox, oy)
    elif motif == "ledger":
        for i in range(4):
            body += box(1.4, 1.4, i * .45, 3.2, 2.2, .35, shade(color, .65 + .1 * i), s, ox, oy)
    else:  # pipes
        for i in range(3):
            body += box(.8 + i * 1.6, 1, 0, .7, 4, .7, shade(color, .7 + .1 * i), s, ox, oy)
        body += box(.6, 4.6, 0, 5, 1, 1.4, color, s, ox, oy)
    return frame(W, H, body, title, "SENTINEL · isometric 2.5D page illustration", color)


def data_uri(svg):
    return "data:image/svg+xml;utf8," + quote(svg, safe=" =:/;,.'()-_")


def build(out_dir=None):
    out_dir = Path(out_dir or ROOT / "assets")
    (out_dir / "svg").mkdir(parents=True, exist_ok=True)
    rows = []
    for kind, keys, fn, label in (("risk", RISK, risk_svg, lambda k: RISK[k][1]), ("provider", PROVIDERS, provider_svg, lambda k: PROVIDERS[k][0]),
                                  ("page", PAGES, page_svg, lambda k: PAGES[k][0])):
        for k in keys:
            svg = fn(k)
            (out_dir / "svg" / f"{kind}_{k}.svg").write_text(svg, encoding="utf-8")
            rows.append({"asset_key": f"{kind}_{k}", "kind": kind, "item_key": k, "label": label(k), "svg_chars": len(svg), "data_uri": data_uri(svg)})
    (out_dir / "assets.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return rows


if __name__ == "__main__":
    r = build(); print(len(r), "assets; max data URI chars", max(x["data_uri"].__len__() for x in r))
