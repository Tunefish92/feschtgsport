"""What can be changed while the app runs: the region, the schedules for
articles, promotions and leaflets, and how the sources are asked.

A value saved on the admin page wins over the environment variable, which wins
over the default. The admin password is not a setting; it stays in the
environment.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pydantic.alias_generators import to_camel

from feschtgsport.storage import Store

KINDS = ("catalog", "offers", "leaflets")

# setting -> environment variable; FESCHTGSPORT_AT sets the time of all three schedules
ENVIRONMENT = {
    "plz": "FESCHTGSPORT_PLZ",
    "lidl_store": "FESCHTGSPORT_LIDL_STORE",
    "marktguru_api_key": "FESCHTGSPORT_MARKTGURU_APIKEY",
    "marktguru_client_key": "FESCHTGSPORT_MARKTGURU_CLIENTKEY",
}
TIME_VARIABLE = "FESCHTGSPORT_AT"
CLOCK_TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


class Schedule(BaseModel):
    """When one kind of source is collected, in local time."""

    enabled: bool = True
    times: list[str] = Field(default=["06:15"], min_length=1, max_length=6, description="Times of day, e.g. 06:15")
    days: list[int] = Field(
        default=[0, 1, 2, 3, 4, 5, 6], min_length=1, max_length=7, description="Weekdays, 0 is Monday"
    )

    @field_validator("times")
    @classmethod
    def _clock_times(cls, times: list[str]) -> list[str]:
        """Accepts 00:00 to 23:59, sorted and each once."""
        for time in times:
            if not CLOCK_TIME.fullmatch(time):
                raise ValueError(f"{time!r} is not a time like 06:15")
        return sorted(set(times))

    @field_validator("days")
    @classmethod
    def _weekdays(cls, days: list[int]) -> list[int]:
        """Accepts 0 (Monday) to 6 (Sunday), sorted and each once."""
        if any(not 0 <= day <= 6 for day in days):
            raise ValueError("weekdays go from 0 (Monday) to 6 (Sunday)")
        return sorted(set(days))

    def next_run(self, now: datetime) -> Optional[datetime]:
        """The first planned moment after `now`; None when the schedule is switched off."""
        if not self.enabled:
            return None
        for ahead in range(8):  # the same weekday next week is the latest it can be
            day = now + timedelta(days=ahead)
            if day.weekday() not in self.days:
                continue
            for time in self.times:
                hour, minute = (int(part) for part in time.split(":"))
                moment = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if moment > now:
                    return moment
        return None


class Settings(BaseModel):
    """The adjustable settings with their defaults and limits."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    plz: str = Field(default="1010", pattern=r"^[1-9]\d{3}$", description="Postcode for regional leaflets and offers")
    lidl_store: str = Field(default="", pattern=r"^[A-Za-z0-9]{0,12}$", description="LIDL Plus store, empty = nearest")
    catalog: Schedule = Field(default_factory=Schedule, description="When all articles and prices are updated")
    offers: Schedule = Field(default_factory=Schedule, description="When promotions are updated")
    leaflets: Schedule = Field(default_factory=Schedule, description="When leaflets are updated")
    disabled_sources: list[str] = Field(default_factory=list, description="Sources the schedules leave out")
    parallel: int = Field(default=4, ge=1, le=8, description="How many sources are asked at the same time")
    terms: list[str] = Field(
        default_factory=list, max_length=100, description="Extra search words for sources without a full listing"
    )
    marktguru_api_key: str = Field(default="", max_length=200, description="Empty = read from marktguru's homepage")
    marktguru_client_key: str = Field(default="", max_length=200, description="Empty = read from marktguru's homepage")

    @field_validator("disabled_sources")
    @classmethod
    def _known_sources(cls, names: list[str]) -> list[str]:
        """Refuses names that are no source, so a typo can't pass unnoticed."""
        from feschtgsport import sources

        unknown = [name for name in names if name not in sources.BY_NAME]
        if unknown:
            raise ValueError(f"unknown sources: {', '.join(unknown)}")
        return sorted(set(names))

    @field_validator("terms")
    @classmethod
    def _clean_terms(cls, terms: list[str]) -> list[str]:
        """Drops empty and repeated words; 60 characters are enough for a search."""
        cleaned = list(dict.fromkeys(" ".join(term.split()) for term in terms))
        if any(len(term) > 60 for term in cleaned):
            raise ValueError("a search word may have 60 characters at most")
        return [term for term in cleaned if term]

    def source_options(self) -> dict[str, Any]:
        """The part the sources need, as arguments for `Context` and `collect`."""
        keys = (self.marktguru_api_key, self.marktguru_client_key)
        return {
            "plz": self.plz,
            "lidl_store": self.lidl_store or None,
            "terms": list(self.terms),
            "marktguru_keys": keys if all(keys) else None,
        }


def _from_environment() -> dict[str, Any]:
    """The settings given as environment variables."""
    values: dict[str, Any] = {}
    for name, variable in ENVIRONMENT.items():
        if os.environ.get(variable):
            values[name] = os.environ[variable].strip()
    if os.environ.get(TIME_VARIABLE):
        for kind in KINDS:
            values[kind] = {"times": [os.environ[TIME_VARIABLE].strip()]}
    return values


def load(store: Store) -> Settings:
    """The settings in effect. A single invalid value (an old or mistyped one)
    falls back to its default instead of keeping the app from starting."""
    values = {**_from_environment(), **store.settings()}
    while True:
        try:
            return Settings(**values)
        except ValidationError as exc:
            # pydantic names the field by its alias or its name, depending on how it was given
            aliases = {to_camel(name): name for name in values}
            broken = {aliases.get(str(error["loc"][0]), str(error["loc"][0])) for error in exc.errors()} & set(values)
            if not broken:
                raise
            for name in broken:
                del values[name]


def save(store: Store, settings: Settings, only: Optional[set[str]] = None) -> None:
    """Stores the settings; with `only`, just those, so the others keep following the environment."""
    store.save_settings(settings.model_dump(include=only))
