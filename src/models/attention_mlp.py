import torch
import torch.nn as nn


class AttentionPooling(nn.Module):
    """x: [B, P, 1024], mask: [B, P] (True = real parça) -> [B, 1024]"""

    def __init__(self, dim=1024, hidden=256):
        super().__init__()
        self.score = nn.Sequential(
            nn.Linear(dim, hidden),
            nn.Tanh(),
            nn.Linear(hidden, 1)
        )

    def forward(self, x, mask):
        scores = self.score(x).squeeze(-1)
        scores = scores.masked_fill(~mask, float("-inf"))
        weights = torch.softmax(scores, dim=1)
        pooled = torch.bmm(weights.unsqueeze(1), x).squeeze(1)
        return pooled, weights


class AttentionMLP(nn.Module):
    def __init__(self):
        super().__init__()
        self.pool = AttentionPooling()
        # D0 (MeanMLP) ilə eyni başlıq
        self.mlp = nn.Sequential(
            nn.Linear(1024, 256),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(256, 5)
        )

    def forward(self, x, mask, return_weights=False):
        if (mask.sum(dim=1) == 0).any():
            raise ValueError("Boş səs parçası var.")
        pooled, weights = self.pool(x, mask)
        logits = self.mlp(pooled)
        if return_weights:
            return logits, weights
        return logits