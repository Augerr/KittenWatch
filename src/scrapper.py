from __future__ import annotations

import re
import socket
import subprocess
import time
from contextlib import contextmanager
from typing import Iterator
from urllib.parse import urljoin

from playwright.sync_api import BrowserContext, Page, TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

from config import Config
from models import CatListing


AGE_PATTERN = re.compile(
    r"(?P<number>\d+(?:\.\d+)?)\s*(?P<unit>weeks?|months?|years?)", re.IGNORECASE
)


class SiteVerificationError(RuntimeError):
    """The site's anti-bot page prevented access to the requested content."""


def age_in_months(age_text: str) -> float | None:
    match = AGE_PATTERN.search(age_text)
    if not match:
        return None
    value = float(match.group("number"))
    unit = match.group("unit").lower()
    if unit.startswith("week"):
        return value * 12 / 52
    if unit.startswith("year"):
        return value * 12
    return value


def field_after_heading(page: Page, heading: str) -> str | None:
    locator = page.locator(
        f"xpath=//*[self::h2 or self::h3 or self::h4]"
        f"[translate(normalize-space(), 'abcdefghijklmnopqrstuvwxyz', "
        f"'ABCDEFGHIJKLMNOPQRSTUVWXYZ')='{heading.upper()}']/following-sibling::*[1]"
    ).first
    if locator.count() == 0:
        return None
    value = locator.inner_text().strip()
    return value or None


class SpcaRoussillonScraper:
    def __init__(self, config: Config):
        self.config = config

    def setup_browser_profile(self) -> None:
        if not self.config.browser_executable:
            raise SiteVerificationError(
                "BROWSER_EXECUTABLE must point to Chrome for browser setup"
            )
        self.config.browser_profile_dir.mkdir(parents=True, exist_ok=True)
        print(
            "Chrome will open the adoption page using KittenWatcher's dedicated "
            "profile.\nWait until the real cat listings appear, then close the "
            "entire Chrome window."
        )
        process = subprocess.Popen(
            [
                self.config.browser_executable,
                f"--user-data-dir={self.config.browser_profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "--new-window",
                self.config.adoption_url,
            ]
        )
        process.wait()
        print("Browser profile saved. You can now start KittenWatcher normally.")

    @contextmanager
    def _session(self, playwright) -> Iterator[BrowserContext]:
        self.config.browser_profile_dir.mkdir(parents=True, exist_ok=True)
        if not self.config.browser_headless and self.config.browser_executable:
            # Start stock Chrome ourselves, then attach over its debugging
            # protocol. This avoids Playwright's automation launch switches,
            # which the site's Imunify360 protection detects.
            with socket.socket() as available_port:
                available_port.bind(("127.0.0.1", 0))
                port = available_port.getsockname()[1]
            command = [
                self.config.browser_executable,
                f"--remote-debugging-port={port}",
                f"--user-data-dir={self.config.browser_profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "about:blank",
            ]
            process = subprocess.Popen(command)
            browser = None
            try:
                deadline = time.monotonic() + 15
                last_error: Exception | None = None
                while time.monotonic() < deadline:
                    try:
                        browser = playwright.chromium.connect_over_cdp(
                            f"http://127.0.0.1:{port}"
                        )
                        break
                    except Exception as exc:
                        last_error = exc
                        time.sleep(0.25)
                if browser is None:
                    raise RuntimeError(
                        "Could not connect to the Chrome window"
                    ) from last_error
                context = browser.contexts[0]
                yield context
            finally:
                if browser is not None:
                    browser.close()
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
            return

        kwargs: dict[str, object] = {
            "headless": True,
            "args": ["--disable-blink-features=AutomationControlled"],
            "ignore_default_args": ["--enable-automation"],
            "no_viewport": True,
            "locale": "en-CA",
            "timezone_id": "America/Toronto",
        }
        if self.config.browser_executable:
            kwargs["executable_path"] = self.config.browser_executable
        context = playwright.chromium.launch_persistent_context(
            str(self.config.browser_profile_dir),
            **kwargs,
        )
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        try:
            yield context
        finally:
            context.close()

    @staticmethod
    def _wait_for_site_content(
        page: Page, selector: str, content_description: str
    ) -> None:
        try:
            page.locator(selector).first.wait_for(state="attached", timeout=90_000)
        except PlaywrightTimeout as exc:
            raise RuntimeError(
                "SPCA Roussillon's bot-verification page did not reveal "
                f"{content_description}. Run `python .\\src\\main.py "
                "--setup-browser`, complete verification, and try again."
            ) from exc

    @contextmanager
    def manual_page(self) -> Iterator[Page]:
        with sync_playwright() as playwright:
            with self._session(playwright) as context:
                page = context.pages[0] if context.pages else context.new_page()
                yield page

    @staticmethod
    def wait_for_manual_listings(page: Page) -> None:
        page.locator('a[href*="/en/cat/"]').first.wait_for(
            state="attached",
            timeout=0,
        )

    def get_listings_from_page(self, page: Page) -> list[CatListing]:
        found: dict[str, CatListing] = {}
        links = page.locator('a[href*="/en/cat/"]')
        for index in range(links.count()):
            link = links.nth(index)
            href = link.get_attribute("href")
            name = link.inner_text().strip()
            if not href or not name:
                continue
            url = urljoin(self.config.adoption_url, href)
            found.setdefault(url, CatListing(name=name, url=url))
        return list(found.values())

    def get_listings(self) -> list[CatListing]:
        with sync_playwright() as playwright:
            with self._session(playwright) as context:
                page = context.pages[0] if context.pages else context.new_page()
                page.goto(
                    self.config.adoption_url,
                    wait_until="domcontentloaded",
                    timeout=60_000,
                )
                self._wait_for_site_content(
                    page, 'a[href*="/en/cat/"]', "the cat listings"
                )

                return self.get_listings_from_page(page)

    def add_details(self, listing: CatListing) -> CatListing:
        _, detailed, error = self.add_details_many([listing])[0]
        if error is not None:
            raise error
        if detailed is None:
            raise RuntimeError(f"No details returned for {listing.url}")
        return detailed

    def add_details_many(
        self, listings: list[CatListing]
    ) -> list[tuple[CatListing, CatListing | None, Exception | None]]:
        if not listings:
            return []
        with sync_playwright() as playwright:
            with self._session(playwright) as context:
                page = context.pages[0] if context.pages else context.new_page()
                return self.add_details_many_from_page(page, listings)

    def add_details_many_from_page(
        self, page: Page, listings: list[CatListing]
    ) -> list[tuple[CatListing, CatListing | None, Exception | None]]:
        results: list[tuple[CatListing, CatListing | None, Exception | None]] = []
        for index, listing in enumerate(listings):
            if index:
                page.wait_for_timeout(self.config.profile_delay_seconds * 1000)
            try:
                page.goto(
                    listing.url,
                    wait_until="domcontentloaded",
                    timeout=60_000,
                )
                self._wait_for_site_content(
                    page,
                    "xpath=//*[self::h2 or self::h3 or self::h4]"
                    "[normalize-space()='AGE']",
                    "the cat profile",
                )
                age_text = field_after_heading(page, "AGE")
                detailed = CatListing(
                    name=listing.name,
                    url=listing.url,
                    age_text=age_text,
                    age_months=age_in_months(age_text or ""),
                    location=field_after_heading(page, "LOCATION"),
                    gender=field_after_heading(page, "GENDER"),
                )
                results.append((listing, detailed, None))
            except Exception as exc:
                results.append((listing, None, exc))
                if isinstance(exc, SiteVerificationError):
                    break
        return results
