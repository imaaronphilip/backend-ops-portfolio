import argparse
import json
from pathlib import Path
from app import SampleStore, DomainError, ROOT

def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", default="var")
    out = Path(p.parse_args().out); out.mkdir(parents=True, exist_ok=True)
    if (out / "demo.db").exists(): p.exit(2, "Demo already exists. Choose a new --out folder.\n")
    store = SampleStore(out / "demo.db")
    try:
        for sample in ("SAMPLE-A","SAMPLE-B","SAMPLE-C"):
            store.collect(sample, "Fictional research sample", 2, 8, "2026-11-20T09:00:00Z", "collector", "Field station")
        try:
            store.handoff("SKIP", "SAMPLE-A", "processed", "technician", "Lab", "2026-11-20T09:30:00Z")
        except DomainError: print("Expected: processing before receipt was rejected.")
        else: raise AssertionError("Invalid handoff accepted")
        store.handoff("H001", "SAMPLE-A", "received", "technician", "Lab", "2026-11-20T09:30:00Z")
        store.handoff("H002", "SAMPLE-A", "processed", "analyst", "Lab", "2026-11-20T10:00:00Z")
        result = store.import_readings(ROOT / "data/readings.csv")
        assert (result["inserted"],result["duplicate"],result["rejected"]) == (4,1,2)
        data = store.report(out)
        assert (data["sample_count"],data["review_count"],data["no_readings"]) == (3,1,1)
        (out / "ingestion.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=2))
        print(f"Demo passed. Open {out / 'dashboard.html'}")
    finally: store.close()

if __name__ == "__main__": main()
