import csv
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from app import QualityStore, FIELDS, ValidationError, normalized, spreadsheet_safe

class QualityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.path = Path(self.tmp.name)
        self.store = QualityStore(self.path/"test.db")
        self.base = dict(zip(FIELDS,("R1","S1","O1","2026-11-20T09:00:00Z","2026-11-20T10:00:00Z","600","30","0.01","a"*64)))
    def tearDown(self): self.store.close(); self.tmp.cleanup()
    def ingest(self,*rows):
        path = self.path/"input.csv"
        with path.open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
        return self.store.ingest(path)
    def test_valid_row(self):
        self.assertEqual(self.ingest(self.base)["accepted"],1)
    def test_retry_is_idempotent_even_when_number_format_changes(self):
        self.ingest(self.base)
        self.assertEqual(self.ingest({**self.base,"duration_s":"600.0"})["duplicate"],1)
        self.assertEqual(self.store.summary()["unique_recordings"],1)
    def test_conflict_does_not_overwrite(self):
        self.ingest(self.base)
        self.assertEqual(self.ingest({**self.base,"duration_s":"700"})["rejected"],1)
        self.assertEqual(self.store.db.execute("SELECT duration_s FROM recordings").fetchone()[0],600)
    def test_same_content_different_id_is_rejected(self):
        self.ingest(self.base)
        self.assertEqual(self.ingest({**self.base,"recording_id":"R2"})["rejected"],1)
    def test_nonfinite_and_out_of_bounds_rejected(self):
        for field,value in [("duration_s","NaN"),("fps","Infinity"),("duration_s","-1"),("dropped_fraction","1.1")]:
            with self.subTest(field=field,value=value):
                self.assertEqual(self.ingest({**self.base,field:value})["rejected"],1)
    def test_bad_row_does_not_drop_valid_row(self):
        result=self.ingest({**self.base,"duration_s":"bad"},self.base)
        self.assertEqual((result["accepted"],result["rejected"]),(1,1))
    def test_threshold_boundaries(self):
        _,issues,_=normalized({**self.base,"duration_s":"30","fps":"24","dropped_fraction":"0.05"})
        self.assertEqual(issues,[])
    def test_quality_flags_are_review_not_accepted(self):
        result=self.ingest({**self.base,"duration_s":"20","fps":"20","dropped_fraction":"0.08"})
        self.assertEqual(result["review"],1)
        self.assertEqual(self.store.summary()["sites"][0]["accepted_hours"],0)
    def test_late_upload_uses_recording_end(self):
        _,issues,_=normalized({**self.base,"uploaded_at":"2026-11-21T09:10:00Z"})
        self.assertNotIn("late_upload",issues)
        _,issues,_=normalized({**self.base,"uploaded_at":"2026-11-21T09:10:01Z"})
        self.assertIn("late_upload",issues)
    def test_upload_cannot_precede_end(self):
        self.assertEqual(self.ingest({**self.base,"uploaded_at":"2026-11-20T09:05:00Z"})["rejected"],1)
    def test_timezone_required(self):
        with self.assertRaises(ValidationError): normalized({**self.base,"captured_at":"2026-11-20T09:00:00"})
    def test_invalid_header_creates_no_run(self):
        path=self.path/"bad.csv"; path.write_text("wrong,columns\n1,2\n")
        with self.assertRaises(ValidationError): self.store.ingest(path)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM runs").fetchone()[0],0)
    def test_extra_column_is_quarantined(self):
        path=self.path/"extra.csv"
        path.write_text(",".join(FIELDS)+"\n"+",".join(self.base.values())+",extra\n")
        self.assertEqual(self.store.ingest(path)["rejected"],1)
    def test_empty_manifest_with_header_has_zero_rows(self):
        self.assertEqual(self.ingest()["rows"],0)
    def test_reports_exclude_retries_and_escape_input(self):
        row={**self.base,"site_id":"<script>alert(1)</script>"}
        self.ingest(row,row)
        data=self.store.report(self.path/"report")
        self.assertAlmostEqual(data["sites"][0]["accepted_hours"],1/6)
        self.assertNotIn("<script>",(self.path/"report/dashboard.html").read_text())
        self.assertTrue(spreadsheet_safe(" =1+1").startswith("'"))
    def test_records_are_immutable(self):
        self.ingest(self.base)
        with self.assertRaises(sqlite3.IntegrityError): self.store.db.execute("UPDATE recordings SET fps=15")
    def test_cli_ingestion(self):
        self.ingest(self.base)
        r=subprocess.run([sys.executable,"app.py","--db",str(self.path/"test.db"),"ingest",str(self.path/"input.csv")],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr); self.assertIn('"duplicate": 1',r.stdout)

if __name__ == "__main__": unittest.main()
