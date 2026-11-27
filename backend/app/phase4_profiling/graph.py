"""Entity-relationship graph (NetworkX) with centrality and community analysis.

Nodes: the device user, contacts (phone/jid), web domains and places.
Edges: user -> entity interaction counts, plus entity <-> entity links when two entities
appear within `window_minutes` of each other (e.g. a call right after visiting a site).
"""
from __future__ import annotations

from datetime import timedelta

import networkx as nx
from networkx.algorithms import community

from ..common import Event

USER = "device_user"


def _entity(e: Event) -> tuple[str, str] | None:
    if e.kind in ("message", "call") and e.counterparty:
        return f"contact:{e.counterparty}", "contact"
    if e.kind == "visit" and e.counterparty:
        return f"domain:{e.counterparty}", "domain"
    if e.kind == "location" and "lat" in e.meta:
        return f"place:{round(e.meta['lat'], 2)},{round(e.meta['lon'], 2)}", "place"
    return None


def build_graph(events: list[Event], window_minutes: int = 15) -> nx.Graph:
    g = nx.Graph()
    g.add_node(USER, type="user")
    timed: list[tuple[Event, str]] = []
    for e in events:
        if e.noise:
            continue
        ent = _entity(e)
        if not ent:
            continue
        node, ntype = ent
        if node not in g:
            g.add_node(node, type=ntype, events=0, deleted=0, night=0, priority_sum=0.0)
        a = g.nodes[node]
        a["events"] += 1
        a["deleted"] += int(e.deleted)
        a["night"] += int(e.ts.hour >= 23 or e.ts.hour < 5)
        a["priority_sum"] += e.priority
        if g.has_edge(USER, node):
            g[USER][node]["weight"] += 1
        else:
            g.add_edge(USER, node, weight=1, kind="interaction")
        timed.append((e, node))
    win = timedelta(minutes=window_minutes)
    for i, (e1, n1) in enumerate(timed):
        for e2, n2 in timed[i + 1:]:
            if e2.ts - e1.ts > win:
                break
            if n1 != n2 and g.nodes[n1]["type"] != g.nodes[n2]["type"]:
                if g.has_edge(n1, n2):
                    g[n1][n2]["weight"] += 1
                else:
                    g.add_edge(n1, n2, weight=1, kind="co-occurrence")
    for n, a in g.nodes(data=True):
        if n != USER and a["events"]:
            a["avg_priority"] = round(a["priority_sum"] / a["events"], 1)
    return g


def analyse_graph(g: nx.Graph) -> dict:
    others = [n for n in g.nodes if n != USER]
    if not others:
        return {"centrality": {}, "communities": []}
    deg = nx.degree_centrality(g)
    btw = nx.betweenness_centrality(g, weight=None)
    pr = nx.pagerank(g, weight="weight")
    h = g.subgraph(others).copy()
    comms = []
    if h.number_of_edges():
        comms = [sorted(c) for c in community.greedy_modularity_communities(h, weight="weight")]
    centrality = {n: {"degree": round(deg[n], 3), "betweenness": round(btw[n], 3), "pagerank": round(pr[n], 3)} for n in others}
    return {"centrality": centrality, "communities": comms}


def graph_to_json(g: nx.Graph, analysis: dict | None = None) -> dict:
    cent = (analysis or {}).get("centrality", {})
    return {
        "nodes": [{"id": n, **{k: v for k, v in a.items() if k != "priority_sum"}, **cent.get(n, {})} for n, a in g.nodes(data=True)],
        "edges": [{"source": u, "target": v, **d} for u, v, d in g.edges(data=True)],
    }
