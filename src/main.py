from __future__ import annotations

import argparse
import logging

from config import Config
from notifier import EmailNotifier
from scheduler import KittenWatcher, run_manual_browser, run_scheduler
from scrapper import SpcaRoussillonScraper


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Watch SPCA Roussillon for new kittens.")
    parser.add_argument("--once", action="store_true", help="Check once and exit.")
    parser.add_argument(
        "--notify-existing",
        action="store_true",
        help="Inspect current listings too, instead of only newly seen listings.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print notifications instead of sending email.",
    )
    parser.add_argument(
        "--setup-browser",
        action="store_true",
        help="Open the site in the watcher's Chrome profile for manual verification.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = Config.from_env()
    logging.basicConfig(
        level=getattr(logging, config.log_level),
        format="%(asctime)s %(levelname)s %(message)s",
    )

    scraper = SpcaRoussillonScraper(config)
    if args.setup_browser:
        scraper.setup_browser_profile()
        return

    watcher = KittenWatcher(
        config=config,
        scraper=scraper,
        notifier=EmailNotifier(config, dry_run=args.dry_run),
        notify_existing=args.notify_existing,
    )
    if args.once:
        watcher.check()
    else:
        run_manual_browser(watcher, config.check_interval_minutes)


if __name__ == "__main__":
    main()
