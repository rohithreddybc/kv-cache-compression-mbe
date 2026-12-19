"""Packed low-bit group quantization.

Codes are packed into uint8 (4 codes per byte at 2 bits, 2 per byte at 4 bits, 1 at 8 bits).
Each group of `group` elements along one axis stores an FP16 scale and an FP16 zero point.
Everything that is stored is a real tensor, so `QTensor.nbytes` is the measured size.
"""
from __future__ import annotations
from dataclasses import dataclass
import torch

SUPPORTED_BITS = (2, 4, 8)
_FP16_MIN_NORMAL = 6.2e-5


def pack(codes: torch.Tensor, bits: int) -> torch.Tensor:
    """Pack a 1-D uint8 tensor of codes (each < 2**bits) into uint8, 8//bits codes per byte."""
    if bits not in SUPPORTED_BITS:
        raise ValueError(f"bits must be one of {SUPPORTED_BITS}")
    codes = codes.reshape(-1).to(torch.uint8)
    per = 8 // bits
    pad = (-codes.numel()) % per
    if pad:
        codes = torch.cat([codes, codes.new_zeros(pad)])
    c = codes.reshape(-1, per).to(torch.int32)
    shifts = torch.arange(per, dtype=torch.int32) * bits
    return (c << shifts).sum(dim=1).to(torch.uint8)


def unpack(packed: torch.Tensor, bits: int, n: int) -> torch.Tensor:
    """Inverse of pack: returns the first n codes as uint8."""
    per = 8 // bits
    shifts = torch.arange(per, dtype=torch.int32) * bits
    mask = (1 << bits) - 1
    c = (packed.to(torch.int32)[:, None] >> shifts) & mask
    return c.reshape(-1)[:n].to(torch.uint8)


@dataclass
class QTensor:
    packed: torch.Tensor      # uint8, 1-D
    scale: torch.Tensor       # float16, [rows, n_groups, 1]
    zero: torch.Tensor        # float16, [rows, n_groups, 1]
    shape: tuple              # original tensor shape
    axis: int                 # quantization (grouping) axis
    bits: int
    group: int

    @property
    def payload_bytes(self) -> int:
        return self.packed.numel() * self.packed.element_size()

    @property
    def metadata_bytes(self) -> int:
        return (self.scale.numel() * self.scale.element_size()
                + self.zero.numel() * self.zero.element_size())

    @property
    def nbytes(self) -> int:
        return self.payload_bytes + self.metadata_bytes


def quantize(x: torch.Tensor, axis: int, bits: int, group: int) -> QTensor:
    """Asymmetric min-max quantization in groups of `group` elements along `axis`."""
    if bits not in SUPPORTED_BITS:
        raise ValueError(f"bits must be one of {SUPPORTED_BITS}")
    shape = tuple(x.shape)
    axis = axis % x.dim()
    xm = x.detach().to("cpu", torch.float32).movedim(axis, -1)
    length = xm.shape[-1]
    g = max(1, min(group, length))
    ng = -(-length // g)
    pad = ng * g - length
    flat = xm.reshape(-1, length)
    if pad:  # repeat the last value so padding does not change group min/max
        flat = torch.cat([flat, flat[:, -1:].expand(-1, pad)], dim=1)
    grp = flat.reshape(-1, ng, g)
    mn, mx = grp.amin(dim=2, keepdim=True), grp.amax(dim=2, keepdim=True)
    levels = 2 ** bits - 1
    scale16 = ((mx - mn) / levels).clamp_min(_FP16_MIN_NORMAL).to(torch.float16)
    zero16 = mn.to(torch.float16)
    codes = torch.round((grp - zero16.float()) / scale16.float()).clamp(0, levels)
    return QTensor(pack(codes.to(torch.uint8), bits), scale16, zero16, shape, axis, bits, g)


def dequantize(q: QTensor, dtype=torch.float32) -> torch.Tensor:
    shape = q.shape
    axis = q.axis
    moved = list(shape)
    length = moved.pop(axis)
    rows = 1
    for s in moved:
        rows *= s
    ng = q.scale.shape[1]
    codes = unpack(q.packed, q.bits, rows * ng * q.group).reshape(rows, ng, q.group)
    vals = codes.float() * q.scale.float() + q.zero.float()
    vals = vals.reshape(rows, ng * q.group)[:, :length].reshape(*moved, length)
    return vals.movedim(-1, axis).to(dtype)
