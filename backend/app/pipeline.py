"""End-to-end pipeline: Phase 1 -> 5. Used by the API and by scripts/run_pipeline.py."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .phase1_artefacts.artefacts import parse_case_directory
from .phase2_timeline.timeline import build_timeline, sessions
from .phase3_prioritization.scoring import Prioritizer
from .phase4_profiling.graph import analyse_graph, build_graph, graph_to_json
from .phase4_profiling.leads import generate_leads
from .phase4_profiling.neo4j_export import to_cypher
from .phase4_profiling.profile import build_profile
from .phase5_reporting.rag import generate_summary


def run_case(case_id: str, case_dir: str | Path, recover_deleted: bool = True) -> dict:
    events = parse_case_directory(case_dir, recover_deleted=recover_deleted)          # Phase 1
    events = build_timeline(events)                                                    # Phase 2
    sess = sessions(events)
    events = Prioritizer().score(events)                                               # Phase 3
    profile = build_profile(events)                                                    # Phase 4
    g = build_graph(events)
    analysis = analyse_graph(g)
    leads = generate_leads(events, g, analysis)
    summary = generate_summary(events, leads, profile, sess)                           # Phase 5
    return {
        "id": case_id,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "timeline": [e.to_dict() for e in events],
        "sessions": sess,
        "profile": profile,
        "graph": graph_to_json(g, analysis),
        "communities": analysis["communities"],
        "leads": [l.to_dict() for l in leads],
        "summary": summary,
        "cypher": to_cypher(g, case_id),
    }
