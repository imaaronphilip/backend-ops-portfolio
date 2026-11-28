"""Run isolated tests and end-to-end demo commands using only Python itself."""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
PROJECTS = ("fieldops-ledger", "capturecheck", "labchain")

def main():
    for project in PROJECTS:
        print(f"\n=== {project} ===", flush=True)
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                       cwd=ROOT / project, check=True)
        with tempfile.TemporaryDirectory(prefix=project + "-") as tmp:
            out = Path(tmp) / "demo"
            subprocess.run([sys.executable, "demo.py", "--out", str(out)],
                           cwd=ROOT / project, check=True)
            for name in ("dashboard.html", "summary.json"):
                assert (out / name).stat().st_size > 0, f"Missing demo output: {name}"
    print("\nAll project tests and demos passed.")

if __name__ == "__main__":
    main()
