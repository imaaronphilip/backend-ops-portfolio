"""Create a fictional equipment schedule and prove a double-booking is blocked."""
import argparse
import json
from pathlib import Path
import sqlite3
from app import Ledger

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="var")
    out = Path(parser.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "demo.db"
    if path.exists():
        parser.exit(2, "Demo already exists. Use --out with a new directory.\n")
    ledger = Ledger(path)
    try:
        ledger.add_site("S01", "Training kitchen")
        ledger.add_site("S02", "Workshop simulation")
        ledger.add_equipment("R01", "Camera rig 01")
        ledger.add_equipment("R02", "Camera rig 02")
        ledger.reserve("D001", "S01", "R01", "operator-a", "2026-11-20T09:00:00Z", "2026-11-20T11:00:00Z", "coordinator")
        ledger.reserve("D002", "S02", "R02", "operator-b", "2026-11-20T10:00:00Z", "2026-11-20T13:00:00Z", "coordinator")
        try:
            ledger.reserve("D003", "S02", "R01", "operator-c", "2026-11-20T10:00:00Z", "2026-11-20T12:00:00Z", "coordinator")
        except sqlite3.IntegrityError:
            print("Expected: overlapping reservation D003 was rejected.")
        else:
            raise AssertionError("Double-booking was accepted")
        ledger.transition("D001", "checked_out", "operator-a", "2026-11-20T09:00:00Z")
        data = ledger.report(out / "dashboard.html", "2026-11-20T12:00:00Z")
        assert (data["bookings"], data["in_field"], data["overdue"]) == (2, 1, 1)
        (out / "summary.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"Demo passed. Open {out / 'dashboard.html'}")
    finally:
        ledger.close()

if __name__ == "__main__": main()
