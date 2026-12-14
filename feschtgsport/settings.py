"""What can be changed while the app runs: the postcode, the daily collection
and which sources take part in it.

A value saved on the admin page wins over the environment variable, which wins
over the default. Passwords and API keys are not settings; they stay in the
environment.
"""

from __future__ import annotations

import os
from typing import Optional

from pydantic import BaseModel, Field, ValidationError, field_validator

from feschtgsport.storage import Store

ENVIRONMENT = {
    "plz": "FESCHTGSPORT_PLZ",
    "collect_at": "FESCHTGSPORT_AT",
    "lidl_store": "FESCHTGSPORT_LIDL_STORE",
}


class Settings(BaseModel):
    """The adjustable settings with their defaults and limits."""

    plz: str = Field(default="1010", pattern=r"^[1-9]\d{3}$", description="Postcode for regional leaflets and offers")
    auto_collect: bool = Field(default=True, description="Collect every day")
    collect_at: str = Field(
        default="06:15", pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="Time of the daily collection (local time)"
    )
    lidl_store: str = Field(default="", pattern=r"^[A-Za-z0-9]{0,12}$", description="LIDL Plus store, empty = nearest")
    disabled_sources: list[str] = Field(default_factory=list, description="Sources left out of the daily collection")

    @field_validator("disabled_sources")
    @classmethod
    def _known_sources(cls, names: list[str]) -> list[str]:
        """Refuses names that are no source, so a typo can't pass unnoticed."""
        from feschtgsport import sources

        unknown = [name for name in names if name not in sources.BY_NAME]
        if unknown:
            raise ValueError(f"unknown sources: {', '.join(unknown)}")
        return sorted(set(names))


def load(store: Store) -> Settings:
    """The settings in effect. A single invalid value (an old or mistyped one)
    falls back to its default instead of keeping the app from starting."""
    values: dict = {}
    for name, variable in ENVIRONMENT.items():
        if os.environ.get(variable):
            values[name] = os.environ[variable].strip()
    values.update(store.settings())
    while True:
        try:
            return Settings(**values)
        except ValidationError as exc:
            broken = {str(error["loc"][0]) for error in exc.errors()} & set(values)
            if not broken:
                raise
            for name in broken:
                del values[name]


def save(store: Store, settings: Settings, only: Optional[set[str]] = None) -> None:
    """Stores the settings; with `only`, just those, so the others keep following the environment."""
    store.save_settings(settings.model_dump(include=only))
