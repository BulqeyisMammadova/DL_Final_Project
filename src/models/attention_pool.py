import torch
import torch.nn as nn


class AttentionPooling(nn.Module):
    """[B, P, D] + mask [B, P] -> [B, D]. mask: True = real parça, False = padding."""

    def __init__(self, dim: int = 1024, hidden: int = 256):
        super().__init__()
        self.score = nn.Sequential(
            nn.Linear(dim, hidden),
            nn.Tanh(),
            nn.Linear(hidden, 1),
        )

    def forward(self, x: torch.Tensor, mask: torch.Tensor):
        s = self.score(x).squeeze(-1)                      # [B, P]
        s = s.masked_fill(~mask, float("-inf"))            # padding-ə çəki verilməsin
        w = torch.softmax(s, dim=1)                        # [B, P]
        pooled = torch.bmm(w.unsqueeze(1), x).squeeze(1)   # [B, D]
        return pooled, w


class AttentionMLP(nn.Module):
    def __init__(self, dim: int = 1024, hidden: int = 256, n_classes: int = 5, dropout: float = 0.3):
        super().__init__()
        self.pool = AttentionPooling(dim)
        # DİQQƏT: bu MLP W3-ün mean-MLP başlığı ilə eyni olmalıdır (ölçülər, dropout).
        self.mlp = nn.Sequential(
            nn.Linear(dim, hidden),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden, n_classes),
        )

    def forward(self, x: torch.Tensor, mask: torch.Tensor):
        pooled, w = self.pool(x, mask)
        return self.mlp(pooled), w