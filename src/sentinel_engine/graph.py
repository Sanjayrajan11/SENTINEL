"""Business Digital Twin graph + cascade engine.

Nodes: LEAF (live vendor component), ALL (needs every dependency = AND), ANY (redundant = OR).
States, from best to worst:
  HEALTHY            observed operational on the vendor status page
  NO_REPORTED_ISSUE  vendor publishes no current issue (feeds without a per-component status) - NOT proof of availability
  UNKNOWN            no fresh observation, or a dependency loop
  AT_RISK            redundancy in use: one redundant path is down, another still works
  DEGRADED / CRITICAL
"""
from dataclasses import dataclass, field
from typing import Optional

STATES = ["HEALTHY", "NO_REPORTED_ISSUE", "UNKNOWN", "AT_RISK", "DEGRADED", "CRITICAL"]
RANK = {s: i for i, s in enumerate(STATES)}
IMPACTED = {"DEGRADED", "CRITICAL"}
OK_STATES = {"HEALTHY", "NO_REPORTED_ISSUE"}
MAX_PATHS = 25


@dataclass
class Node:
    id: str
    name: str
    mode: str                     # LEAF | ALL | ANY
    deps: list = field(default_factory=list)
    criticality: Optional[int] = None
    type: str = "node"            # component | node | service | client
    vendor: Optional[str] = None


@dataclass
class LeafObs:
    state: str
    evidence: list = field(default_factory=list)
    note: str = ""
    matched: list = field(default_factory=list)   # vendor component names this leaf matched (transparency)


@dataclass
class Result:
    state: str
    classification: str = "none"        # confirmed (observed at this leaf) | inferred (propagated) | none
    drivers: list = field(default_factory=list)
    cause_leaves: set = field(default_factory=set)
    unknown_leaves: set = field(default_factory=set)
    paths: list = field(default_factory=list)   # each path: [leaf, ..., this node]
    depth: int = 0
    redundancy_in_use: bool = False
    cycle: bool = False
    note: str = ""


class Graph:
    def __init__(self, nodes):
        self.nodes = {n.id: n for n in nodes}
        self.dup_ids = sorted({n.id for n in nodes if sum(1 for m in nodes if m.id == n.id) > 1})

    # ---------------------------------------------------------- validation
    def find_cycles(self):
        """Return each dependency loop once, e.g. [['a','b','a']]."""
        color, stack, cycles, seen = {}, [], [], set()

        def visit(nid):
            color[nid] = 1
            stack.append(nid)
            for d in self.nodes[nid].deps:
                if d not in self.nodes:
                    continue
                if color.get(d) == 1:
                    cyc = stack[stack.index(d):] + [d]
                    key = frozenset(cyc)
                    if key not in seen:
                        seen.add(key)
                        cycles.append(cyc)
                elif color.get(d) is None:
                    visit(d)
            stack.pop()
            color[nid] = 2

        for nid in self.nodes:
            if color.get(nid) is None:
                visit(nid)
        return cycles

    def validate(self):
        errors = [f"duplicate id: {d}" for d in self.dup_ids]
        for n in self.nodes.values():
            if n.mode not in ("LEAF", "ALL", "ANY"):
                errors.append(f"{n.id}: mode must be LEAF, ALL or ANY")
            if n.mode != "LEAF" and not n.deps:
                errors.append(f"{n.id}: no dependencies")
            for d in n.deps:
                if d not in self.nodes:
                    errors.append(f"{n.id}: unknown dependency '{d}'")
            if len(set(n.deps)) != len(n.deps):
                errors.append(f"{n.id}: repeated dependency")
        errors += ["dependency loop: " + " -> ".join(c) for c in self.find_cycles()]
        return errors

    # ---------------------------------------------------------- evaluation
    def evaluate(self, leaf_obs):
        """Compute every node's state from leaf observations. Loops are cut (node -> UNKNOWN, cycle=True)."""
        memo = {}
        for nid in self.nodes:
            self._eval(nid, leaf_obs, memo, ())
        return memo

    def _eval(self, nid, obs, memo, stack):
        if nid in memo:
            return memo[nid]
        if nid in stack:                                  # loop: stop here, never recurse forever
            return Result("UNKNOWN", cycle=True, note="dependency loop")
        node = self.nodes[nid]
        if node.mode == "LEAF":
            o = obs.get(nid) or LeafObs("UNKNOWN", note="no observation")
            r = Result(o.state, note=o.note)
            if o.state in IMPACTED or o.state == "AT_RISK":
                r.classification = "confirmed"
                r.cause_leaves = {nid}
                r.paths = [[nid]]
            if o.state == "UNKNOWN":
                r.unknown_leaves = {nid}
            memo[nid] = r
            return r

        kids = {d: self._eval(d, obs, memo, stack + (nid,)) for d in node.deps if d in self.nodes}
        ranks = {d: RANK[k.state] for d, k in kids.items()}
        cyc = any(k.cycle for k in kids.values())
        redundancy = False
        if node.mode == "ALL":
            worst = max(ranks.values())
            state = STATES[worst]
            drivers = [d for d, rk in ranks.items() if rk == worst]
        else:  # ANY: works if at least one dependency works
            best = min(ranks.values())
            state = STATES[best]
            drivers = [d for d, rk in ranks.items() if rk == best]
            lost = [d for d, k in kids.items() if k.state in IMPACTED]
            if state in OK_STATES and lost:
                state, drivers, redundancy = "AT_RISK", lost, True

        r = Result(state, drivers=sorted(drivers), cycle=cyc, redundancy_in_use=redundancy)
        if state in IMPACTED or state == "AT_RISK":
            r.classification = "inferred"
            for d in r.drivers:
                r.cause_leaves |= kids[d].cause_leaves
                for p in kids[d].paths:
                    if len(r.paths) < MAX_PATHS and p + [nid] not in r.paths:
                        r.paths.append(p + [nid])
            r.depth = max((len(p) - 1 for p in r.paths), default=0)
        if state == "UNKNOWN":
            for d in r.drivers:
                r.unknown_leaves |= kids[d].unknown_leaves
            if cyc and not r.unknown_leaves:
                r.note = "dependency loop"
        if not stack or not cyc:      # a result computed while cutting a loop depends on the entry point: don't reuse it
            memo[nid] = r
        return r

    def downstream(self, nid):
        """All nodes that (directly or indirectly) depend on nid. Deduplicated, loop-safe."""
        rev = {}
        for n in self.nodes.values():
            for d in n.deps:
                rev.setdefault(d, set()).add(n.id)
        out, todo = set(), [nid]
        while todo:
            x = todo.pop()
            for p in rev.get(x, ()):
                if p not in out:
                    out.add(p)
                    todo.append(p)
        return out
