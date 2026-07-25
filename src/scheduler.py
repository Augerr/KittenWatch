from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, sleep

from apscheduler.schedulers.blocking import BlockingScheduler
from playwright.sync_api import Page

from config import Config
from models import CatListing
from notifier import EmailNotifier
from scrapper import SpcaRoussillonScraper


LOGGER = logging.getLogger(__name__)
IGNORED_CAT_IDS = {"wild-whiskers"}


def check_safely(watcher: "KittenWatcher") -> None:
    try:
        watcher.check()
    except Exception as exc:
        LOGGER.warning("Check failed; will retry at the next interval: %s", exc)


def load_state(
    path: Path,
) -> tuple[set[str], set[str], list[dict[str, object]]]:
    if not path.exists():
        return set(), set(), []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return (
            set(data.get("seen_ids", [])),
            set(data.get("inspected_ids", [])),
            list(data.get("matching_kittens", [])),
        )
    except (json.JSONDecodeError, OSError, AttributeError) as exc:
        raise RuntimeError(f"Could not read state file {path}: {exc}") from exc


def save_state(
    path: Path,
    seen_ids: set[str],
    inspected_ids: set[str] | None = None,
    matching_kittens: list[dict[str, object]] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "seen_ids": sorted(seen_ids),
        "inspected_ids": sorted(inspected_ids or set()),
        "matching_kittens": matching_kittens or [],
    }
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def kitten_record(cat: CatListing) -> dict[str, object]:
    return {
        "id": cat.id,
        "name": cat.name,
        "age": cat.age_text,
        "age_months": cat.age_months,
        "url": cat.url,
        "discovered_at": datetime.now(timezone.utc).isoformat(),
    }


class KittenWatcher:
    def __init__(
        self,
        config: Config,
        scraper: SpcaRoussillonScraper,
        notifier: EmailNotifier,
        notify_existing: bool = False,
    ):
        self.config = config
        self.scraper = scraper
        self.notifier = notifier
        self.notify_existing = notify_existing

    def check(self, page: Page | None = None) -> None:
        LOGGER.info("Checking SPCA Roussillon cat listings")
        listings = (
            self.scraper.get_listings_from_page(page)
            if page is not None
            else self.scraper.get_listings()
        )
        listings = [cat for cat in listings if cat.id not in IGNORED_CAT_IDS]
        if not listings:
            raise RuntimeError("No cat listings found; the website structure may have changed")
        LOGGER.info("Adoption page contains %d cat listing(s)", len(listings))

        state_exists = self.config.state_file.exists()
        seen, inspected_ids_state, matching_kittens = load_state(
            self.config.state_file
        )
        seen.difference_update(IGNORED_CAT_IDS)
        inspected_ids_state.difference_update(IGNORED_CAT_IDS)
        matching_kittens = [
            record
            for record in matching_kittens
            if record.get("id") not in IGNORED_CAT_IDS
        ]
        if not state_exists and not self.notify_existing:
            save_state(
                self.config.state_file,
                {cat.id for cat in listings},
                inspected_ids_state,
                matching_kittens,
            )
            LOGGER.info(
                "First run: recorded %d current cats without sending notifications",
                len(listings),
            )
            return

        new_listings = [cat for cat in listings if cat.id not in seen]
        new_ids = {cat.id for cat in new_listings}
        baseline_to_inspect = [
            cat
            for cat in listings
            if cat.id in seen and cat.id not in inspected_ids_state
        ]
        to_inspect = (
            listings
            if self.notify_existing
            else new_listings + baseline_to_inspect
        )
        LOGGER.info(
            "Found %d new listing(s); %d existing profile(s) remain uninspected",
            len(new_listings),
            len(baseline_to_inspect),
        )
        inspected: list[CatListing] = []
        detail_results = (
            self.scraper.add_details_many_from_page(page, to_inspect)
            if page is not None
            else self.scraper.add_details_many(to_inspect)
        )
        for cat, detailed, error in detail_results:
            if error is not None or detailed is None:
                LOGGER.warning(
                    "Could not inspect %s; will retry next check: %s",
                    cat.url,
                    error,
                )
                continue
            if detailed.age_months is None:
                LOGGER.warning("Could not determine age for %s; will retry", cat.url)
                continue
            inspected.append(detailed)

        matches = [
            cat
            for cat in inspected
            if cat.age_months is not None
            and cat.age_months < self.config.max_age_months
        ]
        notification_matches = (
            matches
            if self.notify_existing
            else [cat for cat in matches if cat.id in new_ids]
        )
        self.notifier.send(notification_matches)
        stored_kitten_ids = {
            str(record.get("id")) for record in matching_kittens if record.get("id")
        }
        matching_kittens.extend(
            kitten_record(cat) for cat in matches if cat.id not in stored_kitten_ids
        )
        newly_inspected_ids = {cat.id for cat in inspected}
        seen.update(newly_inspected_ids)
        inspected_ids_state.update(newly_inspected_ids)
        save_state(
            self.config.state_file,
            seen,
            inspected_ids_state,
            matching_kittens,
        )
        LOGGER.info(
            "This cycle inspected %d pending profile(s); "
            "%d matched the age filter",
            len(inspected),
            len(matches),
        )


def run_scheduler(watcher: KittenWatcher, interval_minutes: int) -> None:
    check_safely(watcher)
    scheduler = BlockingScheduler(timezone="America/Toronto")
    scheduler.add_job(
        check_safely,
        "interval",
        args=[watcher],
        minutes=interval_minutes,
        id="kitten-check",
        max_instances=1,
        coalesce=True,
    )
    LOGGER.info("Watching every %d minutes; press Ctrl+C to stop", interval_minutes)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        LOGGER.info("Watcher stopped")


def run_manual_browser(watcher: KittenWatcher, interval_minutes: int) -> None:
    with watcher.scraper.manual_page() as page:
        LOGGER.info(
            "Chrome is ready. Manually open %s and leave that tab open.",
            watcher.config.adoption_url,
        )
        try:
            while True:
                LOGGER.info("Waiting for the cat listings to be visible")
                watcher.scraper.wait_for_manual_listings(page)
                try:
                    watcher.check(page)
                except Exception as exc:
                    LOGGER.warning("Check failed: %s", exc)

                LOGGER.info(
                    "Returning to the adoption page; next refresh in %d minutes",
                    interval_minutes,
                )
                try:
                    page.goto(
                        watcher.config.adoption_url,
                        wait_until="domcontentloaded",
                        timeout=60_000,
                    )
                except Exception as exc:
                    LOGGER.warning(
                        "Could not return automatically. Navigate there manually: %s",
                        exc,
                    )

                deadline = monotonic() + interval_minutes * 60
                while monotonic() < deadline:
                    sleep(max(0.01, min(1, deadline - monotonic())))
                try:
                    page.reload(wait_until="domcontentloaded", timeout=60_000)
                except Exception as exc:
                    LOGGER.warning("Refresh failed; use Chrome manually: %s", exc)
        except (KeyboardInterrupt, SystemExit):
            LOGGER.info("Watcher stopped")
