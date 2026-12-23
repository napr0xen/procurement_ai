from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PV_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://pv:devpass@127.0.0.1:55432/pv"
    secret_key: str = ""  # required: PV_SECRET_KEY, 32+ characters
    token_minutes: int = 480
    storage_dir: Path = Path("storage")
    max_upload_mb: int = 15
    max_pages: int = 20
    parse_timeout_seconds: float = 180
    parse_memory_mb: int = 2500  # OCR of a 20-page scan peaks near 1,600 MB
    parse_workers: int = 2  # uploads parsed at once; page views have one slot of their own
    view_timeout_seconds: float = 60
    login_attempts_per_minute: int = 10
    cors_origins: str = "http://localhost:5173"


settings = Settings()
