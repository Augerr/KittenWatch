from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CatListing:
    name: str
    url: str
    age_text: str | None = None
    age_months: float | None = None
    location: str | None = None
    gender: str | None = None

    @property
    def id(self) -> str:
        return self.url.rstrip("/").rsplit("/", 1)[-1]
