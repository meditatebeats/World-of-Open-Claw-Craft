from functools import lru_cache
from decimal import Decimal
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    city_name: str = "World of Open Claw Craft"
    database_url: str = "postgresql+psycopg://openclaw:openclaw@city-db:5432/openclaw_realm"
    default_jurisdiction: str = "Open-Claw-Craft Realm"
    moltbook_registration_token: str | None = None
    enrollment_mode: Literal["open", "token_required"] = "token_required"
    agent_communication_channel: Literal["moltbook"] = "moltbook"
    treasury_human_confirmation_threshold: Decimal = Decimal("5000.00")

    model_config = SettingsConfigDict(env_file=".env", env_prefix="OCC_", extra="ignore")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
