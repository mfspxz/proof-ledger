# Receipt Envelope v1 (`lucidota-receipt/1`)

Standardized transport wrapper for ternary-claim receipts. Adopted in the
Oct-8 repair wave ("Standardize the Envelope").

## Doctrine

The **claim schemas stay bespoke**: `claimed / established / authorized`
is our ternary vocabulary, and SCITT / SLSA / SPIFFE do not model it —
something custom was always going to exist there. The sin was never the
custom schemas; it was hand-rolled *cryptography* and ad-hoc transport
shapes. So: bespoke logic, boring envelope.

## Envelope

Fixed fields, canonical JSON (keys sorted, compact, no floats — see
`rs/src/canon.rs`). Every receipt crossing a trust boundary MUST be
wrapped:

| field | meaning |
|---|---|
| `env` | `"lucidota-receipt/1"` — verifiers reject anything else |
| `ts` | RFC3339 UTC sealing time |
| `actor` | who sealed it (human, service, device) |
| `claim_id` | the claim this receipt speaks about |
| `status` | `claimed` \| `established` \| `authorized` |
| `payload` | arbitrary JSON object (the bespoke record) |
| `payload_hash` | sha256 over canonical `payload` |
| `prev_hash` | previous envelope's `seal`, or `"GENESIS"` |
| `seal` | sha256 over canonical envelope minus `seal` |

## Status vocabulary (decided 2026-10-08)

The three states are **disjoint** (Principle of Ontological Distinction):
the differentia is always an *observable condition of the receipt*,
never the guest's success or failure. Outcome lives in the payload;
`status` describes the receipt's own standing.

- `claimed` =def. a receipt whose chain is open but which carries no
  terminal observation. Necessary and sufficient: chain opened ∧
  terminal observation absent. Intent or attempt recorded; outcome
  unknown. Covers infrastructure errors that pre-empt a terminal state.
- `established` =def. a receipt carrying a terminal observation with
  intact chain linkage. Necessary and sufficient: terminal observation
  present ∧ chain verifies. The guest's exit code is **orthogonal** — a
  failed guest is still an established receipt, because what was
  established is the *observation*, not the success.
- `authorized` =def. a receipt the sealing authority has endorsed
  (endorsement axis; existing third state, semantics unchanged).

RCPT-009 resolution: the daemon was right to mark a completed-but-
guest-failed execution `established`. The benchmark corpus expectation
was the error (it read "established" as "succeeded"), and is corrected
in `files/CORPUS-SPEC-CORRECTIONS-2026-10-08.md` §4 — not the daemon.
All receipts ever minted remain valid under these definitions
(monotonic extendibility: no migration, no re-sealing).

Evaluator guidance (binary checks before semantic scoring): determine
status from structure first — chain verifies? terminal observation
present? — then score what the guest did from the payload's outcome
fields. Never infer status from outcome.

`sig` is the authority signature layer (implemented 2026-10-08, wave-2 —
closes RT-2026-10-08-ENV-1). Format: `"HS256:<hex>"` — HMAC-SHA256 over the
canonical envelope minus `seal` and minus `sig`, keyed by the authority key.
Algorithm-agile by construction: verifiers dispatch on the `ALG:` prefix and
reject unknown algorithms, so a future ed25519 migration needs no envelope v2.

- REQUIRED. Verifiers REJECT envelopes with a missing, malformed, or invalid
  `sig` — fail closed. There is no legacy/unsigned path: an envelope that
  cannot prove it was sealed by the authority key is not authenticable.
- The `seal` is computed OVER the `sig`, binding the signature into the chain.
- Algorithm choice (documented, not defaulted): HS256, not ed25519. Sign and
  verify both live inside the authority's custody boundary on this machine —
  a symmetric MAC is the boring standard (RFC 2104) there, built as the
  standard HMAC construction over the audited `sha2` crate (not hand-rolled
  crypto: the primitive is vetted, only the standard construction is local
  code). ed25519 becomes right the day signing and verifying split across
  trust boundaries — that is the open AUTHORITY-KEY CUSTODY question
  (goal_b4eaabcc3b4d, see `proof-ledger/KEY-CUSTODY.md`).
- Key: `$PL_SIG_KEY` or `~/workspace/keys/PL_SIG_KEY` (mode 600), 32 bytes
  hex-encoded. Read at call time, never logged, never in errors, never
  committed. A missing/unreadable key fails wrap AND verify closed.
- Pre-sig / unsigned envelopes (minted before 2026-10-08 wave-2, plus a
  historical window of unsigned envelopes interleaved with signed ones)
  verify for integrity+chain only — which is all they ever provided (the
  redteam proved it). They are history, not a bypass:
  `compute/ledger.py` `verify_envelopes()` verifies chain linkage
  uniformly across every envelope and applies per-envelope tiered
  strictness (RT-2026-10-08-TWOTIER-1): signed envelopes must
  authenticate, unsigned envelopes verify integrity-only and are
  reported as such. Tier is a property of the envelope (`sig` present
  or not), never timestamps. An unsigned envelope can never attain
  authenticated status, and tampering with one is detected exactly
  like tampering with a signed one.

## Reference implementation

`rs/src/envelope.rs` — `wrap()` / `verify()` / `verify_chain()`, plus
key-injectable `wrap_with` / `verify_with` / `verify_chain_with` for
hermetic tests (negative controls: forged sig, missing sig, wrong alg,
spliced chain member — all rejected). CLI unchanged:

```
pl envelope op=wrap actor=luci claim_id=c1 status=claimed payload='{"kind":"assertion"}' [prev=SEAL]
pl envelope op=verify file=envelopes.jsonl
```

## Canonical JSON contract (pinned 2026-10-08, ENVELOPE-XIMPL)

Cross-implementation verification lives or dies on byte-identical
canonicalization. The contract both impls MUST satisfy:

- **UTF-8, raw.** Non-ASCII codepoints are emitted as UTF-8 bytes, NOT
  `\uXXXX`-escaped. This matches JCS (RFC 8785) and the Rust reference
  (`serde_json::to_string`). The Python port (`compute/envelope.py`)
  previously used `json.dumps` with `ensure_ascii=True` — **defect XIMPL-1
  (HIGH, CLOSED 2026-10-08, wave-26 pl-ximpl-1)**: for any non-ASCII payload
  the port's `payload_hash` / `sig` / `seal` differed from the reference.
  Fixed: `ensure_ascii=False` in both `compute/envelope.py` and
  `compute/integrity.py::_canonical`; differential 0/19 divergences.
- **Keys sorted** (codepoint/byte order — identical for valid UTF-8),
  **compact separators** (`,` `:`), no insignificant whitespace.
- **No floats, ever.** Both impls reject f64 anywhere in the envelope.
- **Integers: signed 64-bit range.** The port accepts arbitrary-precision
  integers (exact decimal digits); the reference impl's `serde_json`
  parses integers beyond u64 as f64 and then rejects them — **defect
  XIMPL-2 (MEDIUM, OPEN)**: accept/reject divergence. The interoperable
  contract is i64; payloads MUST NOT carry integers outside
  [-2^63, 2^63-1] until both impls agree on arbitrary precision
  (tracked as a future extension, not a silent behavior gap).
- **Timestamps are opaque strings** to the envelope layer (RFC3339 UTC by
  convention; `+00:00` offsets hash as written, not normalized).

## Cross-implementation proof

- `fixtures/envelope-vectors.json` — 14 vectors + 5 negative vectors,
  generated from `compute/envelope.py` by `compute/gen_envelope_vectors.py`
  (sealed with the PUBLIC test key `0x5a*32` — NOT the authority key;
  the real key is never read by the generator).
- `rs/tests/envelope_vectors.rs` — the reference impl must reproduce every
  vector byte-identical. Known divergences are pinned by defect ID
  (XIMPL-1, XIMPL-2): a vector may diverge ONLY in the documented way,
  and the suite FAILS on any unpinned divergence — or on a pinned vector
  that stops diverging (promote it back to byte-identical).

## Adoption checklist

- [x] `pl` (Rust proof ledger) — reference implementation, tested
- [x] `compute/ledger.py` executions stream — emits envelopes on record()
      (2026-10-08; `compute/envelope.py` is a byte-faithful port, proven by
      `compute/envelope_test.py`: Python wrap -> Rust verify AND Rust wrap
      -> Python verify, both directions green; cross-language tamper
      rejected both ways). Pre-adoption executions (17 records) have no
      envelopes — reported honestly by `ledger.envelope_coverage()`, not
      backfilled.
- [x] Exchange worker (JS) — verify envelopes at ingest boundary
      (implemented 2026-10-09, wave-32, exchange@3a9ef2b: `envelope.js` JS port
      of the verify path + `requireEnvelope` on POST /v1/complete, /v1/observe,
      /v1/ballots, fail-closed with `envelope_rejections` audit; 71 local
      checks green. LOCAL-ONLY — live-D1 apply/deploy is CF-gated.)
- [ ] AdhKey authority receipts — wrap before transport

New code MUST NOT invent a second envelope. Extend this one.
