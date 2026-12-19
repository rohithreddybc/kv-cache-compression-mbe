"""Helpers to move between a transformers cache and a list of (key, value) tensors (transformers 4.x and 5.x)."""
from __future__ import annotations
from transformers.cache_utils import DynamicCache


def to_legacy(pkv):
    if pkv is None:
        return []
    if hasattr(pkv, "to_legacy_cache"):
        try:
            return list(pkv.to_legacy_cache())
        except Exception:
            pass
    if hasattr(pkv, "key_cache") and hasattr(pkv, "value_cache"):
        return list(zip(pkv.key_cache, pkv.value_cache))
    if hasattr(pkv, "layers"):
        return [(getattr(l, "keys", getattr(l, "key", None)),
                 getattr(l, "values", getattr(l, "value", None))) for l in pkv.layers]
    return list(pkv)


def from_legacy(legacy):
    legacy = tuple(legacy)
    if hasattr(DynamicCache, "from_legacy_cache"):
        try:
            return DynamicCache.from_legacy_cache(legacy)
        except Exception:
            pass
    c = DynamicCache()
    for i, (k, v) in enumerate(legacy):
        c.update(k, v, i)
    return c
