"""
rag_scheduler.py
PRANA-G Daily RAG Scheduler.

Runs every day at 02:00 AM IST automatically:
  1. rag_pipeline.py       — ingest new papers, extract entities
  2. backfill_chroma_missing.py — embed new rows in ChromaDB
  3. surrogate_cache.py --build — rebuild property cache
  4. quality/validator.py  — validate index health
  5. Log stats → logs/rag_daily_stats.jsonl

Usage:

  # Run once manually right now:
  python rag_scheduler.py --now

  # Start the continuous daily scheduler (keeps running):
  python rag_scheduler.py --daemon

  # Cron alternative (recommended on Linux/WSL):
  # Add to crontab -e:
  # 30 20 * * * cd /path/to/prana_g && .venv/Scripts/python rag_scheduler.py --now >> logs/cron.log 2>&1
  #   (20:30 UTC = 02:00 IST)

  # Windows Task Scheduler:
  #   Program:  C:\\path\\to\\.venv\\Scripts\\python.exe
  #   Args:     rag_scheduler.py --now
  #   Start in: C:\\path\\to\\prana_g
  #   Trigger:  Daily at 02:00
"""

import argparse
import json
import logging
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from config.settings import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(settings.LOG_DIR / "rag_scheduler.log", encoding="utf-8"),
    ],
)
log = logging.getLogger("rag_scheduler")

PYTHON      = sys.executable
STATS_FILE  = settings.LOG_DIR / "rag_daily_stats.jsonl"

# Steps: (label, callable_or_subprocess)
# We call each as a subprocess so a crash in one step doesn't kill the scheduler.
STEPS = [
    ("RAG paper ingestion",     [PYTHON, "rag_pipeline.py"]),
    ("ChromaDB backfill",       [PYTHON, "backfill_chroma_missing.py"]),
    ("Surrogate cache rebuild", [PYTHON, "surrogate_cache.py", "--build"]),
    ("Index validation",        [PYTHON, "-m", "quality.validator"]),
]


def _run_step(label: str, cmd: list[str]) -> dict:
    """Run one step as a subprocess, capture result."""
    log.info("▶ %s", label)
    t0 = time.time()
    try:
        result = subprocess.run(
            cmd,
            capture_output = True,
            text           = True,
            timeout        = 7200,   # 2-hour max per step
        )
        elapsed = round(time.time() - t0, 1)
        ok      = result.returncode == 0
        if ok:
            log.info("  ✓ %s — %.1fs", label, elapsed)
        else:
            log.error("  ✗ %s FAILED (rc=%d)\n%s",
                      label, result.returncode, result.stderr[-800:])
        return {
            "label":       label,
            "ok":          ok,
            "elapsed_s":   elapsed,
            "returncode":  result.returncode,
            "stdout_tail": result.stdout[-300:] if result.stdout else "",
            "stderr_tail": result.stderr[-300:] if result.stderr else "",
        }
    except subprocess.TimeoutExpired:
        log.error("  ✗ %s TIMED OUT after 2 hours", label)
        return {"label": label, "ok": False, "elapsed_s": 7200, "error": "timeout"}
    except Exception as exc:
        log.error("  ✗ %s ERROR: %s", label, exc)
        return {"label": label, "ok": False, "error": str(exc)}


def _index_stats() -> dict:
    """Quick stats from the current index."""
    try:
        import pandas as pd
        df = pd.read_parquet(settings.UNIVERSAL_INDEX, columns=["domain", "source"])
        return {
            "total_rows": len(df),
            "by_domain":  df["domain"].value_counts().to_dict(),
        }
    except Exception as exc:
        return {"error": str(exc)}


def run_once() -> dict:
    """Execute all pipeline steps once and log results."""
    run_start = datetime.now(timezone.utc)
    log.info("════ RAG Daily Run — %s ════", run_start.isoformat())

    stats_before = _index_stats()
    step_results = [_run_step(label, cmd) for label, cmd in STEPS]
    stats_after  = _index_stats()

    rows_before = stats_before.get("total_rows", 0)
    rows_after  = stats_after.get("total_rows",  0)

    summary = {
        "run_date":     run_start.isoformat(),
        "all_ok":       all(s.get("ok", False) for s in step_results),
        "steps":        step_results,
        "rows_before":  rows_before,
        "rows_after":   rows_after,
        "net_new_rows": rows_after - rows_before,
        "index_after":  stats_after,
        "elapsed_s":    round((datetime.now(timezone.utc) - run_start).total_seconds(), 1),
    }

    # Append to daily stats log
    with STATS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(summary) + "\n")

    log.info("════ Run complete — %.1fs | Net new: %+d | All OK: %s ════",
             summary["elapsed_s"], summary["net_new_rows"], summary["all_ok"])

    return summary


def run_daemon():
    """Run once per day at 02:00 IST (20:30 UTC) continuously."""
    try:
        import schedule
    except ImportError:
        log.error("pip install schedule")
        return

    def _job():
        run_once()

    schedule.every().day.at("20:30").do(_job)   # 02:00 IST = 20:30 UTC prev day

    log.info("Daemon started — runs daily at 02:00 IST (20:30 UTC)")
    log.info("Press Ctrl+C to stop.")

    while True:
        schedule.run_pending()
        time.sleep(60)


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description="PRANA-G RAG Daily Scheduler")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--now",    action="store_true", help="Run pipeline once right now")
    g.add_argument("--daemon", action="store_true", help="Run as daily daemon")
    args = p.parse_args()

    if args.now:
        result = run_once()
        print(f"\nStatus:   {'OK' if result['all_ok'] else 'FAILED'}")
        print(f"New rows: {result['net_new_rows']:+d}")
        print(f"Total:    {result['rows_after']:,}")
    else:
        run_daemon()


if __name__ == "__main__":
    main()
