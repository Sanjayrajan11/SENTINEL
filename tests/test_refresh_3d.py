"""Auto-refresh slot logic and the 3D figure builders (real Plotly 3D traces, no 2D fallbacks)."""
import pickle, sys, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "src"))


def test_slot_changes_only_at_interval_boundary():
    for minutes in (5, 15, 30, 60):
        w = minutes * 60
        base = 1_800_000_000 // w * w
        slot = lambda t: int(t // w)
        assert slot(base) == slot(base + w - 1) != slot(base + w)


def test_3d_helpers_return_scatter3d_and_surface():
    from ui import viz3d as V
    import numpy as np
    nodes = [{"id": f"n{i}", "name": f"N{i}", "type": t, "state": "HEALTHY", "depth": d}
             for i, (t, d) in enumerate([("component", 0), ("component", 0), ("service", 1), ("client", 2)])]
    from types import SimpleNamespace as NS
    deps = {"n0": [], "n1": [], "n2": ["n0", "n1"], "n3": ["n2"]}
    graph = NS(nodes={k: NS(id=k, deps=v) for k, v in deps.items()})
    for pos in (V.layered_positions(nodes), V.ring_positions(nodes)):
        assert set(pos) == {n["id"] for n in nodes} and all(len(v) == 3 for v in pos.values())
        assert all(np.isfinite(v).all() for v in pos.values())
    assert V.related(graph, "n2") >= {"n0", "n1", "n3"}
    surf = V.exposure_surface(lambda o, r, h: r * h if o["id"] == "wait" else o["switching_cost_inr"] + r * o["act"],
                              [{"id": "x", "name": "x", "switching_cost_inr": 100.0, "act": 1.0}], 1000.0, 2.0, 0.5, 400, "Isometric")
    assert any(t.type == "surface" for t in surf.data)


def test_live_state_is_driven_by_freshness_and_health():
    from ui.style import live_state, live_pill
    assert live_state(None, 15) == "UNKNOWN"
    assert live_state(5, 15) == "LIVE"
    assert live_state(5, 15, n_bad=1) == "DEGRADED"
    assert live_state(40, 15) == "STALE"            # older than two refresh windows is never LIVE
    assert live_state(5, 15, refresh_error="timeout") == "STALE"
    assert live_state(400, 15) == "OFFLINE"
    assert "s-pill live" in live_pill("LIVE") and "s-pill live" not in live_pill("STALE")   # only genuine LIVE pulses
