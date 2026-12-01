# AUTHORITY-KEY CUSTODY — OPEN QUESTION (not decided here)

Tracked: goal_b4eaabcc3b4d (`authority-key-and-runner-root-custody`).

## What exists today (2026-10-08, wave-2)

- One authority key: 32 bytes, hex-encoded, at `~/workspace/keys/PL_SIG_KEY`
  (mode 600; `$PL_SIG_KEY` overrides the path). Generated 2026-10-08 from
  `/dev/urandom`. It signs `lucidota-receipt/1` envelopes (`sig` field, HS256)
  via `pl envelope op=wrap` and `compute/ledger.py::record()`.
- Verification (`pl envelope op=verify`, `compute/envelope.py::verify`)
  reads the same file. Sign and verify therefore both live inside the
  authority's custody boundary on this machine.
- The key value has never appeared in chat, logs, errors, or git. Only the
  path and the algorithm are documented.

## What is NOT decided (for Zackary)

1. **Who holds the signing key long-term** — this VM's filesystem, a
   hardware-backed store, Zackary's phone, split custody?
2. **Whether sign and verify should split across trust boundaries** —
   that split is what would justify migrating `sig` from HS256 to ed25519
   (the envelope field is algorithm-agile: `ALG:hex`, verifiers dispatch on
   the prefix).
3. **Rotation policy** — secret freeze is in force: no independent rotation.
   Rotation is Zackary's explicit action.
4. **Scope** — one key for envelopes only, or shared with checkpoint
   signing / other authority functions?

No wave, agent, or cron may decide these. This file records the question;
the goal tracks the decision.
