# RFC 6902 Operational State Projection

Derived, compact, read-optimized projection of the proof ledger
(`ledger.jsonl`). The ledger stays append-only and authoritative; the
projection is the **live-query layer**: point lookups of claim state without
scanning the chain.

## Design

For each ledger record the builder derives one or more **JSON Patch
(RFC 6902)** operations and applies them in record order to a compact state
document. The patch sequence is the complete, auditable description of how
ledger history folds into current state; `--dump-patches` prints it.

### Record → patch derivation

| ledger record | derived ops (applied in order) |
|---|---|
| `claim` | `add /claims/<id>` → claim view `{id, subject, text, actor, first_observed_at, last_observed_at, state: "claimed", assertions: 0, verifications: 0, ...}` |
| `assertion` | `replace /claims/<id>/state`, `replace /claims/<id>/last_evidence`, `replace /claims/<id>/last_observed_at`, `replace /claims/<id>/assertions` (count+1); probe/target recorded when present |
| `verification` | `replace /claims/<id>/last_verification`, `replace /claims/<id>/verifications` (count+1), `replace /claims/<id>/last_observed_at` |

RFC 6902 has no increment op, so counters are derived as `replace` with the
computed value — the ops remain pure functions of the record plus the prior
doc. An assertion/verification naming an unknown claim first derives
`add /claims/<id>` with a `"stub": true` view so the projection is total over
the ledger (defensive; claims precede their assertions in practice).

JSON Pointer escaping per RFC 6901: `~` → `~0`, `/` → `~1`.

### State document

```json
{
  "schema": 1,
  "claims": { "<claim_id>": { ...claim view... } },
  "_meta": {
    "ledger_hash": "<hash of the last ledger record replayed>",
    "ledger_records": 50,
    "built_at": "<UTC ISO>",
    "builder": "projection.py v1"
  }
}
```

### Concurrency

- **Writers** take an exclusive `flock(2)` on `<out>.lock`, write the full doc
  to `<out>.tmp.<pid>`, `fsync`, then `rename(2)` over `<out>`. Last writer
  wins; both writes complete.
- **Readers** never lock. `rename(2)` is atomic on POSIX, so a reader either
  opens the old complete doc or the new complete doc — never a partial one.
  Torn reads are structurally impossible, and the concurrency test proves it
  empirically.

### Staleness

`_meta.ledger_hash` is the hash chain tip the projection was built from.
`check` compares it against the current ledger tip:

- equal → `current` (exit 0)
- differ → `stale` (exit 3), reports both hashes and record counts
- projection missing → exit 3

Readers that need freshness call `check` before trusting the doc.

### CLI (Python reference)

```
python3 projection.py build [--ledger L] [--out O] [--dump-patches P]
python3 projection.py check [--ledger L] [--out O]     # 0 current / 3 stale / 3 missing
```

Defaults: `--ledger ledger.jsonl`, `--out projection.json` (same dir as ledger).

### CLI (Rust port — `pl project`, SPEC-GAP-PL-009 closed 2026-10-09)

The Rust port follows the `pl` binary's house style (k=v flags, hand-rolled
parser — no clap), which deliberately diverges from Python's `--ledger/--out`:

```
pl project op=build [ledger=PATH] [out=PATH] [dump_patches=PATH]
pl project op=check [ledger=PATH] [out=PATH]
```

Defaults: `ledger=ledger.jsonl`, `out=projection.json`.

### Incremental tail-replay (SPEC-GAP-PL-010 closed 2026-10-09)

`op=build` is checkpointed: when `<out>` already holds a trustworthy
projection, only the tail is replayed.

- **Checkpoint scheme (index-based, no sidecar):** the projection doc is its
  own checkpoint — `_meta.ledger_records` (N) and `_meta.ledger_hash` (tip).
  There is no sidecar file, so there is nothing to desync.
- **Continuity check (fail-closed):** record N-1's hash must equal
  `_meta.ledger_hash`. Fewer than N records, or a hash mismatch, means the
  ledger was rotated/rewritten since the build — the builder never guesses.
  Default: **loud full-replay fallback** (stderr warning + `_meta.rebuilt_from:
  "full"`); the library option `BuildOptions.no_full_fallback` refuses
  outright instead (hard `Continuity` error, exit 3, nothing written).
- **Tail replay** runs records `[N..]` through the identical
  `derive_ops`/`apply_patch` path (true record indices feed error context).
  The ledger is snapshotted at read time and parsed lazily — only the
  continuity record and the tail are JSON-parsed, so reaching the tail is
  O(file size) without O(N) parse cost.
- **Idempotent no-op:** when the projection is already current, nothing is
  written (mtime untouched, no lock churn); stderr reports `current`, exit 0.
- **Crash safety:** the same flock+tmp+fsync+rename protocol — a kill -9
  mid-replay leaves the old projection intact; `check` then reports
  stale (never corrupt).
- `--dump-patches` on an incremental build emits only the tail ops, with
  true ledger indices (`{"record": N+i, ...}`) — the dump is a per-build
  artifact, not a cumulative log.
- `check`'s `stale` report carries `behind_by` (record-count delta).

Measured (2026-10-09, debug build, 100k-record / 14MB projection):
full replay 101k = 31.7s (3,187 records/s); incremental 1k tail = 11.6s;
**speedup ≈ 2.7–3.1×** — below the work order's 10× bar. The honest
breakdown: checkpoint parse ≈ 5.9s + full-doc rewrite ≈ 5.9s dominate; the
tail derive/apply is ~1s. The O(N) ledger *scan* is not the bottleneck (lazy
line scan), so the §1.3 byte-offset sidecar would not address the actual
cost — the fixed O(projection-size) parse+rewrite is inherent to the
index-based design. No redesign: the ~3× win is real, absolute times are
acceptable, and the ratio holds as the ledger grows (both paths scale with
projection size). Revisit only with a different storage shape (streaming /
binary projection), not a sidecar.

Exit-code table (pinned; wave-39 aligned Python's `stale` to the Rust
oracle — both now exit 3, and the JSON body distinguishes the states):

| command | state | exit |
|---|---|---|
| `op=build` | success (full / incremental / fallback-full) | 0 |
| `op=build` | already current — no-op, stderr says `current`, mtime untouched | 0 |
| `op=build` | bad JSONL line / missing ledger / write failure | 3 (stderr names file + line) |
| `op=check` | current | 0 |
| `op=check` | stale / missing / corrupt | 3 (JSON `status` field says which) |
| `op=check` | schema not understood | 4 |
| `op=<anything else>` / missing `op=` | usage | 2 |

`check` prints the same JSON report keys as Python (`status`,
`ledger_hash`, `ledger_records`, `projection_hash`, `projection_records`,
plus `projection`/`error` where applicable).

Equivalence: parsed-`Value` equality modulo `_meta.builder`
(`"pl project vX"` vs `"projection.py v1"` — must differ) and
`_meta.built_at`. Byte-identical output is not required and not asserted.

Hardening beyond the Python reference (documented, not a redesign):
- Empty ledger: Rust prints an empty tip (Python matched this behavior wave-38).
- Tail record without `"hash"`: Rust records a null tip and continues
  (Python matched this behavior wave-38 — was a `None[:12]` TypeError).
- A projection doc whose `schema` is not `1` is refused (exit 4).
- On wasm32, `pl project` fails honestly (exit 2): the projection is a
  host-side read layer requiring the filesystem and `flock(2).

## Language choice (documented reason for Python first cut)

Rust-first is the standing order, and the `pl` binary owns the ledger's
write path. This projection is a **derived read layer**: JSON Patch folding,
stdlib file locking, and CLI plumbing. Python is the ledger's reference
implementation language (`pl.py.v0`), so the first cut in Python validates
the derivation rules, state schema, and staleness semantics with the least
moving parts. The Rust port landed 2026-10-09 as a `pl project` subcommand
(`rs/src/projection.rs`, SPEC-GAP-PL-009); the Python reference stays the
spec until the campaign promotes one implementation canonical.

## Honest limits

- Projection is a cache, not evidence: it cites the ledger tip, it never
  replaces the chain. Any dispute is settled by re-reading `ledger.jsonl`.
- Cross-machine readers need the projection shipped to them; this solves
  local concurrency, not distribution.
- Incremental tail-replay (SPEC-GAP-PL-010, closed 2026-10-09) removes the
  old full-replay-on-every-build cost; residual fixed cost is the
  O(projection-size) checkpoint parse + full-doc rewrite (~12s at 14MB in
  debug). The CLI pins the work-order defaults (loud fallback on rotation);
  `BuildOptions::{no_full_fallback, force_full}` are available at the
  library level for callers that need refusal semantics or forced rebuilds.
