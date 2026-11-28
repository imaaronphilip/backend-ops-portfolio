import csv
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from app import SampleStore, DomainError

class SampleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)
        self.store=SampleStore(self.path/"test.db")
        self.store.collect("S","Research sample",2,8,"2026-11-20T09:00:00Z","collector","Field")
    def tearDown(self): self.store.close(); self.tmp.cleanup()
    def receive(self): return self.store.handoff("H1","S","received","tech","Lab","2026-11-20T09:30:00Z")
    def test_state_derived_from_handoffs(self):
        self.receive(); self.store.handoff("H2","S","processed","tech","Lab","2026-11-20T10:00:00Z")
        self.assertEqual(self.store.trace("S")["state"],"processed")
        self.assertEqual(len(self.store.trace("S")["events"]),3)
    def test_skipped_handoff_rejected(self):
        with self.assertRaises(DomainError): self.store.handoff("H1","S","processed","tech","Lab","2026-11-20T10:00:00Z")
        self.assertEqual(len(self.store.trace("S")["events"]),1)
    def test_exact_event_retry_is_safe_after_later_events(self):
        self.receive(); self.store.handoff("H2","S","processed","tech","Lab","2026-11-20T10:00:00Z")
        self.assertEqual(self.receive(),"duplicate")
        self.assertEqual(len(self.store.trace("S")["events"]),3)
    def test_event_conflict_rejected(self):
        self.receive()
        with self.assertRaises(DomainError): self.store.handoff("H1","S","received","other","Lab","2026-11-20T09:30:00Z")
    def test_duplicate_collection_is_atomic(self):
        with self.assertRaises(sqlite3.IntegrityError): self.store.collect("S","other",2,8,"2026-11-20T09:00:00Z","c","f")
        self.assertEqual(len(self.store.trace("S")["events"]),1)
    def test_handoff_cannot_go_back_in_time(self):
        with self.assertRaises(DomainError): self.store.handoff("H1","S","received","tech","Lab","2026-11-20T08:00:00Z")
    def test_reading_cannot_precede_collection(self):
        with self.assertRaises(DomainError): self.store.reading("R","S","2026-11-20T08:00:00Z",4)
    def test_unknown_sample_rejected(self):
        with self.assertRaises(DomainError): self.store.reading("R","missing","2026-11-20T09:00:00Z",4)
    def test_reading_idempotency_and_conflict(self):
        self.store.reading("R","S","2026-11-20T09:00:00Z",4)
        self.assertEqual(self.store.reading("R","S","2026-11-20T14:30:00+05:30",4),"duplicate")
        with self.assertRaises(DomainError): self.store.reading("R","S","2026-11-20T09:00:00Z",5)
    def test_nonfinite_reading_rejected(self):
        for value in ("NaN","inf","bad"):
            with self.subTest(value=value),self.assertRaises(DomainError): self.store.reading("R","S","2026-11-20T09:00:00Z",value)
    def test_missing_data_is_not_a_pass(self):
        self.assertEqual(self.store.trace("S")["review_status"],"no_readings")
    def test_range_boundaries_and_out_of_order_import(self):
        self.store.reading("R2","S","2026-11-20T09:20:00Z",8)
        self.store.reading("R1","S","2026-11-20T09:10:00Z",2)
        trace=self.store.trace("S")
        self.assertEqual(trace["review_status"],"within_configured_range")
        self.assertEqual([r["reading_id"] for r in trace["readings"]],["R1","R2"])
    def test_excursions_count_observations_without_join_inflation(self):
        self.receive(); self.store.handoff("H2","S","processed","t","Lab","2026-11-20T10:00:00Z")
        self.store.reading("R1","S","2026-11-20T09:10:00Z",9)
        self.store.reading("R2","S","2026-11-20T09:20:00Z",4)
        trace=self.store.trace("S")
        self.assertEqual(trace["excursion_observations"],1)
        self.assertEqual(len(trace["readings"]),2)
    def test_immutability(self):
        with self.assertRaises(sqlite3.IntegrityError): self.store.db.execute("DELETE FROM handoffs")
        with self.assertRaises(sqlite3.IntegrityError): self.store.db.execute("UPDATE samples SET upper_c=100")
    def test_import_keeps_good_rows_and_reports_errors(self):
        path=self.path/"readings.csv"
        with path.open("w",newline="") as f:
            w=csv.writer(f); w.writerow(["reading_id","sample_id","recorded_at","temperature_c"])
            w.writerows([("R1","S","2026-11-20T09:10:00Z",4),("R2","missing","2026-11-20T09:20:00Z",4),("R1","S","2026-11-20T09:10:00Z",4)])
        r=self.store.import_readings(path)
        self.assertEqual((r["inserted"],r["duplicate"],r["rejected"]),(1,1,1))
    def test_report_escapes_actor(self):
        self.store.handoff("H1","S","received","<script>alert(1)</script>","Lab","2026-11-20T09:30:00Z")
        self.store.report(self.path/"report")
        self.assertNotIn("<script>",(self.path/"report/dashboard.html").read_text())
    def test_cli_trace(self):
        r=subprocess.run([sys.executable,"app.py","--db",str(self.path/"test.db"),"trace","S"],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr); self.assertIn('"state": "collected"',r.stdout)

if __name__ == "__main__": unittest.main()
