"""Apply a compression method to a prefill KV cache and report its bytes.

Methods: full (FP16), kivi (packed 2/4/8-bit with FP16 residual), streaming (sink + recent window),
h2o (sink + heavy hitters + recent). Eviction methods pick the largest token count whose measured
bytes (kept tokens plus int32 index) stay within the target.
"""
from __future__ import annotations
import math
from dataclasses import dataclass
import torch
from .accounting import fp16_reference_bytes, make_report, BudgetReport
from .stores import FullStore, QuantStore, EvictStore

SINK = 4
RECENT_QUANT = 32      # full-precision recent window kept by quantization
RECENT_H2O = 8
INDEX_BYTES = 4        # int32 position per kept token


@dataclass(frozen=True)
class MethodSpec:
    kind: str              # full | kivi | streaming | h2o
    target: float          # target retained fraction of the FP16 cache
    bits: int = 16         # kivi only
    group: int = 64        # kivi only

    @property
    def label(self) -> str:
        if self.kind == "full":
            return "full"
        if self.kind == "kivi":
            return f"kivi-{self.bits}bit-g{self.group}"
        return self.kind

    @property
    def needs_attention(self) -> bool:
        return self.kind == "h2o"


def evict_keep(target: float, seq: int, n_kv_heads: int, head_dim: int) -> int:
    per_tok = 2 * n_kv_heads * head_dim * 2
    keep = math.floor(target * seq * per_tok / (per_tok + INDEX_BYTES))
    return max(SINK + 1, min(keep, seq))


def select_indices(kind: str, seq: int, keep: int, importance=None) -> torch.Tensor:
    sink = list(range(min(SINK, seq)))
    if kind == "streaming":
        idx = sink + list(range(seq - (keep - len(sink)), seq))
    elif kind == "h2o":
        recent_n = min(RECENT_H2O, keep - len(sink))
        recent = list(range(seq - recent_n, seq))
        forbidden = set(sink) | set(recent)
        left = keep - len(sink) - len(recent)
        cand = sorted(((importance[t].item(), t) for t in range(seq) if t not in forbidden), reverse=True)
        idx = sink + [t for _, t in cand[:max(0, left)]] + recent
    else:
        raise ValueError(kind)
    return torch.tensor(sorted(set(i for i in idx if 0 <= i < seq)), dtype=torch.long)


def compress_cache(spec: MethodSpec, legacy, importance=None):
    """legacy: list of (k, v) with shape [b, h, seq, d]. Returns (stores, BudgetReport)."""
    k0 = legacy[0][0]
    _, h, seq, d = k0.shape
    ref = fp16_reference_bytes(len(legacy), h, seq, d, batch=k0.shape[0])
    if spec.kind == "full":
        stores, nominal = [FullStore(k, v) for k, v in legacy], 1.0
    elif spec.kind == "kivi":
        stores = [QuantStore(k, v, spec.bits, spec.group, SINK, RECENT_QUANT) for k, v in legacy]
        nominal = spec.bits / 16
    elif spec.kind in ("streaming", "h2o"):
        keep = evict_keep(spec.target, seq, h, d)
        idx = select_indices(spec.kind, seq, keep, importance)
        stores = [EvictStore(k, v, idx) for k, v in legacy]
        nominal = len(idx) / seq
    else:
        raise ValueError(spec.kind)
    return stores, make_report(spec.label, spec.target, nominal, stores, ref)
