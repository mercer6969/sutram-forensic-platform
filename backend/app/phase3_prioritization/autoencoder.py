"""Optional PyTorch anomaly-detection network (autoencoder) over the same feature vectors.

Reconstruction error is the anomaly score. Requires `torch`. Use it alongside, or instead of,
IsolationForest for large cases: `scores = AutoencoderAnomaly().fit(events).score(events)`.
"""
from __future__ import annotations

import numpy as np

from ..common import Event
from .scoring import _features


class AutoencoderAnomaly:
    def __init__(self, hidden: int = 8, epochs: int = 200, lr: float = 1e-2, seed: int = 7):
        self.hidden, self.epochs, self.lr, self.seed = hidden, epochs, lr, seed
        self.model = None
        self.mu = self.sd = None

    def fit(self, events: list[Event]) -> "AutoencoderAnomaly":
        import torch
        from torch import nn
        torch.manual_seed(self.seed)
        X = _features(events)
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-6
        t = torch.tensor((X - self.mu) / self.sd, dtype=torch.float32)
        d = t.shape[1]
        self.model = nn.Sequential(nn.Linear(d, self.hidden), nn.ReLU(), nn.Linear(self.hidden, d))
        opt = torch.optim.Adam(self.model.parameters(), lr=self.lr)
        for _ in range(self.epochs):
            opt.zero_grad()
            loss = nn.functional.mse_loss(self.model(t), t)
            loss.backward()
            opt.step()
        return self

    def score(self, events: list[Event]) -> np.ndarray:
        import torch
        X = torch.tensor((_features(events) - self.mu) / self.sd, dtype=torch.float32)
        with torch.no_grad():
            err = ((self.model(X) - X) ** 2).mean(1).numpy()
        span = err.max() - err.min()
        return (err - err.min()) / span * 100 if span > 0 else np.zeros_like(err)
