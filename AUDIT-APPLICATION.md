# AUDIT-APPLICATION — proof-ledger (brutal-audit rollout, slice 1/8)

**Date:** 2026-10-10 ~15:20 PDT. **Lane:** brutal-audit slice 1/8.
**Applies:** `~/workspace/dogfood/audit/RIGOR-AUDIT.md` (R-1..R-12) +
Zack's standing rigor doctrine.

This repo is the evidence-protocol layer (Rust `pl` + `ledger.jsonl`),
not the red-team loop. Most findings adapt rather than apply
directly; the audit note still records each finding.

## R-1 — fix claims instance-only; one book
N/A (adapted). This repo mints evidence records (claims/assertions),
not fix claims; the fix-claim machinery lives in compute's
falsification log (see that repo's AUDIT-APPLICATION.md). No
PROVEN/FIXED fix claims exist here to re-scope. Recorded, not
skipped: if fix-claim kinds ever land in this ledger, they inherit
the doctrine's scope rules.

## R-2 — honest guardrail bounds
APPLIED (already honest; confirmed, no change). RECEIPT-ENVELOPE.md
documents the sig layer's bound: HS256 (HMAC, RFC 2104) is the
deliberate choice because sign+verify live inside one custody
boundary; ed25519 becomes right only when signing/verifying split
trust boundaries — the open AUTHORITY-KEY CUSTODY question
(KEY-CUSTODY.md, goal_b4eaabcc3b4d). Pre-sig unsigned envelopes verify
integrity-only and can never attain authenticated status. The bound
is frozen as documented; no hardening past it was found in flight.

## R-3 — out-of-band head copy
APPLIED. `~/workspace/dogfood/audit/oob-heads/proof-ledger.json` now
holds: 141 records audited (`pl audit --full` OK), tail kind
checkpoint, head_hash=b631c472842c, tail signed=false. Policy: manual
parent-agent refresh only; the pipeline never writes there. Same-VM
limitation documented honestly — and sharpened: `pl checkpoint`
itself prints "(unsigned)", so the in-band checkpoint is a
convenience pointer, not an anchor. Missing/stale oob copy ->
integrity UNKNOWN, never PROVEN.

## R-4 — backlog triage
N/A. No defect backlog lives in this repo (defects live in
dogfood/_product-defects.md). No standing HIGHs to triage here.

## R-5 — signature games best-effort
N/A. No denylist/strip machinery in this repo. (The envelope `sig`
layer is authentication, not a signature-pattern game; R-5 does not
apply to it.)

## R-6 — detectors with consumers
N/A. No detectors/tripwires in this repo.

## R-7 — property vs change-detection tests
APPLIED — found one live instance. `rs/tests/projection.rs`
`t009_2_real_ledger_differential` pinned `claims.len() == 0` against
the LIVE `~/ledger/ledger-0001.jsonl`; other lanes have since written
claims there, so the assertion failed. The py-vs-rs differential (the
actual property) still agreed. Fixed by DELETING the stale count
assertion with a rationale comment, not by re-pinning the new count
(R-7: never rewrite an expectation to match new behavior without
adversarial sign-off; a live external ledger's count is not a
property of this code).

## R-8 — no unsigned "provenance"
APPLIED (already compliant; confirmed, no change). Envelope `sig`
is REQUIRED and fail-closed (no legacy/unsigned path for new
envelopes); pre-sig unsigned envelopes are integrity-only and labeled
as such; `pl checkpoint` declares "(unsigned)" in its own output.
Nothing here invites misreading.

## R-9 — frozen schema
APPLIED (adapted). Ledger records carry a `schema` field;
`pl audit` enforces JSON validity + schema + hash chain + canonical
form (audit.rs I1/I2/I3); `pl claim` enforces first-write-wins on
claim text (rc=4 on conflicting re-claim). No verdict/prose-status
field exists on ledger records, so the prose-decay class does not
apply. Schema changes would need a versioned migration, not silent
extension — recorded as the standing rule.

## R-10 — live record-keeping
APPLIED. Ran `pl audit --full` live this pass: OK, 141 records
checked. Ran `pl checkpoint` live: root=b631c472842c (unsigned).
No stale scoreboards in this repo.

## R-11 — explicit UNKNOWN list
- Whether the 141-record chain matches what was originally written:
  UNKNOWN absent an independent auditor holding the oob head (the oob
  copy now exists; no external confirmation yet).
- Authority-key custody (who holds $PL_SIG_KEY, rotation state):
  UNKNOWN to this lane — see KEY-CUSTODY.md (open question).
- Whether any historical unsigned envelope was tampered with:
  UNKNOWN beyond chain-integrity (integrity-only is all they claim).

## R-12 — no unsourced footnotes
N/A. No oral claims or flake footnotes in this repo's docs; the one
anomaly found (stale test count) was measured, not oral.

## Tests
- `cargo test` (rs/): 92/92 green — measured this pass (51 unit + 3 +
  12 + 4 + 5 + 13 durability + 4; includes the R-7 fix above).
- `pl audit --full`: OK, 141 records — measured.
- Python projection_tests.py: NOT run (covered by the rs differential
  suite; labeled not-run, not green).

## Commits
- 016150e — R-7 stale-assertion fix in rs/tests/projection.rs +
  AUDIT-APPLICATION.md x2 (this pass).

## Wont-fix list
- (none)
