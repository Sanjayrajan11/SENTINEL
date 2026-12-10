"""Load and validate config/*.yaml into a Graph plus settings. Invalid config never runs."""
from pathlib import Path
import yaml
from .graph import Graph, Node

KNOWN_VENDORS = {"github", "cloudflare", "atlassian", "openai", "zoom", "slack", "aws", "azure", "gcp", "jira"}


def load(config_dir):
    d = Path(config_dir)
    y = lambda f: yaml.safe_load((d / f).read_text(encoding="utf-8"))
    return {"stack": y("stack.yaml"), "assumptions": y("assumptions.yaml"),
            "sla": y("sla_catalog.yaml"), "playbooks": y("playbooks.yaml")}


def build_graph(stack):
    nodes = [Node(c["id"], c.get("name", c["id"]), "LEAF", [], None, "component", c["vendor"]) for c in stack.get("components", [])]
    nodes += [Node(n["id"], n.get("name", n["id"]), n["mode"].upper(), list(n["depends_on"]), n.get("criticality"),
                   n.get("type", "node")) for n in stack.get("nodes", [])]
    nodes += [Node(c["id"], c.get("name", c["id"]), "ALL", list(c["depends_on"]), None, "client") for c in stack.get("clients", [])]
    return Graph(nodes)


def validate(cfg):
    st, a = cfg["stack"], cfg["assumptions"]
    g = build_graph(st)
    errs = g.validate()
    for c in st.get("components", []):
        if c["vendor"] not in KNOWN_VENDORS:
            errs.append(f"{c['id']}: vendor '{c['vendor']}' has no live source")
        if not c.get("match"):
            errs.append(f"{c['id']}: empty match list")
    for n in st.get("nodes", []):
        if n.get("criticality") is not None and n["criticality"] not in (1, 2, 3):
            errs.append(f"{n['id']}: criticality must be 1, 2 or 3")
    for c in st.get("clients", []):
        if not (isinstance(c.get("sla_restore_hours"), (int, float)) and c["sla_restore_hours"] > 0):
            errs.append(f"{c['id']}: sla_restore_hours must be > 0")
    services = {n.id for n in g.nodes.values() if n.type == "service"}
    for s in st.get("software", []):
        if s["service"] not in g.nodes:
            errs.append(f"software {s['vendor']}/{s['product']}: unknown service '{s['service']}'")
    for sid, e in (a.get("exposure") or {}).items():
        if sid not in services:
            errs.append(f"exposure: unknown service '{sid}'")
        if not 0 <= e.get("affected_fraction", -1) <= 1:
            errs.append(f"exposure.{sid}: affected_fraction must be 0..1")
    for sid, opts in (a.get("options") or {}).items():
        if sid not in services:
            errs.append(f"options: unknown service '{sid}'")
        for o in opts:
            for k in ("id", "activation_hours", "residual_fraction", "switching_cost", "feasible", "safety_ok", "confidence"):
                if k not in o:
                    errs.append(f"options.{sid}.{o.get('id')}: missing '{k}'")
            if not 0 <= o.get("residual_fraction", -1) <= 1:
                errs.append(f"options.{sid}.{o.get('id')}: residual_fraction must be 0..1")
    ids = [e["id"] for e in cfg["sla"]["entries"]]
    if len(ids) != len(set(ids)):
        errs.append("sla_catalog: duplicate ids")
    for e in cfg["sla"]["entries"]:
        if e.get("status") == "PUBLISHED":
            for k in ("source_url", "commitment_pct", "tiers", "claim_window"):
                if k not in e:
                    errs.append(f"sla {e['id']}: PUBLISHED entry missing {k}")
    return g, errs
