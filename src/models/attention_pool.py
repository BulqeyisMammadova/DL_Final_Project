import torch
import torch.nn as nn


class AttentionPooling(nn.Module):
    """[B, P, D] + mask [B, P] -> [B, D]. mask: True = real parça, False = padding."""

    def __init__(self, dim: int = 1024, attn_hidden: int = 256):
        super().__init__()
        self.score = nn.Sequential(
            nn.Linear(dim, attn_hidden),
            nn.Tanh(),
            nn.Linear(attn_hidden, 1),
        )

    def forward(self, x: torch.Tensor, mask: torch.Tensor):
        mask = mask.bool()
        s = self.score(x).squeeze(-1)                       # [B, P]
        s = s.masked_fill(~mask, float("-inf"))
        w = torch.softmax(s, dim=1)                         # [B, P]
        w = torch.nan_to_num(w, nan=0.0)                    # tam padding olan sətir üçün
        pooled = torch.bmm(w.unsqueeze(1), x).squeeze(1)    # [B, D]
        return pooled, w


class AttentionMLP(nn.Module):
    def __init__(self, dim: int = 1024, hidden: int = 256, n_classes: int = 5,
                 dropout: float = 0.3, attn_hidden: int = 256):
        super().__init__()
        self.pool = AttentionPooling(dim, attn_hidden)
        # DİQQƏT: bu MLP W3-ün D0 başlığı ilə eyni olmalıdır.
        self.mlp = nn.Sequential(
            nn.Linear(dim, hidden),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden, n_classes),
        )

    def forward(self, x: torch.Tensor, mask: torch.Tensor):
        pooled, w = self.pool(x, mask)
        return self.mlp(pooled), w