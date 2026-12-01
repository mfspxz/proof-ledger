# proof-ledger (parent) — organelle mapping decisions

Parent repo (`~/workspace/proof-ledger`): the proof-ledger protocol's Python
glue surface. The nested `rs/` is Tier A and handled separately (wave 4);
this migration covers the parent's Python/glue surface ONLY. Prior wave-5
pass stamped all three units with one shared codon `pg` (host-registry
collision) and dispatched all three `pl` envelope ops to a bare `pl` binary
with no subcommand — every envelope op ran the identical broken command.
Both fixed here.

## Capability units found

| Unit | Source | Organelle ops | Decision |
|---|---|---|---|
| proof-ledger-parity (`pa`) | `probes/ximpl_diff.py` | `diff` | **Bespoke.** XIMPL-1/XIMPL-2 cross-implementation differential: Rust `pl::canon` vs the Python ports (`compute/envelope.py::canonical`, `compute/integrity.py::_canonical`) over `fixtures/ximpl-vectors/`. Differential testing harness with its own report semantics (exit 0 always; divergences reported, not asserted). No ref organelle does cross-implementation diffing. |
| proof-ledger-pl-cli (`pc`) | `pl` (compiled Rust binary — Tier-A substrate) | `wrap`, `verify`, `verify_chain` | **Bespoke (glue facet).** Thin CLI facet over the Tier-A `pl` binary's `envelope` subcommand (`pl envelope op=wrap actor= claim_id= status= payload= [prev=]`, `op=verify file=`, `op=verify_chain file=`). The computation is Rust (wave 4 registers the native organelle); this Tier-B unit is the Python-side invocation contract. The contract is the lucidota-receipt/1 envelope — NOT `ref-hash-seal` (envelope ≠ seal primitive). |
| proof-ledger-projection (`pj`) | `projection.py` | `build`, `check` | **Bespoke.** RFC 6902 operational state projection: replays `ledger.jsonl`, derives JSON Patch ops per record, applies in order → `projection.json`. `build` materializes; `check` returns 0 current / 3 stale. Not `ref-json-validate` (it *derives and applies* patches, building state — validation is incidental). Note: `pl project` (Rust) is the Tier-A counterpart; this unit is the Python glue surface. |

## Reference-organelle check (all 12 considered, none adopted)

- `ref-hash-seal`: the envelope uses sha256 sealing internally, but the
  `pl-cli` contract is the receipt-envelope protocol (wrap/verify/chain with
  ternary claim fields + HMAC authority sig), not the generic seal primitive.
- `ref-json-validate`: projection derives/applies RFC 6902 patches — a state
  fold, not schema validation.
- `ref-ledger-append`: nothing here appends (the parent only reads/verifies;
  appends happen through `rs`).
- Others: no overlap. Verdict: all three genuinely bespoke.

## Deliberate exclusions

- `rs/`: Tier A, separate wave (not dropped — explicitly out of scope here).
- `pl.py.v0`, `ledger.jsonl.v0`, `ledger.jsonl.v0-py`: versioned artifacts
  (prior implementation snapshots, kept as evidence).
- `repro/`, `probes/` (other probes), `fixtures/`, `evidence/`: test/data dirs.
- `rust-nightly.sh`: CI rebuild script (operator tooling, covered by bin-style
  grouping elsewhere if needed — not a ledger capability).
- `hidden_files/`: internal bookkeeping.

## Execution facts

- Valence: Candidate (`wrap` is Write — mints envelopes; `verify`/`verify_chain`/
  `diff`/`build`/`check` are ReadOnly; nothing here is Proven until the Tier-A
  registration lands).
- `wrap` requires capability `proof-ledger.pl-cli:wrap` (envelope minting is
  authority-gated: sig key lives in `$PL_SIG_KEY`, never in manifests/logs).
- fs: `~/workspace/proof-ledger` read; `pl` binary execute.
- network: none. kill: short-lived CLI runs; suspend drains, kill drops.
