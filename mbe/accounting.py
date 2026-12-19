"""Byte accountant. Counts the bytes of tensors that are actually stored, against an FP16 reference.

Three budget numbers are kept apart:
  target   - the retained fraction the configuration was asked to meet (e.g. 0.25).
  nominal  - what the method's bit-width or token count implies, ignoring overheads
             (quantization: bits/16; eviction: kept tokens / total tokens).
  achieved - measured stored bytes / FP16 reference bytes. Includes quantization
             metadata (FP16 scales and zero points), full-precision sink/recent
             residual tokens, and eviction index tensors.
The compute dtype (FP32 on CPU, FP16 on GPU/MPS) never enters these numbers.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict

CATEGORIES = ("packed_payload", "quant_metadata", "fp16_tokens", "index_metadata")
FP16_BYTES = 2


def tensor_bytes(t) -> int:
    return int(t.numel()) * int(t.element_size())


def fp16_reference_bytes(n_layers: int, n_kv_heads: int, seq_len: int, head_dim: int, batch: int = 1) -> int:
    """K and V, all layers, all tokens, stored in FP16 (protocol denominator)."""
    return 2 * batch * n_layers * n_kv_heads * seq_len * head_dim * FP16_BYTES


@dataclass
class BudgetReport:
    method: str
    target: float
    nominal: float
    achieved: float
    stored_bytes: int
    reference_bytes: int
    breakdown: dict = field(default_factory=dict)

    @property
    def target_met(self) -> bool:
        return self.achieved <= self.target + 1e-12

    def to_dict(self) -> dict:
        d = asdict(self)
        d["target_met"] = self.target_met
        return d


def make_report(method: str, target: float, nominal: float, layers, reference_bytes: int) -> BudgetReport:
    """`layers` are stored-layer objects exposing byte_breakdown() -> {category: bytes}."""
    total = {c: 0 for c in CATEGORIES}
    for layer in layers:
        for c, b in layer.byte_breakdown().items():
            total[c] += int(b)
    stored = sum(total.values())
    return BudgetReport(method, float(target), float(nominal), stored / reference_bytes,
                        stored, int(reference_bytes), total)
