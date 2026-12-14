from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv

PLACEHOLDER_VALUES = {"...", "sk-your-api-key", "your_api_key_here"}


@dataclass(frozen=True)
class Settings:
    """Параметры подключения к OpenAI-совместимому API."""

    api_key: str
    base_url: str
    model: str
    timeout_seconds: float = 60.0


def _read_env(name: str) -> str:
    raw = os.getenv(name, "").strip()
    if not raw or raw in PLACEHOLDER_VALUES:
        raise ValueError(f"Не задана переменная окружения {name}.")
    return raw


def get_settings() -> Settings:
    """Читает настройки из окружения и проверяет обязательные поля."""
    # override=False сохраняет значения, переданные через docker --env-file
    load_dotenv(dotenv_path=Path.cwd() / ".env", override=False)

    api_key = _read_env("API_KEY")
    base_url = _read_env("BASE_URL").rstrip("/")
    model = _read_env("MODEL")
    timeout_raw = os.getenv("REQUEST_TIMEOUT", "60").strip()

    try:
        timeout = float(timeout_raw)
    except ValueError as exc:
        raise ValueError("Переменная REQUEST_TIMEOUT должна быть числом.") from exc

    if timeout <= 0:
        raise ValueError("Переменная REQUEST_TIMEOUT должна быть больше нуля.")

    return Settings(
        api_key=api_key,
        base_url=base_url,
        model=model,
        timeout_seconds=timeout,
    )
