# PROOF-LEDGER RED TEAM — Python Ledger (Agent 2)

Date: 2026-10-09. Scope: `compute/ledger.py`, `compute/integrity.py`, `compute/envelope.py`,
`compute/falsification.jsonl`, `RECEIPT-ENVELOPE.md`.
All attacks ran on `/tmp/rt/` copies. Live files untouched. No commits.

## Attack results

| # | Attack | Target | Result |
|---|--------|--------|--------|
| 1 | In-place field tamper (status→`forged-status`, hash kept) | executions.jsonl copy (3918 recs) | **DETECTED** — `verify_chain` fails at line 7 |
| 2 | Truncation (dropped last 100 records) | executions.jsonl copy | **NOT DETECTED** — `verify_chain` → `(True, -1)` |
| 3 | Falsification status flip (`OPEN`→`FIXED`, hash kept) | falsification.jsonl copy (151 recs, 119 chained) | **DETECTED** — fails at line 41 |
| 4 | Full chain rewrite (altered severity HIGH→LOW, rewrote finding text, recomputed all hashes via the real `append_chained`) | falsification.jsonl | **NOT DETECTED** — verifies clean `(True, -1)` |
| 5 | Envelope chain health | envelopes.jsonl (3862) | **HEALTHY** — GENESIS-anchored, linkage OK, 3524 signed / 338 unsigned |
| 6 | Field-stripped envelope (removed `ts`/`actor`/`claim_id`, re-signed with key) | Python `verify()` vs Rust `pl` | **DIVERGENCE** — Python ACCEPTS, Rust REJECTS (`missing field "ts"`) |

## Finding RT-A2-001 (HIGH, NEW): Python/Rust verify divergence on field presence

`compute/envelope.py::verify()` does not enforce presence of `actor`, `claim_id`,
`ts`, `prev_hash`, and does not enforce visible-identity on `actor`/`claim_id`.
The Rust reference (`envelope.rs::verify_with`, lines 318–337) requires every
documented field and rejects invisible-only identities at verify time.

Demonstrated: a key-signed envelope with `ts`/`actor`/`claim_id` stripped passes
Python `verify()` but is rejected by `pl envelope op=verify`. Any downstream
consumer trusting "Python-verified" envelopes accepts structurally incomplete
receipts the reference implementation would refuse. Root cause is spec language:
"Fixed fields" never says "all fields REQUIRED on verify" — Rust read it one
way, Python the other.

Fix: port the Rust presence + identity checks into `compute/envelope.py::verify()`.
File as an XIMPL defect (same class as XIMPL-1/XIMPL-2).

## Finding RT-A2-002 (HIGH, CONFIRMED OPEN): unkeyed chain rewritable + truncatable

Attacks 2 and 4 confirm RT-SWEEP-2026-10-08-001 is still open: a write-capable
attacker can silently delete tail records or rewrite entire history (sha256 is
unkeyed, so recomputation is always possible). `verify_chain` detects in-place
tampering (attacks 1, 3) but is blind to truncation and full rewrite.

The mitigation exists — `integrity.seal()` / `verify_seal()` detect both
(demonstrated: seal catches rewritten-history and truncated files) — but it is
**not applied to the live logs**. Only `registry.json` has seal artifacts;
`executions.jsonl`, `falsification.jsonl`, `envelopes.jsonl` are unsealed.

Fix: seal the live chained logs on a schedule (or witness head hashes
externally). Until then, "append-only" holds only against attackers who cannot
rewrite — i.e., it is tamper-evident, not tamper-proof, and truncation is not
even tamper-evident.

## Finding RT-A2-003 (LOW, by design): unsigned envelope prefix is malleable

338 unsigned envelopes (indices 0–~337, historical pre-sig window) are
recomputable without the authority key. Not a live vuln: the first signed
envelope (index 197) anchors the prefix via `prev_hash`, so rewriting prefix
history breaks the signed chain unless the attacker forges a seal collision.
Documented behavior; no action.

## Envelope spec ambiguities (RECEIPT-ENVELOPE.md)

- **A1 (caused RT-A2-001):** "Fixed fields" never states all fields are REQUIRED
  on verify. Pin it: "verifiers MUST reject envelopes with any listed field missing."
- **A2:** Table says `seal` = "sha256 over canonical envelope minus `seal`";
  sig section says "seal is computed OVER the `sig`". Jointly correct, but the
  table alone reads as excluding `sig`. One-line clarification.
- **A3:** "Every receipt crossing a trust boundary MUST be wrapped" — "trust
  boundary" is undefined. Replace with concrete adoption criteria.
- **A4:** `ts` "RFC3339 UTC" but `Z` vs `+00:00` hash differently (documented as
  opaque). If any consumer ever compares timestamps semantically, this bites.
  Note the non-normalization in the field table, not just the canonical section.
- **A5:** `actor`/`claim_id` format unspecified; Rust enforces visible-identity,
  Python does not, spec is silent. Pick one and pin it.
- **A6:** Python `verify_chain(start_prev=...)` signed-suffix mode (two-tier
  chains) is not mentioned in the spec. Document or remove.

## Notes

- Router AI lanes were down during this run (nvidia timeout, pollinations 402),
  so the spec audit above is manual, not model-assisted.
- `record()` identity gate (`_has_visible_identity`) correctly rejects ZWSP/Cf
  smuggling; non-string identities fail closed. No bypass found in the gate itself.
- `_emit_envelope` holds the envelope-file lock across read+append (no TOCTOU
  there), but executions.jsonl and envelopes.jsonl are not updated atomically —
  a crash between them leaves an execution without an envelope. `envelope_coverage()`
  reports this honestly; not a forgery vector.
