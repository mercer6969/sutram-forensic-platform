"""Rule-based investigative lead generation on top of the entity graph and event priorities."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import networkx as nx

from ..common import Event
from .graph import USER


@dataclass
class Lead:
    id: str
    title: str
    score: float
    rationale: str
    entity: str
    evidence_ids: list[str] = field(default_factory=list)
    category: str = "general"

    def to_dict(self) -> dict:
        return asdict(self)


def generate_leads(events: list[Event], g: nx.Graph, analysis: dict, max_leads: int = 15) -> list[Lead]:
    by_entity: dict[str, list[Event]] = {}
    from .graph import _entity
    for e in events:
        if e.noise:
            continue
        ent = _entity(e)
        if ent:
            by_entity.setdefault(ent[0], []).append(e)

    cent = analysis.get("centrality", {})
    btw_vals = sorted((c["betweenness"] for c in cent.values()), reverse=True)
    btw_cut = btw_vals[min(2, len(btw_vals) - 1)] if btw_vals else 1
    comm_of = {n: i for i, c in enumerate(analysis.get("communities", [])) for n in c}

    leads: list[Lead] = []
    for node, evs in by_entity.items():
        a = g.nodes[node]
        reasons, score, cat = [], 0.0, "general"
        top_ids = [e.id for e in sorted(evs, key=lambda x: -x.priority)[:8]]
        if a.get("deleted", 0) >= 1:
            ratio = a["deleted"] / a["events"]
            reasons.append(f"{a['deleted']} of {a['events']} interactions were recovered from deleted data")
            score += 25 + 30 * ratio
            cat = "deleted-activity"
        if a.get("events", 0) >= 3 and a.get("night", 0) / a["events"] >= 0.5:
            reasons.append(f"{a['night']} of {a['events']} interactions occurred between 23:00 and 05:00")
            score += 20
            cat = "night-activity" if cat == "general" else cat
        if a.get("avg_priority", 0) >= 40:
            reasons.append(f"high average evidence priority ({a['avg_priority']})")
            score += min(30, a["avg_priority"] / 2)
            cat = "high-relevance" if cat == "general" else cat
        kw = sorted({k for e in evs for k in e.meta.get("keywords", [])})
        if kw:
            reasons.append("watch-list terms present: " + ", ".join(kw[:6]))
            score += 10
        c = cent.get(node, {})
        if c and c.get("betweenness", 0) >= btw_cut > 0:
            reasons.append("bridges otherwise separate entities in the interaction graph")
            score += 15
            cat = "bridge-entity" if cat == "general" else cat
        if not reasons:
            continue
        leads.append(Lead(id="", title=_title(node, cat), score=round(min(100.0, score), 1),
                          rationale="; ".join(reasons) + (f". Community {comm_of[node] + 1}." if node in comm_of else "."),
                          entity=node, evidence_ids=top_ids, category=cat))
    leads.sort(key=lambda l: -l.score)
    leads = leads[:max_leads]
    for i, l in enumerate(leads, 1):
        l.id = f"LD-{i:03d}"
    return leads


def _title(node: str, cat: str) -> str:
    kind, _, name = node.partition(":")
    label = {"contact": "Contact", "domain": "Website", "place": "Location"}.get(kind, kind)
    what = {"deleted-activity": "deleted activity involving", "night-activity": "night-time activity with",
            "high-relevance": "high-relevance evidence tied to", "bridge-entity": "linking entity",
            "general": "notable activity with"}[cat]
    return f"{what.capitalize()} {label.lower()} {name}"
