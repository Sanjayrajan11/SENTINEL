"""Cascade engine: loops, shared dependencies, AND/OR redundancy. Fixtures only (no real incidents)."""
from sentinel_engine.graph import Graph, Node, LeafObs

def G(*nodes): return Graph(list(nodes))
L = lambda i, v="x": Node(i, i, "LEAF", [], None, "component", v)

def test_cycle_detected_and_evaluation_terminates():
    g = G(L("a"), Node("x", "x", "ALL", ["a", "y"]), Node("y", "y", "ALL", ["x"]))
    assert any(set(c) >= {"x", "y"} for c in g.find_cycles())
    assert any("dependency loop" in e for e in g.validate())
    r = g.evaluate({"a": LeafObs("HEALTHY")})          # must return, not recurse forever
    assert r["x"].state == "UNKNOWN" and r["y"].state == "UNKNOWN"

def test_self_loop():
    g = G(Node("s", "s", "ALL", ["s"]))
    assert g.find_cycles() and g.evaluate({})["s"].state == "UNKNOWN"

def test_shared_dependency_counted_once():
    # diamond: client -> (p, q) -> shared leaf
    g = G(L("leaf"), Node("p", "p", "ALL", ["leaf"], 3, "service"), Node("q", "q", "ALL", ["leaf"], 3, "service"),
          Node("c", "c", "ALL", ["p", "q"], None, "client"))
    r = g.evaluate({"leaf": LeafObs("CRITICAL")})
    assert r["c"].state == "CRITICAL"
    assert r["c"].cause_leaves == {"leaf"}                        # one root cause, not two
    assert sorted(r["c"].paths) == [["leaf", "p", "c"], ["leaf", "q", "c"]]
    assert r["c"].depth == 2 and r["c"].classification == "inferred" and r["leaf"].classification == "confirmed"
    assert g.downstream("leaf") == {"p", "q", "c"}

def test_redundancy_any_one_down_is_at_risk_both_down_is_impacted():
    g = G(L("aws"), L("gcp"), Node("compute", "compute", "ANY", ["aws", "gcp"]), Node("pay", "pay", "ALL", ["compute"], 3, "service"))
    r = g.evaluate({"aws": LeafObs("CRITICAL"), "gcp": LeafObs("NO_REPORTED_ISSUE")})
    assert r["compute"].state == "AT_RISK" and r["compute"].redundancy_in_use and r["pay"].state == "AT_RISK"
    r = g.evaluate({"aws": LeafObs("CRITICAL"), "gcp": LeafObs("DEGRADED")})
    assert r["compute"].state == "DEGRADED"                       # best surviving path decides
    assert r["pay"].state == "DEGRADED" and r["pay"].cause_leaves == {"gcp"}

def test_and_requires_all():
    g = G(L("cdn"), L("dns"), Node("edge", "edge", "ALL", ["cdn", "dns"]))
    assert g.evaluate({"cdn": LeafObs("HEALTHY"), "dns": LeafObs("DEGRADED")})["edge"].state == "DEGRADED"
    assert g.evaluate({"cdn": LeafObs("HEALTHY"), "dns": LeafObs("HEALTHY")})["edge"].state == "HEALTHY"

def test_unknown_never_becomes_healthy_under_and_but_redundancy_can_cover_it():
    g = G(L("a"), L("b"), Node("and", "and", "ALL", ["a", "b"]), Node("or", "or", "ANY", ["a", "b"]))
    r = g.evaluate({"a": LeafObs("HEALTHY")})                     # b has no observation
    assert r["b"].state == "UNKNOWN" and r["and"].state == "UNKNOWN" and r["and"].unknown_leaves == {"b"}
    assert r["or"].state == "HEALTHY"

def test_validate_unknown_dependency_and_duplicates():
    g = G(L("a"), L("a"), Node("s", "s", "ALL", ["zzz"]))
    errs = g.validate()
    assert any("duplicate id" in e for e in errs) and any("unknown dependency" in e for e in errs)
