# PROOF-LEDGER-RS Spree — Agent 1 Report

**Date:** 2026-10-09 ~02:00 PDT
**Scope:** `~/workspace/proof-ledger/rs/` — envelope.rs (lucidota-receipt/1), canon.rs
**Status:** COMPLETE. No commits (per task).

## Audit findings

### HMAC-SHA256 implementation: PROVEN CORRECT
Reviewed `hmac_sha256` against RFC 2104 construction:
- Key > 64 bytes → hashed first. Correct.
- ipad (0x36) / opad (0x5c) XOR. Correct.
- inner = SHA256(ipad || msg), outer = SHA256(opad || inner). Correct.
- Uses vetted `sha2` crate primitive; only the standard construction is local. No hand-rolled crypto issues.
- `ct_eq` is constant-time on content (length check first — fine, length isn't secret).

### Bugs / gaps found and fixed

**1. `verify_with` did not enforce required fields (missing verification path)**
- Module docs say `ts`, `actor`, `claim_id`, `prev_hash` are "all required", but verify only checked: env, status, sig, payload, payload_hash, seal.
- An envelope missing `ts`/`actor`/`claim_id`/`prev_hash` (with valid sig) would verify.
- **Fix:** Added presence + string-type checks for all four fields before authenticity check.

**2. `verify_with` did not enforce the identity gate (missing verification path)**
- `wrap_with` rejects invisible-only actor/claim_id at mint (parity with Python IDENT-1).
- But `verify_with` accepted them — a non-gated minter's envelope would pass.
- **Fix:** Added `has_visible_identity` checks for actor/claim_id in verify (defense in depth).

**3. `wrap_with` accepted malformed `prev_hash` (fail-open at mint)**
- Empty string, garbage, or truncated hashes were accepted, creating permanently unlinkable chain members.
- **Fix:** Added `valid_prev_hash()` — must be `GENESIS` or 64 hex chars. Rejects at mint.

**4. `hex()` used `format!` per byte (performance)**
- `format!("{:02x}", x)` allocates a String per byte. Called on every wrap (sig + seal), every verify, every `hash_record`.
- **Fix:** Lookup table. Measured **198x speedup** (1.44s → 7.3ms per 100k × 32-byte encodes).
- Also fixed the same pattern in `canon::hash_record`.

### Deliberately NOT changed

**Timestamp format validation — SPEC-TRACE-008 / PL-REQ-020**
- Integration test `timestamp_offset_hashes_as_written` PINS that timestamps are opaque strings at the envelope layer. `"2026-10-09T12:00:00+00:00"` must hash as-written.
- Adding strict RFC3339 validation (`time::parse_iso8601`) would break this pinned spec and the cross-impl contract.
- Timestamps are validated at the freshness layer, not the envelope layer. Correct separation.

## Tests

**New tests (3):**
- `missing_required_fields_rejected` — envelope missing ts/actor/claim_id/prev_hash fails verify (re-signed/re-sealed so only the missing field trips).
- `invisible_actor_rejected_at_verify` — whitespace+ZWSP actor with valid sig fails verify.
- `malformed_prev_hash_rejected_at_wrap` — empty/garbage/truncated prev_hash rejected at mint; GENESIS and real seals accepted.

**Results:**
- Envelope unit tests: **16/16 green** (13 baseline + 3 new).
- Full lib: **46/46 green**.
- Integration (incl. cross-impl vectors): **all green** (3+12+4+5+13+4).
- Total: **87 tests, 0 failures**.

## Files changed (uncommitted)
- `~/workspace/proof-ledger/rs/src/envelope.rs` — required-field checks, identity gate in verify, prev_hash validation, hex lookup table, 3 new tests.
- `~/workspace/proof-ledger/rs/src/canon.rs` — hash_record hex optimization.

## Notes
- Pre-existing warning: `tail_hash` never used in ledger.rs:83 (not mine, left alone).
- No commits per task instructions. Changes are in the working tree.
