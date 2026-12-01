#!/usr/bin/env python3
"""Non-chained parity differential: Python atomic_append_jsonl vs Rust canon.

Closes the wave-37 residual SPEC-GAP-PL-004-territory gap left explicitly
out of scope by pl-chained-parity-decisions: atomic_append_jsonl (the
NON-chained append path) used raw _canonical without the parity boundary,
so floats were not $float-wrapped and out-of-i64-range integers were not
rejected, breaking the Rust<->Python parity story on that path.

Wave-39 (atomic-append-parity) extends the parity boundary to
atomic_append_jsonl: floats encode as {"$float": repr(f)} at the write
boundary (LEDGER-FLOAT-1) and out-of-i64-range integers are rejected
fail-closed (PL-REQ-019/XIMPL-2).

For each case:
  py_old  : integrity._canonical on the raw value (pre-fix behavior).
  py_new  : what the REAL integrity.atomic_append_jsonl writes post-fix,
            exercised against a temp file.
  rust_raw: pl::canon::canonical via a SINGLE ximpl_probe run over all raw
            JSON fixtures.
  rust_on_written: pl::canon::canonical on the actual Python-written line
            (same single probe run — proves post-fix non-chained bytes are
            Rust-verifiable).

Writes atomic-parity-report.json. Exit 0 always; divergences are itemized
with dispositions in the report (the parity decision interprets them).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "probes", "fixtures", "atomic-parity")
RS = os.path.join(ROOT, "rs")
SCRATCH = "/home/hatch/workspace/scratch-tmp"
sys.path.insert(0, "/home/hatch/workspace/compute")

import integrity  # noqa: E402

CARGO = os.path.expanduser("~/.cargo/bin/cargo")
PROBE_BIN = os.path.join(SCRATCH, "cargo-target", "debug", "examples",
                         "ximpl_probe")

# (name, python value, json fixture text or None if not JSON-representable)
CASES = [
    ("float_zero", 0.0, '{"v": 0.0}'),
    ("float_frac", 0.9, '{"v": 0.9}'),
    ("float_neg", -2.25, '{"v": -2.25}'),
    ("float_big", 1e300, '{"v": 1e300}'),
    ("float_nested", {"a": [1.5, {"b": 0.0}]}, '{"v": {"a": [1.5, {"b": 0.0}]}}'),
    ("float_nan", float("nan"), None),   # not JSON-representable raw
    ("float_inf", float("inf"), None),   # not JSON-representable raw
    ("int_i64max", 2**63 - 1, '{"v": 9223372036854775807}'),
    ("int_i64min", -(2**63), '{"v": -9223372036854775808}'),
    ("int_2pow63", 2**63, '{"v": 9223372036854775808}'),
    ("int_u64max", 2**64 - 1, '{"v": 18446744073709551615}'),
    ("int_big", 2**100, '{"v": 1267650600228229401496703205376}'),
    ("int_neg_big", -(2**63) - 1, '{"v": -9223372036854775809}'),
    ("int_small", 42, '{"v": 42}'),
    ("str_simple", "hello", '{"v": "hello"}'),
    ("mixed_float_bigint", {"f": 0.5, "i": 2**63},
     '{"v": {"f": 0.5, "i": 9223372036854775808}}'),
]


def rust_probe_once(fixdir):
    env = dict(os.environ)
    env["TMPDIR"] = SCRATCH
    p = subprocess.run(
        [PROBE_BIN, fixdir],
        capture_output=True, text=True, env=env, timeout=300)
    if p.returncode != 0:
        print("RUST PROBE FAILED:\n" + p.stderr[-3000:], file=sys.stderr)
        sys.exit(2)
    out = {}
    for line in p.stdout.splitlines():
        r = json.loads(line)
        out[r["name"]] = r
    return out


def main():
    os.makedirs(FIX, exist_ok=True)
    py_new_results = {}
    # Python passes (no Rust involved)
    for name, val, fixture in CASES:
        try:
            old_canon = integrity._canonical({"v": val})
            old = {"ok": True, "canon": old_canon}
        except Exception as e:  # noqa: BLE001
            old = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        tmpd = tempfile.mkdtemp(prefix="atomic-parity-", dir=SCRATCH)
        try:
            p = os.path.join(tmpd, "t.jsonl")
            integrity.atomic_append_jsonl(p, {"v": val, "case": name})
            line = open(p, encoding="utf-8").read().splitlines()[0]
            new = {"ok": True,
                   "canon_of_written": integrity._canonical(
                       json.loads(line)),
                   "written": line}
        except Exception as e:  # noqa: BLE001
            new = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        finally:
            shutil.rmtree(tmpd, ignore_errors=True)
        py_new_results[name] = (old, new)
        if fixture is not None:
            with open(os.path.join(FIX, name + ".json"), "w",
                      encoding="utf-8") as f:
                f.write(fixture + "\n")
        if new["ok"]:
            with open(os.path.join(FIX, name + ".written.json"), "w",
                      encoding="utf-8") as f:
                f.write(new["written"] + "\n")

    # Single Rust probe run over raw + written fixtures
    rust = rust_probe_once(FIX)

    rows = []
    for name, _val, fixture in CASES:
        old, new = py_new_results[name]
        rraw = (rust.get(name + ".json") if fixture is not None
                else {"ok": False,
                      "error": "no JSON fixture: NaN/Infinity not representable"})
        rwritten = (rust.get(name + ".written.json") if new["ok"]
                    else {"ok": False, "error": "python refused to write"})
        if new["ok"] and rwritten.get("ok"):
            parity = ("MATCH" if rwritten.get("canon") == new["canon_of_written"]
                      else "DIVERGENT")
        elif (not new["ok"]) and (not rraw.get("ok")):
            parity = "BOTH-REJECT"
        elif (not new["ok"]) and new.get("error", "").startswith("ValueError"):
            parity = "PY-REJECTS-RUST-ACCEPTS?"
        else:
            parity = "DIVERGENT"
        rows.append({
            "case": name,
            "py_old_canon_ok": old["ok"],
            "py_old": old.get("canon", old.get("error")),
            "py_new_ok": new["ok"],
            "py_new_written_canon": (new.get("canon_of_written")
                                     if new["ok"] else new["error"]),
            "rust_raw": rraw,
            "rust_on_written": rwritten,
            "parity": parity,
        })

    report = {"cases": len(rows), "rows": rows,
              "dispositions": {
                  "float_*": "pre-fix Python wrote raw floats; post-fix "
                             "encodes to {\"$float\": repr} at the "
                             "atomic_append_jsonl boundary (LEDGER-FLOAT-1) "
                             "— Rust accepts the encoded form; MATCH on "
                             "written bytes.",
                  "float_nan/inf": "not JSON-representable raw; Python "
                                   "encodes via repr at the boundary "
                                   "({\"$float\": \"nan\"/\"inf\"}) — the "
                                   "written line IS valid JSON and Rust "
                                   "verifies it; MATCH.",
                  "int_2pow63/int_u64max/int_big/int_neg_big": "pre-fix "
                             "Python wrote them raw; post-fix "
                             "atomic_append_jsonl raises ValueError "
                             "fail-closed (PL-REQ-019/XIMPL-2 pin); Rust "
                             "rejects — BOTH-REJECT.",
                  "int_i64max/int_i64min/int_small/str_simple": "in-contract "
                             "values; both accept, byte-identical canon.",
                  "mixed_float_bigint": "float encodes, big int rejects — "
                             "the int pin fires first (fail-closed).",
              }}
    out_path = os.path.join(ROOT, "probes", "atomic-parity-report.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    print(f"{'case':20} {'py_old':>8} {'py_new':>8} {'rust_raw':>8} "
          f"{'rust_written':>12}  parity")
    for r in rows:
        print(f"{r['case']:20} {str(r['py_old_canon_ok']):>8} "
              f"{str(r['py_new_ok']):>8} "
              f"{str(r['rust_raw'].get('ok')):>8} "
              f"{str(r['rust_on_written'].get('ok')):>12}  {r['parity']}")
    print("wrote", out_path)


if __name__ == "__main__":
    main()
