# PROVENANCE ENFORCEMENT — the Primary Rule

**Standing order from Zack, 2026-10-09 ~06:49 PDT. Precedence: highest.**

> Every significant change or plan must prove provenance: show its work,
> cite its sources every step of the way, with hashes to back it — or it is
> rejected, always. Output that does not prove its work is treated as
> hostile-actor output.

This document defines what "prove it" means mechanically, who enforces it,
and how verification stays lightning fast.

## 1. What counts as "significant"

Anything that changes the world or the record of the world:

- code written or modified, configs, schemas, migrations
- plans, work orders, lane briefs, architectural decisions
- memory/doctrine writes (MEMORY.md, standing directives)
- outbound communications, published artifacts
- money movement, purchases, grants
- anything appended to the ledger as a decision

Casual chat is exempt until it becomes a decision — at which point the
decision, not the chat, carries the envelope.

## 2. Who enforces it

**The deterministic governor, mechanically.** Not a human reviewer, not vibes.

Three enforcement gates, all in Rust, all fail-closed:

1. **Generation gate (LiteBox).** Work executes inside the sandbox. The
   sandbox emits an execution receipt: code hash, input hashes, output hash,
   policy decision. Provenance is *generated at execution*, not asserted
   afterwards. An agent cannot produce an output without the sandbox
   witnessing how it was produced.
2. **Ingest gate (governor).** Nothing enters the ledger, the codebase, the
   memory, or an outbound channel without a valid proof envelope (§3).
   Invalid envelope → rejected at the membrane. The shell is the membrane;
   the tool is the protein.
3. **Serving gate (provenance-first UI).** Every claim shown to Zack carries
   its proof inline: hash, citations, derivation. Per the UX doctrine, AI
   output is provenance-first and reversible.

**Hostile-actor rule:** unproven output is rejected at ingest. An agent that
repeatedly emits unproven output is quarantined: its outputs are distrusted
by default and the pattern is written to the ledger as an incident. Graduated
response: reject → flag → quarantine. No warnings theater — the ledger
records each step.

## 3. The proof envelope (v2, extends RECEIPT-ENVELOPE.md)

Every significant change ships with:

```
claim:          what is asserted / changed (canonical bytes)
claim_hash:     BLAKE3(canonical claim)
parents:        [hashes of prior claims this derives from]   // Merkle DAG
citations:      [{uri, content_hash, retrieved_at}]           // every step
execution:      LiteBox receipt {code_hash, input_hashes, output_hash, policy}
actor:          who/what produced it (agent id, device, chat)
timestamp:      UTC ISO-8601
```

Rules:

- Every factual claim inside a plan/change cites the source it came from,
  with that source's content hash. "The docs say X" without a URI + hash
  is not a citation.
- Derivations list parent hashes: the envelope forms a Merkle DAG (like git).
  `git log` for beliefs.
- Hashes are BLAKE3 (GB/s, secure). SHA-256 accepted where RFC 6962
  interop is needed.
- Canonicalization before hashing: fixed field order, UTF-8, no whitespace
  ambiguity. Same bytes → same hash, always.

## 4. Lightning-fast verification

Verification has three paths. The common case must never touch the network
or re-read history.

### Hot path: filter lookup (microseconds, local)

A **binary fuse filter** (FastFilter family — faster and ~10% more compact
than classic Bloom filters) holds the hashes of all proven claims. Lookup is
a few hash computations against a local byte array. No I/O, no network.

False positives are eliminated CRLite-style: because the universe of true
claims is *known* (it is his own ledger), false positives can be enumerated
exactly and corrected with a second cascade layer — the same trick Mozilla
uses to compress 6.7 GB of revocation data into a ~1.3 MB filter that
Firefox queries locally.

- Filter says **no** → claim is unproven. Reject. (No false negatives, ever.)
- Filter says **maybe** → warm path.

### Warm path: Merkle inclusion proof (O(log n) hashes)

The ledger is committed into an RFC 6962-style Merkle tree. A claim proves
membership with ~log2(n) sibling hashes against a signed tree head — about
15 hashes for a 20,000-entry log. No re-reading history.

Signed Tree Heads are gossiped; every new root ships with a **consistency
proof** against the previous root, proving append-only evolution. A rewritten
history cannot produce a valid consistency proof — the math forbids it.

### Cold path: full re-verification

Recompute hashes, re-fetch citations, re-run the LiteBox receipt check.
Used for audits, disputes, and court-grade evidence. Slow is fine here —
it runs rarely, and the hot/warm paths already gate everything.

### Why this is fast in practice

| Path  | Cost | When |
|-------|------|------|
| Filter lookup | ~µs, local RAM | every claim, every time |
| Inclusion proof | ~15 hashes, ms | challenged / sampled claims |
| Full re-verify | seconds–minutes | audits, court |

The 95/5 split holds: 95% deterministic machinery (filters, Merkle proofs,
hash recomputation), 5% judgment (is this citation actually relevant).

## 5. How each substrate helps

- **LiteBox** — the execution substrate. Sandboxed runs emit receipts
  (code/input/output hashes + policy decision) automatically. Provenance is
  a *byproduct of execution*, which is the only way to make "show your work"
  cheap enough to be universal. Use LiteBox; never be its slave — the
  governor stays above it.
- **Merkle trees** — the tamper-evidence layer. Inclusion proofs ("this
  claim is in the log") and consistency proofs ("history was only appended
  to") in O(log n). Light clients verify without trusting the operator.
  Precedent: Certificate Transparency (RFC 6962/9162), Sigstore Rekor.
- **Multiple graphs ontology (GO-50 → D-25 → C-25)** — provenance *is* a
  graph. Claims, evidence, sources, actors, executions are nodes; edges are
  typed: `derived-from`, `cites`, `attests`, `executed-by`, `witnessed-by`.
  "Why do we believe X?" is answered by graph traversal, not by re-reading
  chat logs. The entity graph already being built is the query surface.
- **Ledger** — the append-only substrate everything commits to. Hash-chained,
  UTC-timestamped, attributed. The Merkle tree commits to ledger batches;
  the fuse filter is built from ledger claim hashes; the provenance graph's
  edges are ledger entries. One substrate, three proof structures over it.

## 6. What changes for agents (including me), effective immediately

1. Every significant change/plan I produce carries §3 envelopes: claims,
   hashes, citations with content hashes, derivation parents.
2. Research cites sources with URIs, quoted or summarized — never
   reconstructed-from-memory "facts."
3. Numbers are labeled measured / estimated / cited, with the source.
4. Corrections propagate: when a claim is corrected, the correction is a new
   claim node with a `supersedes` edge to the old hash. History is never
   rewritten.
5. Anything I cannot prove, I label UNKNOWN and say what would prove it.

## 7. Rollout

- [x] Doctrine recorded (this file) + standing memory entry
- [ ] Envelope v2 schema formalized as JSON Schema in proof-ledger
- [ ] Fuse-filter builder over ledger claim hashes (Rust, in proof-ledger/rs)
- [ ] Merkle tree over ledger batches + signed tree heads (RFC 6962 shape)
- [ ] Governor ingest gate: reject envelope-less writes (Rust)
- [ ] LiteBox receipt → envelope auto-fill
- [ ] Provenance graph projection (GO-50/D-25/C-25 node/edge types)
- [ ] Lane brief-lint extended: briefs without provenance sections fail lint

## Provenance of this document

- Ordered by: Zack, 2026-10-09 ~06:49 PDT, side chat 6a07eac4 ("PonyTrack")
- Research sources (retrieved 2026-10-09):
  - Mozilla CRLite (Bloom filter cascade; 6.7 GB → ~1.3 MB; local verification):
    https://github.com/mozilla/crlite
  - CRLite design discussion (cascade false-positive elimination):
    https://github.com/mozilla/crlite/issues/44
  - Certificate Transparency, RFC 6962/9162 (Merkle inclusion + consistency proofs, STH gossip)
  - Sigstore Rekor (transparency log for software artifacts):
    https://github.com/rishabhbudhouliya/software-supply-chain-security
  - AEGIS (RFC 6962 Merkle logs for AI agent decisions, witness co-signature):
    https://github.com/justin0504/aegis/blob/HEAD/apps/marketing/src/content/blog/cryptographic-audit-logs-merkle-sigstore.md
- Prior art in his own system: RECEIPT-ENVELOPE.md (lucidota-receipt/1),
  proof-ledger/rs (hash-chained), pt-organelle-core ("shell is the membrane"),
  LiteBox substrate goal (goal_f873b980a5bb)
- Document SHA-256: `b39e36cc0ff49566954b265801aabbc16c49137c6d30f9e0d7eeaa35cffe12be`
