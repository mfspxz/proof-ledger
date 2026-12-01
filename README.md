[Active R&D Lab] — no CI runs on record; active development, expect rough edges.

# Proof ledger

Machine-readable implemented / deployed / behaviorally-proven states.
A claim is UNKNOWN until each state carries evidence. No state is declared
by a worker; each is established by a check.

- `pl claim id=... subject=... text=...` — open a claim.
- `pl mark id=... state=implemented|deployed|proven evidence=... [probe=...]` — attach evidence.
- `pl status [id=...]` — trinary per state.
- `pl verify id=...` — re-run the proven probe NOW; appends PASS/FAIL.
- `pl audit --integrity|--semantics|--evidence|--full` — deterministic audits.
  Semantics enforces the lifecycle (no verification without assertion, no
  stale verification, no duplicate claim identity); evidence requires probe
  contracts on proven assertions.
- `pl repair` — amputate a crash-torn tail ONLY (mid-file corruption is
  refused); the amputation is appended as a `repair` record.
- `pl bundle op=create id=... out=...` — reproducible proof bundle
  (`lucidota-proof-bundle/1`): chain prefix + manifest + bundle hash.
- `pl bundle op=verify file=...` — re-verify a bundle from scratch.
- `pl envelope op=wrap|verify` — `lucidota-receipt/1` envelopes.

Ledger: `ledger.jsonl` (append-only). The `proven` state should carry a `probe`
shell command so any operator (or cron) can re-verify behaviorally.

Probe kinds (typed, no default shell): `command` (argv, no shell), `http`
(method/url/expected status/body), `shell` (explicitly labeled), `file`
(path + optional sha256/min-size), `unixsocket` (connect/send/expect),
`contract` (JSON document dotted-path field assertions).

Doctrine: source truth != runtime truth. "Shipped" = all three states green.
