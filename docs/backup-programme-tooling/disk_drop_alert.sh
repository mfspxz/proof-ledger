#!/bin/bash
# BKX-118 disk-watch alert: single-day free-space drop over 10 GB.
# Usage: disk_drop_alert.sh <series-file>
# Series file format (one snapshot per line): YYYY-MM-DD <free_bytes>
# Rule (disk-watch procedure, DATA-MAP-2026-11-23.md): if free space drops by
# more than 10 GiB (10,737,418,240 B) between consecutive daily snapshots,
# emit an ALERT line per breach and exit 1; the alert is ledgered by the caller.
# Exit 0 = no breach. Exit 2 = usage/input error.
set -u
[ $# -eq 1 ] && [ -f "$1" ] || { echo "usage: $0 <series-file>" >&2; exit 2; }
THRESHOLD=10737418240
prev_date=""; prev_free=""; alerts=0
while read -r date free; do
  case "$date" in \#*|"") continue;; esac
  if [ -n "$prev_free" ]; then
    drop=$((prev_free - free))
    if [ "$drop" -gt "$THRESHOLD" ]; then
      echo "ALERT free-space drop ${prev_date} -> ${date}: ${drop} B (${prev_free} -> ${free}) exceeds 10 GiB threshold ${THRESHOLD} B"
      alerts=$((alerts+1))
    fi
  fi
  prev_date="$date"; prev_free="$free"
done < "$1"
[ "$alerts" -gt 0 ] && exit 1
echo "OK no single-day free-space drop over 10 GiB in series"
exit 0
