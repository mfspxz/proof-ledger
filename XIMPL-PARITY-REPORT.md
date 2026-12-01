# XIMPL-1 / XIMPL-2 Parity Report — wave-26 (pl-ximpl-1 lane)

**Date:** 2026-10-08. **Method:** executed differential, 19 fixtures
(`fixtures/ximpl-vectors/`), Rust `pl::canon::canonical` vs Python
`compute/envelope.py::canonical` vs `compute/integrity.py::_canonical`.
Runner: `probes/ximpl_diff.py` (Rust side via `rs/examples/ximpl_probe.rs`).

## XIMPL-1 — ensure_ascii canonicalization divergence

**Status: FIXED (both paths).**

- Envelope path (`compute/envelope.py`): already fixed 2026-10-08
  (`ensure_ascii=False`, ledger seq 1123). Re-verified byte-identical here.
- Chained-log path (`compute/integrity.py::_canonical`): **was still
  divergent** — `json.dumps` default `ensure_ascii=True` emitted `\uXXXX`
  escapes while Rust emits raw UTF-8. Fixed this lane: `ensure_ascii=False`.

**Wire-format impact statement (measured, not declared):** all 8,775 lines
across every `.jsonl` under `compute/` and `proof-ledger/` are ASCII-only
with zero out-of-i64-range integers (scan 2026-10-08). The fix is therefore
byte-identical on all existing chained data — chains re-verify cleanly.
Future non-ASCII records now hash per PL-REQ-017 (UTF-8 raw, RFC 8785).

**Differential after fix:** 5/5 non-ASCII fixtures byte-identical
Rust↔Python on both paths (was 0/5 on the chained path).

## XIMPL-2 — integer interop

**Status: FIXED (i64 contract enforced on both sides).**

Measured divergence (before fix): Python accepted arbitrary precision;
Rust parsed >u64 as f64 and rejected. Three fixtures diverged
(`int-huge`, `int-neg-below`, `int-u64max-p1`).

Additionally measured: a **u64 sliver** (2^63..2^64-1) that Rust *accepted*
(`int-2p63`, `int-u64max` OK on Rust, now correctly rejected by Python per
PL-REQ-019). The reference was looser than its own spec.

Fixes:
- `compute/envelope.py`: new `_reject_out_of_range_ints` (i64 pin,
  bool-excluded, recursive), called from `canonical()` — fail-closed at
  wrap/verify time.
- `proof-ledger/rs/src/canon.rs`: `canonical_value` now rejects
  `u64 > i64::MAX` ("integer outside i64 interop range") — the reference
  obeys PL-REQ-019 too. No existing data or code constructs sliver values
  (measured); safe.

**Wire-format impact:** no existing envelope or chained record carries an
out-of-range int (same 8,775-line scan). No live path affected.

**Differential after fix:** **0/19 envelope divergences** (was 3).
New regression tests: Rust `i64_boundaries_accepted`,
`u64_beyond_i64_rejected`; Python `test_ximpl2_i64_interop_pin`,
`test_ximpl1_utf8_raw_parity` (envelope_test.py), two `_canonical`
checks (integrity_tests.py).

## Residual observations (out of scope, documented not fixed)

1. **Chained-log float handling** (`integrity._canonical` accepts floats;
   Rust rejects): 2 fixtures diverge (`float-neg-zero`, `float-val`).
   Changing it would alter chained-record hashing — needs a driver/operator
   decision (SPEC-GAP-PL-004 territory).
2. **Chained-log integer pin**: `_canonical` does not enforce i64 (5 big-int
   fixtures diverge vs Rust). Same scope note as (1) — the chained path is
   self-consistent (one function for write+verify) and has no cross-impl
   verifier today.
3. **threat_tests.py TM-6** fails identically on pristine HEAD (verified via
   git worktree) — pre-existing, caused by the burn lane's dirty tree, not
   this lane. Falsification seq 103 already OPEN for it.

## Test evidence

- `cargo test` (rs): 49 passed (35 lib incl. 2 new, 11 + 3 integration).
- `compute/envelope_test.py`: ALL OK (14 checks incl. 2 new; cross-impl
  Rust↔Python directions green).
- `compute/integrity_tests.py`: 18/18. `ledger_float_tests.py`: 25/25.
- `court_identity_tests.py`: 35/35. `dispatch`: 27/27. `errors`: 18/18.
  `strategies`: 26/26.
