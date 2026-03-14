#!/usr/bin/env python3
"""
SocialMediaTrackerAgent — entry point
--------------------------------------
Run once:        python main.py
Run on schedule: python main.py --schedule     (daily at 08:00)
Show last report:python main.py --show-last
"""

from __future__ import annotations
import argparse
import logging
import sys
from pathlib import Path

# ── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(Path(__file__).parent / "data" / "tracker.log",
                            mode="a", encoding="utf-8"),
    ],
)

# Ensure data dir exists before FileHandler tries to write
(Path(__file__).parent / "data").mkdir(exist_ok=True)

logger = logging.getLogger("main")


def run_once() -> None:
    from dotenv import load_dotenv
    load_dotenv()

    from scheduler.daily_runner import run
    report = run()

    print("\n" + "=" * 72)
    print(report)
    print("=" * 72 + "\n")


def run_scheduled() -> None:
    """Use the 'schedule' library to run every day at 08:00."""
    import schedule
    import time
    from dotenv import load_dotenv
    load_dotenv()

    logger.info("Scheduler started — will run daily at 08:00")

    def job():
        logger.info("Scheduled run triggered")
        try:
            from scheduler.daily_runner import run
            run()
        except Exception as exc:
            logger.exception("Scheduled run failed: %s", exc)

    schedule.every().day.at("08:00").do(job)

    while True:
        schedule.run_pending()
        time.sleep(60)


def show_last_report() -> None:
    reports_dir = Path(__file__).parent / "reports"
    reports = sorted(reports_dir.glob("report_*.md"), reverse=True)
    if not reports:
        print("No reports found. Run `python main.py` first.")
        return
    print(reports[0].read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="SocialMediaTrackerAgent")
    parser.add_argument("--schedule",   action="store_true",
                        help="Run continuously on a daily schedule at 08:00")
    parser.add_argument("--show-last",  action="store_true",
                        help="Print the most recent report and exit")
    args = parser.parse_args()

    if args.show_last:
        show_last_report()
    elif args.schedule:
        run_scheduled()
    else:
        run_once()


if __name__ == "__main__":
    main()
