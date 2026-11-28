import argparse
import json
from pathlib import Path
from app import QualityStore, ROOT

def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", default="var")
    out = Path(p.parse_args().out); out.mkdir(parents=True, exist_ok=True)
    if (out / "demo.db").exists(): p.exit(2, "Demo already exists. Choose a new --out folder.\n")
    store = QualityStore(out / "demo.db")
    try:
        first = store.ingest(ROOT / "data/manifest.csv")
        assert (first["accepted"], first["review"], first["duplicate"], first["rejected"]) == (2,2,1,3)
        before = store.summary()
        retry = store.ingest(ROOT / "data/manifest.csv")
        assert retry["duplicate"] == 5 and retry["rejected"] == 3
        assert store.summary() == before
        store.report(out)
        (out / "ingestion.json").write_text(json.dumps({"first":first,"retry":retry}, indent=2), encoding="utf-8")
        print(json.dumps({"first":first,"retry":retry}, indent=2))
        print(f"Demo passed: retry did not inflate totals. Open {out / 'dashboard.html'}")
    finally: store.close()

if __name__ == "__main__": main()
