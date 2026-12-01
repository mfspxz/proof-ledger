#!/usr/bin/env python3
"""XIMPL-1/XIMPL-2 differential: Rust pl::canon vs Python ports.

For each fixture in fixtures/ximpl-vectors/:
  - Rust:  cargo run --example ximpl_probe  -> canonical bytes or error
  - PyEnv: compute/envelope.py::canonical    -> canonical bytes or error
  - PyChain: compute/integrity.py::_canonical -> canonical bytes or error

Emits a comparison table to stdout and writes a JSON report. Exit 0 always;
divergences are reported, not asserted (the parity report interprets them).
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "fixtures", "ximpl-vectors")
RS = os.path.join(ROOT, "rs")
sys.path.insert(0, "/home/hatch/workspace/compute")

from envelope import canonical as py_envelope_canonical  # noqa: E402
from integrity import _canonical as py_chain_canonical  # noqa: E402

CARGO = os.path.expanduser("~/.cargo/bin/cargo")


def rust_results():
    env = dict(os.environ)
    env["TMPDIR"] = "/home/hatch/workspace/scratch-tmp"
    p = subprocess.run(
        [CARGO, "run", "--quiet", "--example", "ximpl_probe", "--", FIX],
        cwd=RS, capture_output=True, text=True, env=env, timeout=300)
    if p.returncode != 0:
        print("RUST PROBE FAILED:\n" + p.stderr, file=sys.stderr)
        sys.exit(2)
    out = {}
    for line in p.stdout.splitlines():
        r = json.loads(line)
        out[r["name"]] = r
    return out


def py_call(fn, path):
    with open(path, encoding="utf-8") as f:
        obj = json.load(f)
    try:
        return {"ok": True, "canon": fn(obj)}
    except Exception as e:  # noqa: BLE001 - probe records any failure mode
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def main():
    rust = rust_results()
    rows = []
    names = sorted(os.listdir(FIX))
    for name in names:
        if not name.endswith(".json"):
            continue
        path = os.path.join(FIX, name)
        r = rust.get(name, {"ok": False, "error": "missing from rust output"})
        pe = py_call(py_envelope_canonical, path)
        pc = py_call(py_chain_canonical, path)
        rows.append({
            "fixture": name,
            "rust": r,
            "py_envelope": pe,
            "py_chain": pc,
            "env_matches_rust": (r.get("ok") == pe.get("ok")
                                 and r.get("canon") == pe.get("canon")),
            "chain_matches_rust": (r.get("ok") == pc.get("ok")
                                   and r.get("canon") == pc.get("canon")),
        })
    report = {"rows": rows}
    with open(os.path.join(ROOT, "probes", "ximpl-diff-report.json"), "w",
              encoding="utf-8") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    # human table
    print(f"{'fixture':22} {'rust':>8} {'py_env':>8} {'py_chain':>8}  note")
    for row in rows:
        def s(v):
            return "OK " if v.get("ok") else "ERR"
        note = ""
        if not row["env_matches_rust"]:
            note += "ENV-DIVERGE "
        if not row["chain_matches_rust"]:
            note += "CHAIN-DIVERGE"
        print(f"{row['fixture']:22} {s(row['rust']):>8} "
              f"{s(row['py_envelope']):>8} {s(row['py_chain']):>8}  {note}")
    n_env = sum(1 for r in rows if not r["env_matches_rust"])
    n_chain = sum(1 for r in rows if not r["chain_matches_rust"])
    print(f"\n{len(rows)} fixtures: {n_env} env-divergences, "
          f"{n_chain} chain-divergences")


if __name__ == "__main__":
    main()
