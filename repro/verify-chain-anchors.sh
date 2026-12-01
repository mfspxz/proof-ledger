#!/bin/bash
# verify-chain-anchors.sh — fail-closed verifier for the proof-ledger /
# falsification chain-tail anchor file (wave-44 lane chain-keying-broader,
# extends the wave-43 thesis-bundle anchor pattern).
#
# The anchors pin a POINT-IN-TIME snapshot of two append-only chains:
#   proof-ledger/ledger.jsonl   (51 records at anchor time)
#   compute/falsification.jsonl (147 records at anchor time)
# Since the chains are append-only, verification checks the pinned PREFIX:
#   1. Envelope authenticity: `pl envelope op=verify` checks the HMAC sig
#      (authority key) and the prev_hash chain over ALL anchors in the file.
#      A forged or tampered anchor record fails here.
#   2. Prefix pin: sha256 of the first <record_count> lines of the chain
#      file == the file_sha256 the anchor binds. Any modification or
#      deletion of a record within the pinned prefix fails here.
#   3. Tail pin: the hash field of the last pinned record == the tail_hash
#      the anchor binds. A rewrite of the pinned tail fails here.
#
# Exit 0: all anchors authentic and all pins hold.
# Exit 1: any failure, naming the chain and the check that failed.
# Exit 2: usage / missing files.
#
# Work on scratch copies for tamper tests: copy evidence/chain-anchors.jsonl
# and the chain files to /tmp and point ANCHOR_FILE / PL_DIR / CMP_DIR at the
# copies. Never modify the shipped files.

set -u

PL_DIR="${PL_DIR:-$HOME/workspace/proof-ledger}"
CMP_DIR="${CMP_DIR:-$HOME/workspace/compute}"
ANCHOR_FILE="${ANCHOR_FILE:-$PL_DIR/evidence/chain-anchors.jsonl}"
PL="${PL:-$HOME/workspace/proof-ledger/rs/target/debug/pl}"

[ -f "$ANCHOR_FILE" ] || { echo "verify-chain-anchors: anchor file missing: $ANCHOR_FILE" >&2; exit 2; }
[ -x "$PL" ] || { echo "verify-chain-anchors: pl binary not executable: $PL" >&2; exit 2; }

# --- Check 1: envelope chain + sigs (authority HMAC) ---
if ! out=$("$PL" envelope op=verify file="$ANCHOR_FILE" 2>&1); then
  echo "verify-chain-anchors: FAIL envelope chain/sig: $out" >&2
  exit 1
fi
echo "verify-chain-anchors: envelope chain + sigs OK"

# --- Checks 2+3: per-anchor prefix + tail pins ---
fail=0
n=0
while IFS= read -r line; do
  [ -n "$line" ] || continue
  n=$((n + 1))
  fields=$(printf '%s' "$line" | python3 -c "
import json, sys
env = json.load(sys.stdin)
p = env['payload']
h = p['file_sha256']
print(p['chain_id'] + '|' + str(p['record_count']) + '|' + p['tail_hash'] + '|' + h.split(':', 1)[1])
") || { echo "verify-chain-anchors: FAIL cannot parse anchor record $n" >&2; exit 1; }
  chain_id=$(printf '%s' "$fields" | cut -d'|' -f1)
  count=$(printf '%s' "$fields" | cut -d'|' -f2)
  want_tail=$(printf '%s' "$fields" | cut -d'|' -f3)
  want_sha=$(printf '%s' "$fields" | cut -d'|' -f4)

  case "$chain_id" in
    proof-ledger/ledger.jsonl) chain_file="$PL_DIR/ledger.jsonl"; hash_field="hash" ;;
    compute/falsification.jsonl) chain_file="$CMP_DIR/falsification.jsonl"; hash_field="_record_hash" ;;
    *) echo "verify-chain-anchors: FAIL unknown chain_id: $chain_id" >&2; fail=1; continue ;;
  esac

  [ -f "$chain_file" ] || { echo "verify-chain-anchors: FAIL $chain_id: chain file missing" >&2; fail=1; continue; }

  # Prefix byte pin: first <count> lines must byte-match the anchored snapshot.
  got_sha=$(head -n "$count" "$chain_file" | sha256sum | cut -d' ' -f1)
  if [ "$got_sha" != "$want_sha" ]; then
    echo "verify-chain-anchors: FAIL $chain_id: prefix hash mismatch (first $count records): have $got_sha want $want_sha" >&2
    fail=1
    continue
  fi

  # Tail pin: hash field of the last pinned record must match.
  got_tail=$(head -n "$count" "$chain_file" | tail -n 1 | python3 -c "
import json, sys
rec = json.load(sys.stdin)
print(rec.get('$hash_field', ''))
")
  if [ "$got_tail" != "$want_tail" ]; then
    echo "verify-chain-anchors: FAIL $chain_id: tail hash mismatch: have $got_tail want $want_tail" >&2
    fail=1
    continue
  fi

  echo "verify-chain-anchors: OK $chain_id ($count records, prefix + tail pins hold)"
done < "$ANCHOR_FILE"

[ "$fail" -eq 0 ] || { echo "verify-chain-anchors: FAILURES present" >&2; exit 1; }
echo "verify-chain-anchors: ALL OK"
