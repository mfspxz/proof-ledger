#!/usr/bin/env python3
"""Tests for the RFC 6902 operational state projection."""
import json
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import projection as P

REAL_LEDGER = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "ledger.jsonl")
NOW = "2026-10-08T22:00:00Z"


def synth_ledger(path):
    recs = [
        {"kind": "claim", "id": "c1", "subject": "s", "text": "t",
         "actor": "a", "observed_at": NOW, "hash": "h1"},
        {"kind": "assertion", "claim_id": "c1", "state": "implemented",
         "evidence": "e1", "observed_at": NOW, "hash": "h2"},
        {"kind": "assertion", "claim_id": "c1", "state": "deployed",
         "evidence": "e2", "target": "tgt1", "observed_at": NOW, "hash": "h3"},
        {"kind": "verification", "claim_id": "c1", "result": "pass",
         "exit_code": 0, "duration_ms": 5, "observed_at": NOW, "hash": "h4"},
        # orphan assertion: no preceding claim -> stub
        {"kind": "assertion", "claim_id": "ghost", "state": "proven",
         "evidence": "eg", "observed_at": NOW, "hash": "h5"},
    ]
    with open(path, "w") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    return recs


class TestDerivation(unittest.TestCase):
    def test_replay_deterministic(self):
        recs = P.read_ledger(REAL_LEDGER)
        d1, _ = P.replay(recs, now=NOW)
        d2, _ = P.replay(recs, now=NOW)
        self.assertEqual(d1, d2)

    def test_patch_ops_are_valid_rfc6902(self):
        recs = P.read_ledger(REAL_LEDGER)
        _, log = P.replay(recs, now=NOW)
        self.assertEqual(len(log), len(recs))
        for ops in log:
            for op in ops:
                self.assertIn(op["op"], {"add", "replace"})
                self.assertTrue(op["path"].startswith("/"))
                if op["op"] == "add":
                    self.assertIn("value", op)

    def test_claim_lifecycle(self):
        d = tempfile.mkdtemp()
        try:
            lp = os.path.join(d, "ledger.jsonl")
            synth_ledger(lp)
            doc, _ = P.replay(P.read_ledger(lp), now=NOW)
            c1 = doc["claims"]["c1"]
            self.assertEqual(c1["state"], "deployed")
            self.assertEqual(c1["assertions"], 2)
            self.assertEqual(c1["verifications"], 1)
            self.assertEqual(c1["last_evidence"], "e2")
            self.assertEqual(c1["last_verification"]["result"], "pass")
            self.assertEqual(c1["probe_targets"], ["tgt1"])
            self.assertEqual(doc["_meta"]["ledger_hash"], "h5")
            self.assertEqual(doc["_meta"]["ledger_records"], 5)
        finally:
            shutil.rmtree(d)

    def test_stub_for_orphan_assertion(self):
        d = tempfile.mkdtemp()
        try:
            lp = os.path.join(d, "ledger.jsonl")
            synth_ledger(lp)
            doc, log = P.replay(P.read_ledger(lp), now=NOW)
            ghost = doc["claims"]["ghost"]
            self.assertTrue(ghost["stub"])
            self.assertEqual(ghost["state"], "proven")
            self.assertEqual(ghost["assertions"], 1)
            # the orphan's ops start with an add of the stub
            self.assertEqual(log[4][0]["op"], "add")
        finally:
            shutil.rmtree(d)

    def test_late_claim_preserves_stub_evidence(self):
        # Orphan assertion creates a stub; the real claim arriving later
        # must merge, not clobber the accumulated evidence.
        d = tempfile.mkdtemp()
        try:
            lp = os.path.join(d, "ledger.jsonl")
            recs = [
                {"kind": "assertion", "claim_id": "late", "state": "proven",
                 "evidence": "e1", "observed_at": NOW, "hash": "h1"},
                {"kind": "claim", "id": "late", "subject": "s", "text": "t",
                 "actor": "a", "observed_at": NOW, "hash": "h2"},
            ]
            with open(lp, "w") as f:
                for r in recs:
                    f.write(json.dumps(r) + "\n")
            doc, log = P.replay(P.read_ledger(lp), now=NOW)
            v = doc["claims"]["late"]
            self.assertFalse(v["stub"])
            self.assertEqual(v["assertions"], 1)
            self.assertEqual(v["last_evidence"], "e1")
            self.assertEqual(v["state"], "claimed")
            # the late claim merged via replace, not a blind add
            self.assertEqual(log[1][0]["op"], "replace")
            self.assertEqual(doc["_meta"]["errors"], [])
        finally:
            shutil.rmtree(d)

    def test_malformed_record_isolated(self):
        # A record missing its id must not kill the whole replay.
        d = tempfile.mkdtemp()
        try:
            lp = os.path.join(d, "ledger.jsonl")
            recs = [
                {"kind": "claim", "subject": "no-id", "hash": "h0"},
                {"kind": "claim", "id": "c1", "subject": "s",
                 "observed_at": NOW, "hash": "h1"},
            ]
            with open(lp, "w") as f:
                for r in recs:
                    f.write(json.dumps(r) + "\n")
            doc, log = P.replay(P.read_ledger(lp), now=NOW)
            self.assertIn("c1", doc["claims"])
            self.assertEqual(len(log), 2)
            self.assertEqual(log[0], [])
            errs = doc["_meta"]["errors"]
            self.assertEqual(len(errs), 1)
            self.assertEqual(errs[0]["record"], 0)
            self.assertIn("KeyError", errs[0]["error"])
        finally:
            shutil.rmtree(d)

    def test_pointer_escaping(self):
        d = tempfile.mkdtemp()
        try:
            lp = os.path.join(d, "ledger.jsonl")
            with open(lp, "w") as f:
                f.write(json.dumps({"kind": "claim", "id": "a/b~c",
                                    "observed_at": NOW, "hash": "h1"}) + "\n")
            doc, log = P.replay(P.read_ledger(lp), now=NOW)
            self.assertIn("a/b~c", doc["claims"])
            self.assertEqual(log[0][0]["path"], "/claims/a~1b~0c")
        finally:
            shutil.rmtree(d)

    def test_real_ledger_shape(self):
        records = P.read_ledger(REAL_LEDGER)
        doc, _ = P.replay(records, now=NOW)
        # The ledger is live (lanes append claims); derive the expected
        # claim count from the ledger itself, not a hardcoded number.
        # Assertions/verifications may reference not-yet-claimed ids, which
        # replay as stubs, so count the union of claim ids and references.
        expected = {r["id"] for r in records if r.get("kind") == "claim"}
        expected |= {r["claim_id"] for r in records if r.get("claim_id")}
        self.assertEqual(len(doc["claims"]), len(expected))
        states = {c["state"] for c in doc["claims"].values()}
        self.assertTrue(states <= {"claimed", "implemented", "deployed", "proven"})
        # every claim view is complete
        for cid, v in doc["claims"].items():
            self.assertEqual(v["id"], cid)
            for k in ("state", "assertions", "verifications", "last_observed_at"):
                self.assertIn(k, v)


class TestStaleness(unittest.TestCase):
    def test_check_current_stale_missing(self):
        d = tempfile.mkdtemp()
        try:
            lp = os.path.join(d, "ledger.jsonl")
            op = os.path.join(d, "projection.json")
            synth_ledger(lp)
            P.build(lp, op, now=NOW)
            r = P.check(lp, op)
            self.assertEqual(r["status"], "current")
            # append a record -> stale
            with open(lp, "a") as f:
                f.write(json.dumps({"kind": "claim", "id": "c2",
                                    "observed_at": NOW, "hash": "h6"}) + "\n")
            r = P.check(lp, op)
            self.assertEqual(r["status"], "stale")
            self.assertEqual(r["ledger_hash"], "h6")
            self.assertEqual(r["projection_hash"], "h5")
            self.assertEqual(r["ledger_records"], 6)
            self.assertEqual(r["projection_records"], 5)
            # rebuild -> current again
            P.build(lp, op, now=NOW)
            self.assertEqual(P.check(lp, op)["status"], "current")
            # missing file
            os.unlink(op)
            self.assertEqual(P.check(lp, op)["status"], "missing")
        finally:
            shutil.rmtree(d)

    def test_cli_check_exit_codes(self):
        d = tempfile.mkdtemp()
        try:
            lp = os.path.join(d, "ledger.jsonl")
            op = os.path.join(d, "projection.json")
            synth_ledger(lp)
            proj = os.path.abspath("projection.py")
            here = os.path.dirname(os.path.abspath(__file__))
            run = lambda *a: subprocess.run(
                [sys.executable, os.path.join(here, "projection.py")] + list(a),
                capture_output=True, text=True)
            r = run("check", "--ledger", lp, "--out", op)
            self.assertEqual(r.returncode, 3)  # missing
            r = run("build", "--ledger", lp, "--out", op)
            self.assertEqual(r.returncode, 0)
            r = run("check", "--ledger", lp, "--out", op)
            self.assertEqual(r.returncode, 0)  # current
            with open(lp, "a") as f:
                f.write(json.dumps({"kind": "claim", "id": "c9",
                                    "hash": "hx"}) + "\n")
            r = run("check", "--ledger", lp, "--out", op)
            self.assertEqual(r.returncode, 3)  # stale (matches Rust oracle)
        finally:
            shutil.rmtree(d)


# ------------------------------------------------- concurrency: no torn reads
def _writer(args):
    ledger_path, out_path, n, wid = args
    for i in range(n):
        P.build(ledger_path, out_path, now=f"writer-{wid}-build-{i}")
    return ("writer-done", wid)


def _reader(args):
    ledger_path, out_path, n, tip_hash, n_claims = args
    bad = 0
    seen = set()
    for _ in range(n):
        try:
            with open(out_path, "r") as f:
                doc = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            # FileNotFoundError: no build completed yet; JSONDecodeError: TORN
            bad += 1
            continue
        try:
            assert doc["schema"] == 1
            assert doc["_meta"]["ledger_hash"] == tip_hash
            assert len(doc["claims"]) == n_claims
            seen.add(doc["_meta"]["built_at"])
        except (KeyError, AssertionError):
            bad += 1  # torn or inconsistent doc
    return ("reader-done", bad, len(seen))


class TestConcurrency(unittest.TestCase):
    def test_no_torn_reads(self):
        d = tempfile.mkdtemp()
        try:
            lp = os.path.join(d, "ledger.jsonl")
            op = os.path.join(d, "projection.json")
            shutil.copy(REAL_LEDGER, lp)
            tip_hash, _ = P.ledger_tip(lp)
            # seed one complete build so readers never race a missing file:
            # from here on, every read must see a complete document.
            P.build(lp, op, now="seed-build")
            # The ledger is live (lanes append claims); derive the expected
            # claim count from the seed build, not a hardcoded number.
            n_claims = len(P.read_projection(op)["claims"])
            n_writers, n_readers = 4, 4
            builds_each, reads_each = 30, 150
            with mp.get_context("fork").Pool(n_writers + n_readers) as pool:
                w = pool.map_async(_writer,
                                   [(lp, op, builds_each, i)
                                    for i in range(n_writers)])
                r = pool.map_async(_reader,
                                   [(lp, op, reads_each, tip_hash, n_claims)
                                    for _ in range(n_readers)])
                wres = w.get(timeout=300)
                rres = r.get(timeout=300)
            self.assertEqual(len(wres), n_writers)
            total_bad = sum(bad for _, bad, _ in rres)
            total_seen = sum(seen for _, _, seen in rres)
            # zero torn/inconsistent reads: atomic rename means a reader
            # only ever opens a complete document.
            self.assertEqual(total_bad, 0,
                             f"{total_bad} torn/inconsistent reads observed")
            self.assertGreater(total_seen, 0)
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main(verbosity=2)
