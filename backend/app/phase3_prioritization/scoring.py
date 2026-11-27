"""Evidence prioritization: assign a 0-100 relevance score to every event and flag routine noise.

Two modes
* unsupervised (default): IsolationForest anomaly score blended with transparent heuristics
* supervised: RandomForest (and optionally SVM) trained on investigator labels - call
  `Prioritizer.fit(events, labels)`; relevance = predicted probability.
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.svm import SVC

from ..common import Event
from .multilingual import keyword_hits, regex_entities

KINDS = ["message", "call", "visit", "location", "file", "other"]
NOISE_HOSTS = ("clients3.google.com", "gstatic.com", "googleapis.com", "google-analytics.com", "doubleclick.net",
               "connectivitycheck", "play.google.com", "apple.com/captive")
NOISE_TEXT = ("com.android.", "com.google.android.gms", "android.intent.action")


def _features(events: list[Event]) -> np.ndarray:
    freq = Counter(e.counterparty for e in events if e.counterparty)
    rows = []
    for e in events:
        kind = e.kind if e.kind in KINDS else "other"
        hour = e.ts.hour + e.ts.minute / 60
        text = e.text or ""
        ents = regex_entities(text)
        rows.append([
            *[1.0 if kind == k else 0.0 for k in KINDS],
            math.sin(2 * math.pi * hour / 24), math.cos(2 * math.pi * hour / 24),
            1.0 if (hour >= 23 or hour < 5) else 0.0,
            math.log1p(len(text)),
            len(keyword_hits(text)),
            len(ents),
            1.0 if e.deleted else 0.0,
            math.log1p(freq.get(e.counterparty, 0)),
            math.log1p(float(e.meta.get("duration", 0) or 0)),
        ])
    return np.array(rows, dtype=float)


def is_noise(e: Event) -> bool:
    cp = (e.counterparty or "").lower()
    if e.kind == "visit" and any(h in cp for h in NOISE_HOSTS):
        return True
    return any(t in (e.text or "") for t in NOISE_TEXT)


def heuristic_score(e: Event) -> float:
    s = 0.0
    text = e.text or ""
    s += min(3, len(keyword_hits(text))) * 18
    s += min(2, len(regex_entities(text))) * 8
    if e.deleted:
        s += 20
    if e.ts.hour >= 23 or e.ts.hour < 5:
        s += 8
    if e.kind == "call" and float(e.meta.get("duration", 0) or 0) > 600:
        s += 8
    return min(100.0, s)


class Prioritizer:
    def __init__(self, random_state: int = 7):
        self.rs = random_state
        self.rf: RandomForestClassifier | None = None
        self.svm: SVC | None = None

    def fit(self, events: list[Event], labels: list[int], use_svm: bool = True) -> "Prioritizer":
        X = _features(events)
        self.rf = RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=self.rs).fit(X, labels)
        if use_svm and len(set(labels)) > 1:
            self.svm = SVC(probability=True, class_weight="balanced", random_state=self.rs).fit(X, labels)
        return self

    def score(self, events: list[Event]) -> list[Event]:
        if not events:
            return events
        X = _features(events)
        if self.rf is not None:
            p = self.rf.predict_proba(X)[:, 1]
            if self.svm is not None:
                p = (p + self.svm.predict_proba(X)[:, 1]) / 2
            model = p * 100
        else:
            iso = IsolationForest(n_estimators=200, contamination="auto", random_state=self.rs).fit(X)
            raw = -iso.score_samples(X)                       # higher = more anomalous
            span = raw.max() - raw.min()
            anomaly = (raw - raw.min()) / span * 100 if span > 0 else np.zeros_like(raw)
            heur = np.array([heuristic_score(e) for e in events])
            model = 0.35 * anomaly + 0.65 * heur
        for e, m in zip(events, model):
            e.noise = is_noise(e)
            e.priority = 0.0 if e.noise else float(round(min(100.0, m), 1))
            if e.priority >= 60 and "high-priority" not in e.tags:
                e.tags.append("high-priority")
            hits = keyword_hits(e.text or "")
            if hits:
                e.meta["keywords"] = hits
        return events
