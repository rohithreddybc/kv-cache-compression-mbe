# Superseded cards

These cards were produced by early harness versions (mbe-0.1.0 / 0.2.0) that used simulated quantization:
values were rounded but kept in floating point, and the 25% and 12.5% KIVI rows ran the same 4-bit routine.
Their budgets are therefore nominal only and must not be read as achieved bytes.

They are superseded by release v1.1-air-r1 (MBE 0.4.0), which stores compressed caches as real tensors and
reports target, nominal and achieved budgets. Current cards: `cards/mbe-0.4.0_*.json`.
