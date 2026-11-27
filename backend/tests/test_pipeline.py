from app.phase2_timeline.timeline import build_timeline, sessions, to_timesketch_csv
from app.phase1_artefacts.artefacts import parse_case_directory
from app.phase3_prioritization.multilingual import detect_script, keyword_hits, regex_entities
from app.phase3_prioritization.scoring import Prioritizer
from app.phase4_profiling.neo4j_export import to_cypher
from app.pipeline import run_case


def test_timeline_sorted_and_sessions(sample_case):
    tl = build_timeline(parse_case_directory(sample_case))
    assert [e.ts for e in tl] == sorted(e.ts for e in tl)
    assert sum(s["count"] for s in sessions(tl)) == len(tl)
    assert to_timesketch_csv(tl).splitlines()[0].startswith("message,datetime,timestamp_desc")


def test_multilingual_helpers():
    assert detect_script("मुझे पैसे चाहिए") == "devanagari"
    assert "otp" in keyword_hits("send OTP now")
    assert "पैसे" in keyword_hits("मुझे पैसे चाहिए")
    assert "upi" in regex_entities("pay rahul@okaxis today")


def test_prioritizer_ranks_suspicious_above_routine_and_flags_noise(sample_case):
    ev = Prioritizer().score(build_timeline(parse_case_directory(sample_case)))
    noise = [e for e in ev if e.noise]
    assert noise and all(e.priority == 0 for e in noise)
    top = sorted(ev, key=lambda e: -e.priority)[:6]
    assert any(e.deleted for e in top)
    assert any("otp" in e.text.lower() for e in top)


def test_full_pipeline(sample_case):
    r = run_case("T1", sample_case)
    assert r["leads"] and r["leads"][0]["score"] >= r["leads"][-1]["score"]
    assert "919811122233" in " ".join(l["entity"] for l in r["leads"][:3])
    assert r["summary"]["key_findings"]
    ids = {e["id"] for e in r["timeline"]} | {l["id"] for l in r["leads"]}
    assert all(i in ids for f in r["summary"]["key_findings"] for i in f["evidence_ids"])
    assert "MERGE" in r["cypher"]
