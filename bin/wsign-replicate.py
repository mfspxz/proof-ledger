#!/usr/bin/env python3
"""wsign replication: Ed25519-sign files exactly as `pl wsign op=sign` does,
but print the outputs instead of writing them — so the .sig files and the
manifest append can go through the muse.write path when the exec-shell write
path is blocked by the overlay upper (EPERM).

Exact replication of ~/workspace/proof-ledger/rs/src/wsign.rs sign_file():
  key   = hex-decode(trim(WSIG_KEY)) -> 32-byte Ed25519 seed
  key_id = sha256(pubkey_bytes)[:8] hex  (must equal d452a6b7bdefd1ac)
  sig   = Ed25519(private, file_bytes)   (raw bytes, NOT the digest)
  sha256 = hex(SHA256(file_bytes))
  .sig line:  wsig1:<key_id>:<sig_hex>\n
  manifest:   {"v":"wsig1","ts":<UTC ISO s>,"key_id":...,"artifact":<path>,
               "sha256":...,"sig":...,"desc":...}\n  (compact, this key order)

Usage: python3 wsign-replicate.py <file> <desc> [<file> <desc> ...]
Prints per file: FILE / KEY_ID / SHA256 / SIG / MANIFEST lines.
Writes NOTHING by default. The private key is read in-process and never printed.

Guarded append mode (F-6 writer guard, 2026-11-20):
  python3 wsign-replicate.py --append [--manifest PATH] <file> <desc> [...]
Appends each record to the manifest with the F-6 guard: (a) if the file
does not end with \\n, append \\n FIRST as its own fsync'd write; (b) write
record + \\n in a SINGLE write() with fsync; (c) verify by read-back
(re-read the last line, confirm it parses and equals the record).
Default manifest: ~/workspace/proof-ledger/signatures/manifest.jsonl.
"""
import os, sys, json, hashlib
from datetime import datetime, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

KEY_PATH = "/home/hatch/workspace/keys/WSIG_KEY"
EXPECTED_KEY_ID = "d452a6b7bdefd1ac"
DEFAULT_MANIFEST = "/home/hatch/workspace/proof-ledger/signatures/manifest.jsonl"

def guarded_append(manifest_path, rec):
    """Append one manifest record with the F-6 writer guard. Returns None on
    success; raises on any verification failure."""
    line = (json.dumps(rec, separators=(",", ":")) + "\n").encode()
    with open(manifest_path, "a+b") as f:
        # (a) newline guard: if the file does not end with \n, append one
        # FIRST as its own verified write.
        f.seek(0, os.SEEK_END)
        size = f.tell()
        if size > 0:
            f.seek(size - 1)
            last = f.read(1)
            if last != b"\n":
                f.seek(0, os.SEEK_END)
                f.write(b"\n")
                f.flush()
                os.fsync(f.fileno())
        # (b) record + \n in a SINGLE write() with fsync.
        f.seek(0, os.SEEK_END)
        n = f.write(line)
        if n != len(line):
            raise RuntimeError(f"short write: {n} of {len(line)} bytes")
        f.flush()
        os.fsync(f.fileno())
        # (c) read-back verify: re-read the last line, confirm it parses
        # and equals the record just written.
        f.seek(0, os.SEEK_END)
        end = f.tell()
        f.seek(max(0, end - len(line) - 1))
        tail = f.read()
        last_line = tail.rsplit(b"\n", 2)[-2] if tail.endswith(b"\n") else tail
        got = json.loads(last_line.decode())
        if got != rec:
            raise RuntimeError("read-back mismatch: last line != record written")

def main():
    argv = sys.argv[1:]
    append = False
    manifest_path = DEFAULT_MANIFEST
    args = []
    i = 0
    while i < len(argv):
        if argv[i] == "--append":
            append = True
            i += 1
        elif argv[i] == "--manifest":
            if i + 1 >= len(argv):
                print("error: --manifest needs a path", file=sys.stderr)
                return 2
            manifest_path = argv[i + 1]
            i += 2
        else:
            args.append(argv[i])
            i += 1
    if len(args) % 2 != 0 or not args:
        print("usage: wsign-replicate.py [--append] [--manifest PATH] <file> <desc> [<file> <desc> ...]", file=sys.stderr)
        return 2
    seed = bytes.fromhex(open(KEY_PATH).read().strip())
    assert len(seed) == 32, "key is not a 32-byte seed"
    sk = Ed25519PrivateKey.from_private_bytes(seed)
    vk_bytes = sk.public_key().public_bytes_raw()
    key_id = hashlib.sha256(vk_bytes).digest()[:8].hex()
    if key_id != EXPECTED_KEY_ID:
        print(f"FATAL: derived key_id {key_id} != expected {EXPECTED_KEY_ID}", file=sys.stderr)
        return 3
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for i in range(0, len(args), 2):
        path, desc = args[i], args[i+1]
        data = open(path, "rb").read()
        digest = hashlib.sha256(data).hexdigest()
        sig_hex = sk.sign(data).hex()
        rec = {"v": "wsig1", "ts": ts, "key_id": key_id, "artifact": path,
               "sha256": digest, "sig": sig_hex, "desc": desc}
        print(f"FILE: {path}")
        print(f"KEY_ID: {key_id}")
        print(f"SHA256: {digest}")
        print(f"SIG: wsig1:{key_id}:{sig_hex}")
        print(f"MANIFEST: {json.dumps(rec, separators=(',', ':'))}")
        if append:
            guarded_append(manifest_path, rec)
            print(f"APPENDED: {manifest_path}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
