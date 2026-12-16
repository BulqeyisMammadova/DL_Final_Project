import torch
from src.models.attention_mlp import AttentionMLP


def test_output_shape():
    m = AttentionMLP().eval()
    x = torch.randn(3, 7, 1024)
    mask = torch.ones(3, 7, dtype=torch.bool)
    out, w = m(x, mask, return_weights=True)
    assert out.shape == (3, 5)
    assert w.shape == (3, 7)


def test_padding_does_not_change_output():
    m = AttentionMLP().eval()
    x = torch.randn(1, 4, 1024)
    out1, _ = m(x, torch.ones(1, 4, dtype=torch.bool), return_weights=True)
    xp = torch.cat([x, torch.randn(1, 6, 1024)], dim=1)
    mask = torch.tensor([[True] * 4 + [False] * 6])
    out2, w = m(xp, mask, return_weights=True)
    assert torch.allclose(out1, out2, atol=1e-5)
    assert torch.all(w[0, 4:] == 0)


def test_weights_sum_to_one():
    m = AttentionMLP().eval()
    x = torch.randn(2, 5, 1024)
    mask = torch.tensor([[True] * 5, [True] * 3 + [False] * 2])
    _, w = m(x, mask, return_weights=True)
    assert torch.allclose(w.sum(dim=1), torch.ones(2), atol=1e-5)


def test_logits_only_by_default():
    m = AttentionMLP().eval()
    x = torch.randn(2, 4, 1024)
    mask = torch.ones(2, 4, dtype=torch.bool)
    assert m(x, mask).shape == (2, 5)