#!/bin/bash
# queue_state.sh [queue.txt] [DATA-MAP.md] — BKX-111 queue-state reporter.
# Prints trees done, trees remaining, and bytes remaining for the backup queue.
# Definitions (deterministic, re-runnable):
#   queue tree   = one line of queue.txt: <tar-eligible B>\t<du B>\t<tree path>
#   done         = queue tree whose path appears as the first cell of a
#                  DATA-MAP backup-log row containing VERIFIED and a .tar.gz name
#                  (a trailing " (…)" annotation on the tree cell is stripped)
#   bytes        = tar-eligible bytes (queue.txt column 1)
set -u
QUEUE="${1:-$HOME/workspace/proof-ledger/docs/backup-programme-tooling/queue.txt}"
DATAMAP="${2:-$HOME/workspace/full-send/DATA-MAP-2026-11-23.md}"
python3 - "$QUEUE" "$DATAMAP" <<'PYEOF'
import sys
queue_path, datamap_path = sys.argv[1], sys.argv[2]
queue = {}
for line in open(queue_path):
    line = line.rstrip("\n")
    if not line:
        continue
    elig, _du, tree = line.split("\t")
    queue[tree] = int(elig)
verified = set()
for line in open(datamap_path):
    if "VERIFIED" in line and ".tar.gz" in line and line.startswith("|"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells:
            verified.add(cells[0].split(" (")[0])
done = {t: b for t, b in queue.items() if t in verified}
remaining = {t: b for t, b in queue.items() if t not in verified}
print(f"queue_trees={len(queue)}")
print(f"trees_done={len(done)}")
print(f"trees_remaining={len(remaining)}")
print(f"bytes_total={sum(queue.values())}")
print(f"bytes_done={sum(done.values())}")
print(f"bytes_remaining={sum(remaining.values())}")
PYEOF
