#!/bin/bash
# backup_tree.sh <slug> <abspath> [extra tar excludes...]
# Tar (excl target/node_modules + extras) -> gzip -1 -> sha256 -> split 90MiB ->
# upload each part to Drive folder -> verify all parts by folder listing -> delete staging.
# Target roles (BKX-105): the R2-role decision table in DATA-MAP-2026-11-23.md
# ("BKX-103..111 notes (2026-11-25, queue-accel w45-46)" section) assigns every tree
# class a primary + secondary target; this driver is the Drive-primary leg for
# queue trees and DB snapshots, R2 (rclone-cold.sh) is their secondary.
set -u
SLUG="$1"; SRC="$2"; shift 2
FOLDER=1I8HfQhF9piDl3fS0ZRqzV-EiAMnsoG4f
STAGE=~/workspace/full-send/.tmp/data-backup
mkdir -p "$STAGE"
LOG="$STAGE/$SLUG.log"
# one-tree-at-a-time invariant (BKX-117): single-instance flock, auto-released on exit/kill
exec 9>"$STAGE/.backup_tree.lock"
if ! flock -n 9; then echo "LOCKED: another backup_tree.sh instance is running (lock $STAGE/.backup_tree.lock)" | tee -a "$LOG"; exit 6; fi
echo "lock acquired pid=$$ $(date -u +%FT%TZ)" >> "$LOG"
NAME="data-$SLUG.tar.gz"
echo "=== $SLUG start $(date -u +%FT%TZ) src=$SRC" >> "$LOG"
FREE_BEFORE=$(df -B1 /home/hatch | tail -1 | awk '{print $4}')
AVAIL_MB=$(free -m | awk '/^Mem:/{print $7}')
echo "free_before=$FREE_BEFORE ram_avail_mb=$AVAIL_MB" >> "$LOG"
if [ "$FREE_BEFORE" -lt 21474836480 ]; then echo "ABORT disk guard: free < 20G" >> "$LOG"; echo "ABORT-DISK"; exit 2; fi
if [ "$AVAIL_MB" -lt 800 ]; then echo "ABORT ram gate" >> "$LOG"; echo "ABORT-RAM"; exit 2; fi
# BKX-107 resume: if a previous interrupted run left staging parts + sha, reuse them
# verbatim (re-tarring would change the gzip header and invalidate already-uploaded
# parts). Resume state = $SLUG.part-* + $SLUG.sha + UPLOAD-OK lines in $LOG.
RESUME=0
if ls "$STAGE/$SLUG".part-* >/dev/null 2>&1 && [ -s "$STAGE/$SLUG.sha" ]; then
  RESUME=1
  TAR_RC=0
  echo "RESUME staging found: reusing existing parts + sha (no re-tar)" >> "$LOG"
else
  rm -f "$STAGE/$SLUG".part-*
  PARENT=$(dirname "$SRC"); BASE=$(basename "$SRC")
  tar --exclude='target' --exclude='node_modules' "$@" -cf - -C "$PARENT" "$BASE" 2>>"$LOG" \
    | gzip -1 \
    | tee >(sha256sum | awk '{print $1}' > "$STAGE/$SLUG.sha") \
    | split -b 94371840 -d -a 3 - "$STAGE/$SLUG.part-"
  TAR_RC=${PIPESTATUS[0]}
  sleep 1
fi
SHA=$(cat "$STAGE/$SLUG.sha" 2>/dev/null)
PARTS=$(ls "$STAGE/$SLUG".part-* 2>/dev/null)
NPARTS=$(echo "$PARTS" | grep -c .)
TOTAL=$(du -s -B1 "$STAGE" | cut -f1)
echo "tar_rc=$TAR_RC sha=$SHA parts=$NPARTS" >> "$LOG"
if [ "$TAR_RC" -ne 0 ] || [ "$NPARTS" -eq 0 ]; then echo "TAR-FAILED rc=$TAR_RC" >> "$LOG"; echo "TAR-FAILED"; exit 3; fi
# upload parts sequentially, per-part retry with exponential backoff (BKX-109).
# A part counts as uploaded ONLY on a zero exit from the upload command (the
# as-found loop counted every attempt as OK — defect fixed here). On resume,
# parts with an UPLOAD-OK line in $LOG are skipped and the count continues
# from the recorded position (BKX-107).
# Test hook: BACKUP_UPLOAD_CMD overrides the upload command (invoked as
# "$BACKUP_UPLOAD_CMD <partfile> <folder> <dname>"); default is the Drive CLI.
# Knobs: BACKUP_UPLOAD_RETRIES (default 3), BACKUP_RETRY_BACKOFF_S (default 5, doubling).
MAX_RETRIES="${BACKUP_UPLOAD_RETRIES:-3}"
BACKOFF_S="${BACKUP_RETRY_BACKOFF_S:-5}"
UPLOAD_CMD="${BACKUP_UPLOAD_CMD:-/opt/hatch/bin/hatch_gws_cli}"
UPLOADED_OK=0
SKIPPED_OK=0
for p in $PARTS; do
  pn=$(basename "$p")
  dname="$NAME.part-${pn##*part-}"
  if grep -q "^UPLOAD-OK $dname " "$LOG"; then
    echo "resume-skip $dname (UPLOAD-OK already in log)" >> "$LOG"
    SKIPPED_OK=$((SKIPPED_OK+1)); UPLOADED_OK=$((UPLOADED_OK+1)); continue
  fi
  attempt=0; delay="$BACKOFF_S"; ok=0
  while [ "$attempt" -le "$MAX_RETRIES" ]; do
    if [ -n "${BACKUP_UPLOAD_CMD:-}" ]; then
      out=$("$UPLOAD_CMD" "$p" "$FOLDER" "$dname" 2>&1); urc=$?
    else
      out=$("$UPLOAD_CMD" drive +upload "$p" --parent "$FOLDER" --name "$dname" 2>&1); urc=$?
    fi
    if [ "$urc" -eq 0 ]; then ok=1; break; fi
    echo "retry $dname attempt=$attempt rc=$urc -> $out" >> "$LOG"
    attempt=$((attempt+1))
    if [ "$attempt" -le "$MAX_RETRIES" ]; then sleep "$delay"; delay=$((delay*2)); fi
  done
  if [ "$ok" -ne 1 ]; then
    echo "PART-FAILED $dname retries=$MAX_RETRIES (staging kept for resume)" >> "$LOG"
    echo "PART-FAILED $dname"; exit 5
  fi
  echo "UPLOAD-OK $dname retries=$attempt" >> "$LOG"
  echo "upload $dname -> $out" >> "$LOG"
  UPLOADED_OK=$((UPLOADED_OK+1))
done
echo "upload summary: ok=$UPLOADED_OK resume_skipped=$SKIPPED_OK parts=$NPARTS" >> "$LOG"
# verify by listing
/opt/hatch/bin/hatch_gws_cli drive files list --params "{\"q\":\"'$FOLDER' in parents and trashed=false\",\"pageSize\":1000,\"fields\":\"files(id,name,size)\"}" > "$STAGE/$SLUG.listing.json" 2>>"$LOG"
python3 - "$SLUG" "$NAME" "$STAGE" <<'PYEOF' >> "$LOG"
import json, os, sys
slug, name, stage = sys.argv[1], sys.argv[2], sys.argv[3]
listing = json.load(open(f"{stage}/{slug}.listing.json"))
files = {f["name"]: f for f in listing.get("files", [])}
ok, bad = [], []
for pn in sorted(os.listdir(stage)):
    if pn.startswith(slug + ".part-"):
        dname = f"{name}.part-{pn.split('part-')[1]}"
        local = os.path.getsize(os.path.join(stage, pn))
        f = files.get(dname)
        if f and int(f.get("size", -1)) == local:
            ok.append((dname, f["id"], local))
        else:
            bad.append((dname, local, f.get("size") if f else None))
print(f"VERIFY ok={len(ok)} bad={len(bad)}")
for dname, fid, sz in ok:
    print(f"PART {dname} id={fid} size={sz}")
for dname, local, remote in bad:
    print(f"BAD {dname} local={local} remote={remote}")
with open(f"{stage}/{slug}.verify", "w") as fh:
    fh.write(f"ok={len(ok)} bad={len(bad)}\n")
    for dname, fid, sz in ok:
        fh.write(f"{dname}\t{fid}\t{sz}\n")
sys.exit(0 if not bad else 4)
PYEOF
VRC=$?
FREE_AFTER=$(df -B1 /home/hatch | tail -1 | awk '{print $4}')
echo "verify_rc=$VRC free_after=$FREE_AFTER" >> "$LOG"
if [ "$VRC" -eq 0 ]; then
  rm -f "$STAGE/$SLUG".part-*
  echo "VERIFIED $SLUG sha=$SHA parts=$NPARTS free_before=$FREE_BEFORE free_after=$FREE_AFTER"
else
  echo "PARTIAL $SLUG sha=$SHA verify_rc=$VRC (staging kept)" >> "$LOG"
  echo "PARTIAL $SLUG verify_rc=$VRC"
fi
