"""Stored (really compressed) KV layers. Each store holds tensors; byte_breakdown() sums their nbytes.

materialize() rebuilds [b, h, seq, d] key/value tensors in the compute dtype for attention.
"""
from __future__ import annotations
import torch
from .quant import quantize, dequantize, QTensor
from .accounting import tensor_bytes


class FullStore:
    """Uncompressed cache, held in FP16."""
    def __init__(self, k, v):
        # .clone(): a dtype cast to the same dtype returns a view that would pin the full original cache
        self.k = k.detach().to("cpu", torch.float16).contiguous().clone()
        self.v = v.detach().to("cpu", torch.float16).contiguous().clone()

    def byte_breakdown(self):
        return {"fp16_tokens": tensor_bytes(self.k) + tensor_bytes(self.v)}

    def materialize(self, dtype, device):
        return self.k.to(device, dtype), self.v.to(device, dtype)


class QuantStore:
    """First `sink` and last `recent` tokens in FP16; the middle tokens as packed codes.

    Keys: per channel (groups run along the token axis). Values: per token (groups run along head_dim).
    """
    def __init__(self, k, v, bits: int, group: int, sink: int, recent: int):
        seq = k.shape[2]
        lo = min(sink, seq)
        hi = max(lo, seq - recent)
        k = k.detach().to("cpu"); v = v.detach().to("cpu")
        own = lambda t: t.to(torch.float16).contiguous().clone()   # own the memory, not a view of the full cache
        self.head = (own(k[:, :, :lo]), own(v[:, :, :lo]))
        self.tail = (own(k[:, :, hi:]), own(v[:, :, hi:]))
        self.qk: QTensor | None = None
        self.qv: QTensor | None = None
        if hi > lo:
            self.qk = quantize(k[:, :, lo:hi], axis=2, bits=bits, group=group)
            self.qv = quantize(v[:, :, lo:hi], axis=3, bits=bits, group=group)

    def byte_breakdown(self):
        fp = sum(tensor_bytes(t) for t in (*self.head, *self.tail))
        out = {"fp16_tokens": fp, "packed_payload": 0, "quant_metadata": 0}
        for q in (self.qk, self.qv):
            if q is not None:
                out["packed_payload"] += q.payload_bytes
                out["quant_metadata"] += q.metadata_bytes
        return out

    def materialize(self, dtype, device):
        ks, vs = [self.head[0]], [self.head[1]]
        if self.qk is not None:
            ks.append(dequantize(self.qk, torch.float16))
            vs.append(dequantize(self.qv, torch.float16))
        ks.append(self.tail[0]); vs.append(self.tail[1])
        return (torch.cat(ks, dim=2).to(device, dtype), torch.cat(vs, dim=2).to(device, dtype))


class EvictStore:
    """Kept tokens in FP16 plus an int32 index of their original positions."""
    def __init__(self, k, v, idx: torch.Tensor):
        idx = idx.detach().to("cpu")
        self.idx = idx.to(torch.int32)
        li = idx.to(torch.long)
        self.k = k.detach().to("cpu").index_select(2, li).to(torch.float16).contiguous().clone()
        self.v = v.detach().to("cpu").index_select(2, li).to(torch.float16).contiguous().clone()

    def byte_breakdown(self):
        return {"fp16_tokens": tensor_bytes(self.k) + tensor_bytes(self.v),
                "index_metadata": tensor_bytes(self.idx)}

    def materialize(self, dtype, device):
        return self.k.to(device, dtype), self.v.to(device, dtype)
