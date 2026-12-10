"""Static validation of the generated Power BI project (no Power BI needed): every visual field and every DAX reference exists
in the semantic model, relationships point at real columns, 7 pages, alt text + unique descending tab order on every visual,
image measures carry the ImageUrl category, and the model only reads pbi_* views. Desktop rendering is verified separately."""
import json, re, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "powerbi"))


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    import build_pbip
    build_pbip.OUT = tmp_path_factory.mktemp("pbip") / "SENTINEL"
    return build_pbip.build(), build_pbip


def parse_model(root):
    tables = {}
    for f in (root / "SENTINEL.SemanticModel" / "definition" / "tables").glob("*.tmdl"):
        txt = f.read_text(encoding="utf-8")
        name = re.match(r"table '?([^'\n]+)'?", txt).group(1)
        cols = set(re.findall(r"^\tcolumn '?([^'\n]+?)'?$", txt, re.M))
        meas = {m: (re.search(rf"^\tmeasure '?{re.escape(m)}'? = (.*?)(?=^\t\S|\Z)", txt, re.M | re.S).group(1))
                for m in re.findall(r"^\tmeasure '?([^'=\n]+?)'? =", txt, re.M)}
        cats = dict(re.findall(r"^\tmeasure '?([^'=\n]+?)'? =.*?\n(?:\t\t.*\n)*?\t\tdataCategory: (\w+)", txt, re.M))
        src = re.findall(r'Item="([^"]+)"', txt)
        tables[name] = {"cols": cols, "meas": meas, "cats": cats, "src": src, "txt": txt}
    return tables


def test_model_tables_columns_and_sources(built):
    root, b = built
    t = parse_model(root)
    assert set(b.SPEC) <= set(t) and {"Hourly Exposure", "Affected Fraction", "Outage Hours"} <= set(t)
    for v, cols in b.SPEC.items():
        assert t[v]["cols"] == {c for c, _ in cols}, v
        assert t[v]["src"] == [v] and v.startswith("pbi_")          # DirectQuery reads only the pbi_* views
        assert "mode: directQuery" in t[v]["txt"]


def test_every_dax_reference_exists(built):
    root, _ = built
    t = parse_model(root)
    all_meas = {m for x in t.values() for m in x["meas"]}
    assert len(all_meas) == sum(len(x["meas"]) for x in t.values())       # measure names unique model-wide
    for tn, x in t.items():
        for m, dax in x["meas"].items():
            for qt, ut, col in re.findall(r"(?:'([^']+)'|\b([A-Za-z_]\w*))\[([^\]]+)\]", dax):
                tab = qt or ut
                if tab:
                    assert tab in t and (col in t[tab]["cols"] or col in t[tab]["meas"]), f"{tn}.{m}: {tab}[{col}]"
            local = set(re.findall(r'"(@\w+)"', dax))                       # ADDCOLUMNS columns defined inside the measure
            for ref in re.findall(r"(?<![\w'\]])\[([^\]]+)\]", dax):
                assert ref in all_meas or ref in local, f"{tn}.{m}: [{ref}]"


def test_image_measures_have_imageurl_category(built):
    root, _ = built
    t = parse_model(root)
    imgs = [(tn, m) for tn, x in t.items() for m in x["meas"] if "Image" in m]
    assert len(imgs) >= 10
    for tn, m in imgs:
        assert t[tn]["cats"].get(m) == "ImageUrl", (tn, m)


def test_relationships_point_at_real_columns(built):
    root, _ = built
    t = parse_model(root)
    rel = (root / "SENTINEL.SemanticModel" / "definition" / "relationships.tmdl").read_text(encoding="utf-8")
    pairs = re.findall(r"fromColumn: (\w+)\.(\w+)\n\ttoColumn: (\w+)\.(\w+)", rel)
    assert len(pairs) >= 10
    for ft, fc, tt, tc in pairs:
        assert fc in t[ft]["cols"] and tc in t[tt]["cols"]


def test_report_pages_visuals_fields_alt_text_tab_order(built):
    root, _ = built
    t = parse_model(root)
    d = root / "SENTINEL.Report" / "definition"
    pages = json.loads((d / "pages" / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
    assert len(pages) == 7
    for p in pages:
        page = json.loads((d / "pages" / p / "page.json").read_text(encoding="utf-8"))
        assert page["displayName"] and page["objects"]["background"]
        vis = [json.loads(f.read_text(encoding="utf-8")) for f in (d / "pages" / p / "visuals").glob("*/visual.json")]
        assert len(vis) >= 4, p
        tabs = [v["position"]["tabOrder"] for v in vis]
        assert len(set(tabs)) == len(tabs)
        top_left = min(vis, key=lambda v: (v["position"]["y"] // 40, v["position"]["x"]))
        assert top_left["position"]["tabOrder"] == max(tabs)              # Desktop focuses the highest tabOrder first
        for v in vis:
            alt = v["visual"]["visualContainerObjects"]["general"][0]["properties"]["altText"]["expr"]["Literal"]["Value"]
            assert len(alt) > 10
            for role in v["visual"]["query"]["queryState"].values():
                for pr in role["projections"]:
                    f = pr["field"]; kind = "Measure" if "Measure" in f else "Column"
                    ent = f[kind]["Expression"]["SourceRef"]["Entity"]; prop = f[kind]["Property"]
                    assert ent in t, (p, ent)
                    assert prop in (t[ent]["meas"] if kind == "Measure" else t[ent]["cols"]), (p, ent, prop)
        if p != "counterfactual":
            assert any("Image" in json.dumps(v) for v in vis) or p == "cloud_vendor", p


def test_page_images_and_provider_switching_cover_all_assets(built):
    root, b = built
    sys.path.insert(0, str(ROOT / "src"))
    import svg_assets
    t = parse_model(root)
    page_measures = [m for m in t["pbi_kpi"]["meas"] if m.startswith("Page Image ")]
    assert sorted(m.replace("Page Image ", "") for m in page_measures) == sorted(svg_assets.PAGES)
    assert "provider_asset_key" in t["pbi_vendor_live"]["cols"] and "Risk Image" in t["pbi_vendor_live"]["meas"]
    states = json.dumps(b.SPEC["pbi_dim_state"])
    assert "risk_asset_key" in states


def test_auto_page_refresh_and_counts(built):
    root, b = built
    pages = sorted((root / "SENTINEL.Report" / "definition" / "pages").glob("*/page.json"))
    assert len(pages) == 7
    for pj in pages:
        objs = json.loads(pj.read_text(encoding="utf-8"))["objects"]
        pr = objs["pageRefresh"][0]["properties"]
        assert pr["show"]["expr"]["Literal"]["Value"] == "true"
        assert pr["duration"]["expr"]["Literal"]["Value"] == "'PT1M'"
    t = parse_model(root)
    allm = {m: d for tb in t.values() for m, d in tb["meas"].items()}
    for m in ["KEV Due 14d", "Runs Not OK 24h", "Quarantined Timings", "Services Not OK", "Open Incidents"]:
        assert allm[m].split("\n")[0].rstrip().endswith("+ 0"), m            # count cards show 0, never (Blank)
    assert "HASONEVALUE ( pbi_cf_options[service_id] )" in allm["Decision Label"]
    assert "ALLSELECTED ( pbi_cf_options )" not in allm["Option Rank"] + allm["Decision Label"]   # whole-table DQ iteration failed in Desktop (union all type mismatch)
    assert "NOT ok" in allm["Break-even Hours"]               # infeasible / unsafe options get no break-even


def test_monochrome_theme_and_slicer_fixes(built):
    root, bp = built
    blob = "".join(f.read_text(encoding="utf-8") for f in root.rglob("*.json"))
    for navy in ("#0B1426", "#111D35", "#1E2C4D", "#22D3EE", "#E6EDF7"):
        assert navy not in blob, navy
    slicers = [json.loads(f.read_text(encoding="utf-8")) for f in root.rglob("visual.json")]
    slicers = [v for v in slicers if v["visual"]["visualType"] == "slicer"]
    assert slicers
    for v in slicers:                                    # readable slider / list text on dark cards
        assert "#FFFFFF" in json.dumps(v["visual"]["objects"]["items"])
        assert "#FFFFFF" in json.dumps(v["visual"]["objects"]["numericInputStyle"])
    dims = [v for v in slicers if "filterConfig" in v]   # real dimension slicers hide the DirectQuery (Blank) member
    assert len(dims) >= 4
    for v in dims:
        assert '"null"' in json.dumps(v["filterConfig"])
