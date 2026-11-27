"""Export the entity graph to Neo4j (Cypher script, or direct push if the driver is installed)."""
from __future__ import annotations

import json

import networkx as nx

LABELS = {"user": "User", "contact": "Contact", "domain": "Domain", "place": "Place"}


def to_cypher(g: nx.Graph, case_id: str) -> str:
    lines = [f"// case {case_id}"]
    for n, a in g.nodes(data=True):
        props = {k: v for k, v in a.items() if k not in ("type", "priority_sum")}
        props.update(id=n, case=case_id)
        lines.append(f"MERGE (n:{LABELS.get(a.get('type'), 'Entity')} {{id: {json.dumps(n)}, case: {json.dumps(case_id)}}}) "
                     f"SET n += {json.dumps(props)};")
    for u, v, d in g.edges(data=True):
        rel = "INTERACTED_WITH" if d.get("kind") == "interaction" else "CO_OCCURRED_WITH"
        lines.append(f"MATCH (a {{id: {json.dumps(u)}, case: {json.dumps(case_id)}}}), (b {{id: {json.dumps(v)}, case: {json.dumps(case_id)}}}) "
                     f"MERGE (a)-[r:{rel}]->(b) SET r.weight = {d.get('weight', 1)};")
    return "\n".join(lines)


def push_to_neo4j(g: nx.Graph, case_id: str, uri: str, user: str, password: str) -> int:
    from neo4j import GraphDatabase  # type: ignore
    stmts = [s for s in to_cypher(g, case_id).split(";\n") if s and not s.startswith("//")]
    with GraphDatabase.driver(uri, auth=(user, password)) as driver, driver.session() as session:
        for s in stmts:
            session.run(s.rstrip(";"))
    return len(stmts)
