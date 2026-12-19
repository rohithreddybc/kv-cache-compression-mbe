import math
import pytest
import torch
from mbe.quant import pack, unpack, quantize, dequantize
from mbe.accounting import fp16_reference_bytes
from mbe.compress import MethodSpec, compress_cache, evict_keep, SINK, RECENT_QUANT


@pytest.mark.parametrize("bits", [2, 4, 8])
@pytest.mark.parametrize("n", [1, 5, 64, 101])
def test_pack_roundtrip(bits, n):
    codes = torch.randint(0, 2 ** bits, (n,), dtype=torch.uint8)
    p = pack(codes, bits)
    assert p.dtype == torch.uint8 and p.numel() == math.ceil(n / (8 // bits))
    assert torch.equal(unpack(p, bits, n), codes)


@pytest.mark.parametrize("bits", [2, 4, 8])
def test_quant_roundtrip_error_bounded(bits):
    x = torch.randn(1, 2, 128, 64)
    for axis in (2, 3):
        q = quantize(x, axis=axis, bits=bits, group=32)
        y = dequantize(q)
        assert y.shape == x.shape
        # error at most one quantization step of the group (plus fp16 rounding)
        assert (y - x).abs().max() <= q.scale.float().max() * 0.5 + 1e-2


def test_exact_byte_counts_known_shape():
    # [1, 2, 128, 64] fp32 input, 4-bit, group 32 along axis 3 (head_dim)
    x = torch.randn(1, 2, 128, 64)
    q = quantize(x, axis=3, bits=4, group=32)
    n = 2 * 128 * 64
    assert q.payload_bytes == n // 2                        # two codes per byte
    assert q.metadata_bytes == (n // 32) * 2 * 2            # one fp16 scale + one fp16 zero per group
    # 2-bit, group 64 along tokens
    q2 = quantize(x, axis=2, bits=2, group=64)
    assert q2.payload_bytes == n // 4
    assert q2.metadata_bytes == (n // 64) * 4
    # partial group: 100 tokens, group 64 -> 2 groups per channel, padded codes are stored
    q3 = quantize(torch.randn(1, 1, 100, 8), axis=2, bits=4, group=64)
    assert q3.scale.numel() == 8 * 2 and q3.payload_bytes == (8 * 128) // 2


def _cache(layers=3, h=2, seq=200, d=64):
    torch.manual_seed(0)
    return [(torch.randn(1, h, seq, d), torch.randn(1, h, seq, d)) for _ in range(layers)]


def test_full_is_100_percent_regardless_of_compute_dtype():
    for dt in (torch.float32, torch.float16):
        legacy = [(k.to(dt), v.to(dt)) for k, v in _cache()]
        _, rep = compress_cache(MethodSpec("full", 1.0), legacy)
        assert rep.achieved == 1.0 and rep.stored_bytes == rep.reference_bytes


def test_quant_bytes_exact_and_above_nominal():
    L, h, seq, d, g = 3, 2, 200, 64, 64
    legacy = _cache(L, h, seq, d)
    for bits in (8, 4, 2):
        stores, rep = compress_cache(MethodSpec("kivi", 16 / 16 * bits / 16, bits=bits, group=g), legacy)
        mid = seq - SINK - RECENT_QUANT
        fp = 2 * h * (SINK + RECENT_QUANT) * d * 2
        key_groups = h * d * math.ceil(mid / g)
        val_groups = h * mid * math.ceil(d / g)
        # padded group slots are stored too: keys pad the token axis, values pad head_dim
        payload = (h * d * math.ceil(mid / g) * g) // (8 // bits) + (h * mid * math.ceil(d / g) * g) // (8 // bits)
        meta = (key_groups + val_groups) * 4
        assert rep.breakdown["fp16_tokens"] == L * fp
        assert rep.breakdown["quant_metadata"] == L * meta
        assert rep.breakdown["packed_payload"] == L * payload
        assert rep.reference_bytes == fp16_reference_bytes(L, h, seq, d)
        assert rep.nominal == bits / 16
        assert rep.achieved > rep.nominal            # metadata + residual always cost extra
        assert not rep.target_met                    # target = nominal bits/16 cannot be reached
        # stored representation really is uint8 packed
        assert stores[0].qk.packed.dtype == torch.uint8


def test_quant_materialize_close_to_original():
    legacy = _cache()
    stores, _ = compress_cache(MethodSpec("kivi", 0.5, bits=8, group=64), legacy)
    k, v = stores[0].materialize(torch.float32, "cpu")
    assert k.shape == legacy[0][0].shape
    assert (k - legacy[0][0]).abs().max() < 0.05 and (v - legacy[0][1]).abs().max() < 0.05
    # sink and recent tokens are FP16-exact
    assert torch.equal(k[:, :, :SINK], legacy[0][0][:, :, :SINK].half().float())


@pytest.mark.parametrize("kind", ["streaming", "h2o"])
@pytest.mark.parametrize("target", [0.5, 0.25, 0.125])
def test_eviction_achieved_within_target(kind, target):
    L, h, seq, d = 4, 2, 400, 64
    legacy = _cache(L, h, seq, d)
    imp = torch.rand(seq)
    stores, rep = compress_cache(MethodSpec(kind, target), legacy, imp)
    assert rep.achieved <= target and rep.target_met
    keep = evict_keep(target, seq, h, d)
    assert stores[0].k.shape[2] == keep
    # exact: fp16 kept tokens + int32 index
    assert rep.stored_bytes == L * (2 * h * keep * d * 2 + 4 * keep)
    assert rep.breakdown["index_metadata"] == L * 4 * keep
    assert nominal_gap(rep) > 0                     # achieved exceeds nominal by the index bytes


def test_eviction_one_more_token_would_exceed():
    L, h, seq, d, t = 2, 2, 400, 64, 0.25
    keep = evict_keep(t, seq, h, d)
    per_tok = 2 * h * d * 2 + 4
    assert keep * per_tok <= t * seq * 2 * h * d * 2 < (keep + 1) * per_tok


def nominal_gap(rep):
    return rep.achieved - rep.nominal
