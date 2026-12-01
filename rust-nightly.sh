#!/bin/bash
# rust-nightly: rebuild Rust binaries + audit Rust coverage. Runs 22:00 daily.
# Reports: build failures ALWAYS; new non-Rust code (drift) as a flag.
set -u
export PATH="$HOME/.cargo/bin:$PATH"
LOG=~/workspace/proof-ledger/hidden_files/rust-nightly.log
mkdir -p ~/workspace/proof-ledger/hidden_files
{
echo "=== rust-nightly $(date -u +%FT%TZ) ==="
# 1. rebuild pl
cd ~/workspace/proof-ledger/rs && cargo build --release 2>&1 | tail -1 && cp -f target/release/pl ~/workspace/proof-ledger/pl && echo "pl: rebuilt"
# 1b. canonical-JSON pin (ADR-CANON-JSON-CONSOLIDATION option C):
# fails loudly on ANY byte-level divergence among canon::cjson, pl::canon,
# and compute/envelope.py::canonical. XIMPL-2 (u64-beyond-i64) was CLOSED
# by wave-34 canon alignment — the pin treats it as a hard failure now
# (see ci/cjson-pin.py KNOWN_DIVERGENCES, currently empty).
export TMPDIR="${TMPDIR:-$HOME/workspace/scratch/tmp}"
python3 ~/workspace/proof-ledger/rs/ci/cjson-pin.py 2>&1 | tail -3
# 2. indy-reads compiles + tests green
cd ~/workspace/indy-reads && cargo test 2>&1 | grep -E "^test result" | head -4
# 3. coverage audit
cd ~/workspace
for d in indy-reads exchange proof-ledger; do
  rs=$(find $d -name "*.rs" -not -path "*/target/*" | xargs wc -l 2>/dev/null | tail -1 | awk '{print $1}')
  js=$(find $d -name "*.js" -not -path "*/target/*" -not -path "*/node_modules/*" -not -path "*/.venv/*" | xargs wc -l 2>/dev/null | tail -1 | awk '{print $1}')
  py=$(find $d -name "*.py" -not -path "*/target/*" -not -path "*/.venv/*" -not -path "*/__pycache__/*" | xargs wc -l 2>/dev/null | tail -1 | awk '{print $1}')
  tot=$((rs+js+py)); pct=$(( rs*100 / (tot>0?tot:1) ))
  echo "$d: rust=${rs:-0} js=${js:-0} py=${py:-0} rust_pct=${pct}%"
done
# 4. drift: non-Rust source files modified in last 24h
echo "--- drift (non-Rust touched <24h):"
find indy-reads exchange proof-ledger -type f \( -name "*.js" -o -name "*.py" \) -not -path "*/target/*" -not -path "*/node_modules/*" -not -path "*/.venv/*" -not -path "*/__pycache__/*" -mtime -1 2>/dev/null | head -20
echo "=== done ==="
} >> "$LOG" 2>&1
tail -30 "$LOG"
