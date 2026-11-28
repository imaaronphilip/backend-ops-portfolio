from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from app import Ledger, DomainError

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "test.db"
        self.store = Ledger(self.path)
        self.store.add_site("S", "Kitchen")
        self.store.add_equipment("E", "Camera")
    def tearDown(self):
        self.store.close(); self.tmp.cleanup()
    def reserve(self, key="D", start="2026-11-20T09:00:00Z", end="2026-11-20T11:00:00Z"):
        self.store.reserve(key,"S","E","operator",start,end,"coordinator")
    def test_overlap_is_atomic(self):
        self.reserve()
        with self.assertRaises(sqlite3.IntegrityError): self.reserve("D2")
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0],1)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM deployments").fetchone()[0],1)
    def test_adjacent_windows_are_allowed(self):
        self.reserve()
        self.reserve("D2","2026-11-20T11:00:00Z","2026-11-20T12:00:00Z")
        self.assertEqual(self.store.summary("2026-11-20T10:00:00Z")["bookings"],2)
    def test_timezones_normalize_before_conflict_check(self):
        self.reserve()
        with self.assertRaises(sqlite3.IntegrityError):
            self.reserve("D2","2026-11-20T14:30:00+05:30","2026-11-20T15:30:00+05:30")
    def test_unknown_site_rolls_back(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.reserve("D","unknown","E","op","2026-11-20T09:00:00Z","2026-11-20T10:00:00Z","c")
        self.assertEqual(self.store.summary("2026-11-20T10:00:00Z")["bookings"],0)
    def test_bad_interval_and_naive_timestamp(self):
        for start,end in [("2026-11-20T09:00:00Z","2026-11-20T09:00:00Z"), ("2026-11-20T09:00:00","2026-11-20T10:00:00Z")]:
            with self.subTest(start=start), self.assertRaises(DomainError): self.reserve(start=start,end=end)
    def test_maintenance_blocks_reservation(self):
        self.store.maintenance("E",True)
        with self.assertRaises(DomainError): self.reserve()
    def test_reserved_equipment_cannot_enter_maintenance(self):
        self.reserve()
        with self.assertRaises(DomainError): self.store.maintenance("E",True)
    def test_checkout_outside_window_is_rejected(self):
        self.reserve()
        with self.assertRaises(DomainError): self.store.transition("D","checked_out","op","2026-11-20T08:59:00Z")
    def test_overdue_equipment_cannot_be_checked_out_twice(self):
        self.reserve()
        self.reserve("D2","2026-11-20T11:00:00Z","2026-11-20T13:00:00Z")
        self.store.transition("D","checked_out","op","2026-11-20T09:00:00Z")
        with self.assertRaises(sqlite3.IntegrityError): self.store.transition("D2","checked_out","op2","2026-11-20T11:30:00Z")
    def test_return_cannot_precede_checkout(self):
        self.reserve(); self.store.transition("D","checked_out","op","2026-11-20T09:00:00Z")
        with self.assertRaises(DomainError): self.store.transition("D","returned","op","2026-11-20T08:00:00Z")
    def test_cancel_releases_booking_and_blocks_checkout(self):
        self.reserve(); self.store.transition("D","cancelled","coord","2026-11-20T08:00:00Z")
        self.reserve("D2")
        with self.assertRaises(DomainError): self.store.transition("D","checked_out","op","2026-11-20T09:00:00Z")
    def test_overdue_count_and_return(self):
        self.reserve(); self.store.transition("D","checked_out","op","2026-11-20T09:00:00Z")
        self.assertEqual(self.store.summary("2026-11-20T11:01:00Z")["overdue"],1)
        self.store.transition("D","returned","op","2026-11-20T11:05:00Z")
        self.assertEqual(self.store.summary("2026-11-20T11:06:00Z")["overdue"],0)
    def test_audit_is_append_only(self):
        self.reserve()
        with self.assertRaises(sqlite3.IntegrityError): self.store.db.execute("DELETE FROM audit_events")
        with self.assertRaises(sqlite3.IntegrityError): self.store.db.execute("UPDATE audit_events SET actor='changed'")
    def test_html_is_escaped_and_values_are_bound(self):
        self.store.add_site("<script>", "O'Brien <script>alert(1)</script>")
        self.store.reserve("D","<script>","E","op","2026-11-20T09:00:00Z","2026-11-20T10:00:00Z","c")
        out = Path(self.tmp.name)/"report.html"
        self.store.report(out,"2026-11-20T09:00:00Z")
        self.assertNotIn("<script>",out.read_text())
        self.assertIn("&lt;script&gt;",out.read_text())
    def test_concurrent_reservations_have_one_winner(self):
        barrier = threading.Barrier(2)
        results = []
        def worker(key):
            store = Ledger(self.path)
            try:
                barrier.wait(timeout=10)
                store.reserve(key,"S","E","op","2026-11-20T09:00:00Z","2026-11-20T10:00:00Z","c")
                results.append("ok")
            except sqlite3.IntegrityError: results.append("conflict")
            except Exception as exc: results.append(type(exc).__name__)
            finally: store.close()
        threads = [threading.Thread(target=worker,args=(key,)) for key in ("D1","D2")]
        for t in threads: t.start()
        for t in threads: t.join(timeout=15)
        self.assertEqual(sorted(results),["conflict","ok"])
    def test_cli_report(self):
        result = subprocess.run([sys.executable,"app.py","--db",str(self.path),"report","--at","2026-11-20T12:00:00Z","--out",str(Path(self.tmp.name)/"cli.html")],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('"bookings": 0',result.stdout)

if __name__ == "__main__": unittest.main()
