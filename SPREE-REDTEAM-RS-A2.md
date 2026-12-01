# PROOF-LEDGER-RS — Red Team + Crypto Audit (Spree Agent 2 of 2)

**Date:** 2026-10-09 ~02:00 PDT
**Scope:** `~/workspace/proof-ledger/rs/` — hash chain, HMAC/key handling, envelope parser
**Baseline:** 80 existing tests green before attacks
**Red-team tests:** `rs/tests/rt_spree.rs` (4 tests, all pass) — spree artifact, not committed

---

## 1. HASH CHAIN RED TEAM

### RT-SWEEP-001: Unkeyed history rewrite — CONFIRMED

**Attack:** Wrote 3 honest records to a test ledger. Rewrote record 1's data to `"PWNED"`, recomputed `prev_hash`/`hash` forward through the chain. Ran `ledger::verify_chain` on the rewritten chain.

**Result:** `verify_chain` **PASSES** on the forged history. The unkeyed SHA-256 chain in `ledger.rs` provides tamper-*evidence* only against attackers who cannot rewrite the file — any write-capable attacker can forge arbitrary history that verifies cleanly.

**Verdict:** PROVEN — the vulnerability is real and reproduced in code (`rt_sweep_001_chain_rewriteable`).

### Mitigations — VERIFIED

| Mitigation | Test | Result |
|---|---|---|
| Keyed envelopes (HMAC-SHA256) | Forged envelope with wrong key, re-sealed | **REJECTED** — `sig mismatch` |
| Chain-tail anchors | Tampered record 10 in copied chain, ran `verify-chain-anchors.sh` | **CAUGHT** — `prefix hash mismatch` |
| Anchor authenticity | Anchors are `lucidota-receipt/1` envelopes | Attacker cannot forge new anchors without the authority key |
| Anchor deletion | Attacker deletes `chain-anchors.jsonl` | Verification fails closed (missing file) — safe |

**Residual risk:** The unkeyed chain alone is **never trustworthy**. Every consumer must verify through the anchor pins. There is currently no automated enforcement that `verify_chain` is always paired with anchor verification — a caller who invokes `ledger::verify_chain` directly gets a false sense of security. Recommend: deprecate direct `verify_chain` for untrusted inputs, or add a wrapper that requires anchors.

---

## 2. HMAC / KEY HANDLING AUDIT

**Construction:** Standard RFC 2104 HMAC-SHA256 over the audited `sha2` crate. Not hand-rolled crypto — only the standard construction is local code. Correct.

**Key custody:**
- 32 bytes, read from 64-hex-char locked file (`$PL_SIG_KEY` or `~/workspace/keys/PL_SIG_KEY`).
- File is mode 600. Verified on disk.
- `read_key()` errors never include key material — tested (`rt_hmac_key_not_leaked_in_errors`): error strings contain no 64-hex runs, no paths.

**Timing:**
- `ct_eq` is constant-time on content (XOR-accumulate, no early exit). The length pre-check is fine — HMAC output length (32) is not secret, and attacker-controlled input length is already known to the attacker.
- `verify_sig_str` recomputes the full HMAC *before* comparing — no timing oracle on mismatch position.
- Verdict: **no timing oracle found** (by code inspection; wall-clock measurement is CI-noisy and unnecessary given the construction).

**Algorithm agility:** `sig` field is `HS256:<hex>`. Verifier dispatches on prefix, rejects unknown algorithms (`wrong_alg_rejected` test). Ed25519 migration path is clean.

**Hygiene issue (minor):** `hkdf`, `chacha20poly1305`, `blake3` are declared in `Cargo.toml` but **never used** in `src/`. Dead dependencies expand the audit surface for no benefit. Recommend removal.

---

## 3. ENVELOPE PARSER FUZZING

**Method:** 40+ adversarial inputs to `verify_with` — empty map, each required field missing, wrong types per field (numbers/nulls/arrays/objects where strings expected), 8 sig mutations (empty, missing colon, wrong alg, non-hex, wrong case), extra unknown fields, 100KB actor string, 500-level nested payload.

**Results:**
- **0 panics** across all cases (all panics caught via `catch_unwind` — none fired).
- **0 false accepts** — every malformed input was rejected.
- Deep nesting (500 levels) verifies fine — no recursion depth bomb in the parser path.

**Verdict:** parser is robust. PROVEN by fuzz.

---

## 4. NOTES / RESIDUALS

1. **Bundle trust root:** `verify_bundle` uses the unkeyed `ledger::verify_chain` internally. This is safe *only* because bundles are sealed in keyed envelopes (thesis-bundle anchors) — the envelope sig, not the chain, is the trust root. Document this invariant; a future caller who verifies a bundle without checking the envelope sig would be vulnerable.
2. **Replay:** Valid envelopes are replayable (no nonce, no expiry, `ts` not freshness-checked in `verify`). Harmless for idempotent receipt records; would matter if `status=authorized` envelopes are ever used as capabilities. Flag for the authority-key custody decision.
3. **No timestamp validation:** `wrap` accepts caller-supplied `ts`; `verify` does not check skew/expiry. Key-holder is trusted in the current model — acceptable, but note for the custody split (phone-held signing key).
4. **Test artifact:** `rs/tests/rt_spree.rs` contains the 4 red-team tests. Left in place (not committed per instructions); recommend promoting `rt_sweep_001_chain_rewriteable` and `rt_fuzz_envelope_verifier` to the permanent suite — they are the regression guards for the two highest-risk properties.

---

## SUMMARY

| Check | Verdict |
|---|---|
| Unkeyed chain rewriteable | **PROVEN** (RT-SWEEP-001 reproduced) |
| Keyed envelope forgery | **DISPROVEN** — HMAC holds, tested |
| Chain-tail anchors catch tampering | **PROVEN** — tested end-to-end |
| HMAC timing oracle | **DISPROVEN** — constant-time compare, verified by inspection |
| Key leakage in errors/logs | **DISPROVEN** — tested |
| Parser robustness (fuzz) | **PROVEN** — 0 panics, 0 false accepts |
| Dead crypto dependencies | **FOUND** — hkdf/chacha20poly1305/blake3 unused (minor) |
| Direct verify_chain without anchors | **RISK** — false confidence; recommend guardrail |
