#!/bin/bash
# BKX-113 split-invariant test for backup_tree.sh
# Proves: any file over 100 MB is split before upload. A synthetic 250 MiB file
# stages as exactly 3 parts (94,371,840 + 94,371,840 + remainder) and no
# single-part (whole-archive) upload is ever attempted.
# Method: run a copy of backup_tree.sh differing ONLY in STAGE (scratch dir)
# and the Drive CLI path (a recording stub). df is the real df; `free` is
# stubbed via PATH so the RAM gate is deterministic (the split invariant does
# not depend on it). No real Drive access.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d "$HOME/workspace/.bkx113-test.XXXXXX")  # never /tmp: 512 MB tmpfs, the 250 MiB fixture + parts do not fit
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/stage" "$WORK/drivestate" "$WORK/stubbin" "$WORK/tree"
cat > "$WORK/stubbin/hatch_gws_cli" <<'STUB'
#!/bin/bash
STATE="${STUB_DRIVE_STATE:?}"
mkdir -p "$STATE"
if [ "$1" = "drive" ] && [ "$2" = "+upload" ]; then
  file="$3"; name=""; shift 3
  while [ $# -gt 0 ]; do if [ "$1" = "--name" ]; then name="$2"; fi; shift; done
  sz=$(stat -c%s "$file")
  printf '%s\t%s\n' "$name" "$sz" >> "$STATE/uploads.tsv"
  echo "{\"id\":\"stub-$name\",\"name\":\"$name\",\"size\":\"$sz\"}"
  exit 0
fi
if [ "$1" = "drive" ] && [ "$2" = "files" ]; then
  python3 - "$STATE/uploads.tsv" <<'PYEOF'
import sys, json
files=[]
try:
    for line in open(sys.argv[1]):
        if line.strip():
            n,s=line.rstrip("\n").split("\t")
            files.append({"id":"stub-"+n,"name":n,"size":s})
except FileNotFoundError: pass
print(json.dumps({"files":files}))
PYEOF
  exit 0
fi
echo "stub: unhandled $*" >&2; exit 9
STUB
printf '#!/bin/bash\necho "Mem:           16384        2048        6144         128        8192        8192"\n' > "$WORK/stubbin/free"
chmod +x "$WORK/stubbin/hatch_gws_cli" "$WORK/stubbin/free"
sed -e "s|^STAGE=.*|STAGE=$WORK/stage|" -e "s|/opt/hatch/bin/hatch_gws_cli|$WORK/stubbin/hatch_gws_cli|g" "$HERE/backup_tree.sh" > "$WORK/backup_tree.sh"
# synthetic 250 MiB incompressible file (250 * 2^20 = 262,144,000 B)
dd if=/dev/urandom of="$WORK/tree/big.bin" bs=1M count=250 status=none
export STUB_DRIVE_STATE="$WORK/drivestate"
OUT=$(PATH="$WORK/stubbin:$PATH" bash "$WORK/backup_tree.sh" split-test "$WORK/tree" 2>&1)
echo "$OUT"
echo "$OUT" | grep -q "^VERIFIED split-test" || { echo "FAIL: driver did not reach VERIFIED"; exit 1; }
python3 - "$WORK/drivestate/uploads.tsv" <<'PYEOF'
import sys
ups=[l.rstrip("\n").split("\t") for l in open(sys.argv[1]) if l.strip()]
names=[u[0] for u in ups]; sizes=[int(u[1]) for u in ups]
assert len(ups)==3, f"expected 3 part uploads, got {len(ups)}: {ups}"
assert sizes[0]==94371840 and sizes[1]==94371840, f"first two parts must be 94,371,840 B: {sizes}"
assert 0 < sizes[2] < 94371840, f"remainder part out of range: {sizes}"
assert all(".part-" in n for n in names), f"single-part upload attempted: {names}"
assert all(s<=94371840 for s in sizes), f"oversize part upload: {sizes}"
print(f"SPLIT-INVARIANT PASS: 3 parts {sizes} total={sum(sizes)}; no single-part upload attempted")
PYEOF
