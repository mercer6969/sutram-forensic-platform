"""Retrieval-Augmented Generation over case evidence.

Retrieval: TF-IDF (scikit-learn) over prioritized events and leads.
Generation: an LLM (Anthropic API, if ANTHROPIC_API_KEY is set) that may only use retrieved
evidence and must cite evidence IDs. Without a key, a deterministic template summary is
produced so the pipeline always works offline.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from ..common import Event
from ..phase4_profiling.leads import Lead

SECTIONS = {
    "deleted_activity": "deleted recovered messages calls browsing history",
    "financial": "money transfer bank account upi payment bitcoin wallet cash loan otp password",
    "contacts": "suspicious contact communication anomaly frequent night",
    "web": "website visited browser url domain",
    "location": "location place gps",
}
LLM_MODEL = os.environ.get("LLM_MODEL", "claude-sonnet-5-5")


@dataclass
class Doc:
    id: str
    text: str


def _docs(events: list[Event], leads: list[Lead], max_events: int = 400) -> list[Doc]:
    top = sorted((e for e in events if not e.noise), key=lambda e: -e.priority)[:max_events]
    docs = [Doc(e.id, f"{e.ts.isoformat()} {e.source} {e.kind} {e.summary} {e.text} {'deleted' if e.deleted else ''}") for e in top]
    docs += [Doc(l.id, f"{l.title}. {l.rationale}") for l in leads]
    return docs


class Retriever:
    def __init__(self, docs: list[Doc]):
        self.docs = docs
        self.vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)
        self.mat = self.vec.fit_transform([d.text for d in docs]) if docs else None

    def search(self, query: str, k: int = 5) -> list[Doc]:
        if not self.docs:
            return []
        sims = linear_kernel(self.vec.transform([query]), self.mat).ravel()
        order = sims.argsort()[::-1][:k]
        return [self.docs[i] for i in order if sims[i] > 0]


def _evidence_block(events_by_id: dict[str, Event], leads_by_id: dict[str, Lead], ids: list[str]) -> str:
    lines = []
    for i in ids:
        if i in events_by_id:
            e = events_by_id[i]
            lines.append(f"[{e.id}] {e.ts:%Y-%m-%d %H:%M}Z {e.summary}" + (f" | {e.text[:160]}" if e.text else "")
                         + (" | RECOVERED FROM DELETED DATA" if e.deleted else "") + f" | priority {e.priority}")
        elif i in leads_by_id:
            l = leads_by_id[i]
            lines.append(f"[{l.id}] LEAD {l.title}: {l.rationale}")
    return "\n".join(lines)


PROMPT = """You are assisting a digital-forensics investigator. Write a case summary using ONLY the evidence below.
Rules: cite evidence IDs in square brackets for every claim; do not speculate about guilt or intent; state limitations;
recovered-from-deleted items are candidates that need examiner verification.
Return ONLY JSON with keys: overview (string), key_findings (list of {{finding, evidence_ids}}), limitations (list of strings).

CASE STATISTICS
{stats}

EVIDENCE
{evidence}
"""


def _llm_json(prompt: str) -> dict | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    try:
        import anthropic  # type: ignore
        client = anthropic.Anthropic(api_key=key)
        msg = client.messages.create(model=LLM_MODEL, max_tokens=2000, messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
        return json.loads(text)
    except Exception as exc:
        print(f"[phase5] LLM unavailable, using template summary: {exc}")
        return None


def generate_summary(events: list[Event], leads: list[Lead], profile: dict, sessions: list[dict], k: int = 5) -> dict:
    events_by_id = {e.id: e for e in events}
    leads_by_id = {l.id: l for l in leads}
    retriever = Retriever(_docs(events, leads))
    retrieved: dict[str, list[str]] = {name: [d.id for d in retriever.search(q, k)] for name, q in SECTIONS.items()}
    ids = list(dict.fromkeys(i for v in retrieved.values() for i in v))
    stats = (f"{profile['event_count']} non-noise events; {profile['deleted_event_count']} recovered from deleted data; "
             f"{len(sessions)} activity sessions; {len(leads)} leads; night-time activity ratio {profile['night_activity_ratio']}.")
    out = _llm_json(PROMPT.format(stats=stats, evidence=_evidence_block(events_by_id, leads_by_id, ids)))
    mode = "llm-rag" if out else "template-rag"
    if not out:
        out = _template_summary(events_by_id, leads_by_id, retrieved, profile, sessions, leads)
    valid = set(events_by_id) | set(leads_by_id)
    for f in out.get("key_findings", []):
        f["evidence_ids"] = [i for i in f.get("evidence_ids", []) if i in valid]
    out["mode"] = mode
    out["statistics"] = stats
    out["retrieved"] = retrieved
    out["leads"] = [l.to_dict() for l in leads[:5]]
    return out


def _template_summary(events_by_id, leads_by_id, retrieved, profile, sessions, leads) -> dict:
    findings = []
    names = {"deleted_activity": "Deleted activity", "financial": "Financial / credential indicators",
             "contacts": "Contact patterns", "web": "Web activity", "location": "Location data"}
    for sec, ids in retrieved.items():
        evs = [events_by_id[i] for i in ids if i in events_by_id]
        if sec == "deleted_activity":
            evs = [e for e in evs if e.deleted]
        if sec == "financial":
            evs = [e for e in evs if e.meta.get("keywords")]
        if not evs:
            continue
        sample = "; ".join(f"{e.summary} at {e.ts:%Y-%m-%d %H:%M}Z" for e in evs[:3])
        findings.append({"finding": f"{names[sec]}: {len(evs)} relevant artefact(s). Examples: {sample}.",
                         "evidence_ids": [e.id for e in evs]})
    for l in leads[:3]:
        findings.append({"finding": f"Lead {l.id}: {l.title} - {l.rationale}", "evidence_ids": [l.id] + l.evidence_ids[:3]})
    span = f"between {profile['first_activity']} and {profile['last_activity']}" if profile.get("first_activity") else ""
    return {
        "overview": (f"The examined device yielded {profile['event_count']} relevant events {span}, grouped into "
                     f"{len(sessions)} activity sessions. {profile['deleted_event_count']} events were reconstructed from deleted data."),
        "key_findings": findings,
        "limitations": ["Recovered deleted records are heuristic candidates and must be verified by an examiner.",
                        "Scores are decision support only and do not establish relevance or intent.",
                        "Template summary generated without an LLM." ],
    }
