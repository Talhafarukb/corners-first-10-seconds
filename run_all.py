"""Run the whole project: download, load, analyse, build the report, test.

Usage: python run_all.py
The full output of every step is saved in data/run_log.txt.
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

STEPS = [
    ("Download the data (skipped if already there)", ["src/download_data.py"]),
    ("Load the events into SQLite", ["src/load_events.py"]),
    ("Stage 1: check the data", ["src/run_sql.py", "01_data_checks.sql", "stage1"]),
    ("Stage 2: build one row per corner", ["src/run_sql.py", "02_build_corners.sql", "stage2"]),
    ("Stage 2: print 10 corners to check by hand", ["src/print_corners.py"]),
    ("Stage 3: compare corners", ["src/run_sql.py", "03_comparisons.sql", "stage3"]),
    ("Stage 4: split by tournament and score", ["src/run_sql.py", "04_splits.sql", "stage4"]),
    ("Stage 4: 95% intervals", ["src/reliability.py"]),
    ("Stage 5: extra numbers for the report", ["src/run_sql.py", "05_report_numbers.sql", "stage5"]),
    ("Stage 5: coach report", ["src/coach_report.py"]),
    ("Run the tests", ["-m", "pytest", "-q"]),
]


def main():
    log_path = ROOT / "data" / "run_log.txt"
    log_path.parent.mkdir(exist_ok=True)
    start = time.time()
    with open(log_path, "w", encoding="utf-8") as log:
        for number, (title, command) in enumerate(STEPS, start=1):
            print(f"[{number}/{len(STEPS)}] {title} ...", flush=True)
            result = subprocess.run([sys.executable, *command], cwd=ROOT, capture_output=True,
                                    text=True, encoding="utf-8", errors="replace")
            log.write(f"\n##### {title}\n{result.stdout}{result.stderr}")
            if result.returncode != 0:
                print(result.stdout[-2000:], result.stderr[-2000:])
                sys.exit(f"Stopped: step {number} failed. Full output: {log_path}")
    print(f"All done in {time.time() - start:.0f} seconds. Report: outputs/stage5/coach_report.pdf")


if __name__ == "__main__":
    main()
