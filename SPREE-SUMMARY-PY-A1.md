# PROOF-LEDGER Python Spree — Agent A1 Summary

Date: 2026-10-09 ~02:05 PDT. Scope: `~/workspace/proof-ledger/` Python
(`projection.py`, `projection_tests.py`, `probes/`) + `~/ledger/ledger.py`
+ spec `RECEIPT-ENVELOPE.md` verification. Rust (`rs/`) untouched —
other agents' turf. NOT committed, per orders.

## Bugs found and fixed (all proven with repros before fixing)

### 1. Late claim clobbered stub evidence — PROVEN, FIXED
`derive_ops()` used blind `add` for `kind=="claim"`. When a claim arrived
AFTER orphan assertions had created a stub view, the `add` overwrote the
whole view: assertions count, last_evidence, verifications — all zeroed.
Repro: assertion-then-claim replay showed `assertions: 0, last_evidence:
None` (should be 1 / "e1").
Fix: resolve first; if a view exists, merge — preserve accumulated
`assertions/verifications/probe_targets/last_evidence/last_verification`,
keep earliest `first_observed_at`, emit `replace` (not `add`) so the
patch log stays honest. New test: `test_late_claim_preserves_stub_evidence`.

### 2. One malformed record killed the entire replay — PROVEN, FIXED
A `claim` record missing `"id"` raised KeyError out of `replay()` —
the whole live-query layer died on one bad record.
Fix: per-record try/except in `replay()`; bad records are skipped and
reported in `_meta.errors` (record index, id, error). Ledger stays
authoritative; projection is the lossy layer. New test:
`test_malformed_record_isolated`. (Mid-apply partial failure is
unreachable for known failure modes — derive fails before any apply.)

### 3. Concurrent appends minted duplicate seq numbers — PROVEN, FIXED
`~/ledger/ledger.py`: seq was computed by line-count, then the file was
opened and appended — no locking. Two fleet agents racing both read N
and both wrote seq=N+1.
Fix: `append_locked()` — open `a+`, `flock(LOCK_EX)`, then size-check,
line-count, stamp, write, fsync, all under the lock. CLI interface
identical (same args, same stdout, same exit codes). `active_ledger()`
removed; no external callers found.
Proof: 20 parallel appends → 20/20 unique consecutive seqs.
Note: the old "LEDGER FULL → exit 3" path was unreachable dead code
(`active_ledger` already rotated to n+1); behavior preserved as rotate.
The docstring/doctrine ("refuses writes at 10GB") disagrees with the
code (rotates) — flagged, not changed; hard-refuse would break fleet
logging and needs Zack's call.

### 4. Torn reads from concurrent appends — HARDENED
`read_ledger()` could read a partial last line mid-append →
JSONDecodeError → build crash. Fix: shared `flock(LOCK_SH)` during read
(coordinates with the new exclusive lock in ledger.py) + torn-tail retry
(3 attempts, 50ms) that fails closed on genuinely corrupt lines
(non-tail bad JSON still raises immediately).

## Spec-vs-implementation verification (RECEIPT-ENVELOPE.md)

- Vector counts: spec says 14 vectors + 5 negative —
  `fixtures/envelope-vectors.json` has exactly 14 + 5. MATCH.
- XIMPL-1 (CLOSED): spec says the Python port uses `ensure_ascii=False` —
  verified in `compute/envelope.py:130`. MATCH.
- XIMPL-2 (OPEN): 7 chain-divergences in `probes/ximpl_diff.py` are all
  float/bigint-range fixtures (`int-2p63`, `int-huge`, `float-val`, …) —
  exactly the pinned i64-vs-arbitrary-precision gap. Pre-existing,
  documented, in compute's scope — not touched.

## Test results
`projection_tests.py`: 11/11 green (9 pre-existing + 2 new regression
tests). Concurrency test (4 writers × 4 readers, no torn reads) still
green with the new locking. Probes run clean.

## Residual / for other agents
- XIMPL-2 integer contract: needs the i64-vs-bigint decision (spec
  already pins it as OPEN; contract says i64 until both impls agree).
- `_parent()` in projection.py is convoluted but correct — left alone
  (minimal diff).
- `projection.json.lock` stale file accumulates next to the projection —
  cosmetic, not fixed.
