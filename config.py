#!/usr/bin/env python3
"""
Конфигурация приложения 3D Model Radar
"""

import os
from dataclasses import dataclass, field
from typing import List, Optional

from dotenv import load_dotenv

# Загружаем переменные окружения из .env
load_dotenv()


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "y", "on")


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


@dataclass
class Config:
    """Конфигурация приложения."""

    # Пути
    db_path: str = field(default_factory=lambda: os.getenv("DB_PATH", "models.db"))

    # Парсинг
    scrape_interval: int = field(default_factory=lambda: _int_env("SCRAPE_INTERVAL", 720))
    user_agent: str = field(
        default_factory=lambda: (
            os.getenv("CUSTOM_USER_AGENT", "").strip()
            or os.getenv("USER_AGENT", "").strip()
            or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    )
    request_delay: float = field(default_factory=lambda: _float_env("REQUEST_DELAY", 2.0))
    request_timeout: int = field(default_factory=lambda: _int_env("REQUEST_TIMEOUT", 30))
    max_retries: int = field(default_factory=lambda: _int_env("MAX_RETRIES", 3))

    # Какие парсеры запускать: имена через запятую (makerworld, thingiverse, ...).
    enabled_scrapers: List[str] = field(
        default_factory=lambda: [
            name.strip().lower()
            for name in os.getenv("ENABLED_SCRAPERS", "makerworld").split(",")
            if name.strip()
        ]
    )
    # Умный отбор: остановиться после N одобренных/отправленных и не гонять
    # в LLM больше M моделей за цикл.
    target_approved_per_run: int = field(default_factory=lambda: _int_env("TARGET_APPROVED_PER_RUN", 4))
    max_analyze_per_run: int = field(default_factory=lambda: _int_env("MAX_ANALYZE_PER_RUN", 18))
    # Ключевые слова для поиска MakerWorld (через запятую).
    makerworld_keywords: List[str] = field(
        default_factory=lambda: [
            keyword.strip().lower()
            for keyword in os.getenv(
                "MAKERWORLD_KEYWORDS",
                "organizer,holder,car,tool,mount,battery holder,workshop,"
                "pegboard,desk,cable,headphone stand,kitchen,storage,wall mount,"
                "lamp,planter,gift,gadget"
            ).split(",")
            if keyword.strip()
        ]
    )
    # Сколько случайных ключевых слов брать из пула на один запуск.
    keywords_per_run: int = field(default_factory=lambda: _int_env("KEYWORDS_PER_RUN", 4))

    # Ключевые слова для Printables. Если PRINTABLES_KEYWORDS пуст,
    # парсер использует общий список makerworld_keywords.
    printables_keywords: List[str] = field(
        default_factory=lambda: [
            keyword.strip().lower()
            for keyword in os.getenv("PRINTABLES_KEYWORDS", "").split(",")
            if keyword.strip()
        ]
    )

    # Proxy разделён по назначению, чтобы LLM/Telegram не уходили в прокси парсера.
    # SCRAPER_PROXY — только для парсинга площадок.
    # Обратная совместимость: если SCRAPER_PROXY не задан, берём старые HTTP(S)_PROXY.
    scraper_proxy: Optional[str] = field(
        default_factory=lambda: (
            os.getenv("SCRAPER_PROXY", "").strip()
            or os.getenv("HTTPS_PROXY", "").strip()
            or os.getenv("HTTP_PROXY", "").strip()
            or None
        )
    )
    # LLM_PROXY и TELEGRAM_PROXY по умолчанию пустые => запросы напрямую.
    llm_proxy: Optional[str] = field(default_factory=lambda: os.getenv("LLM_PROXY", "").strip() or None)
    telegram_proxy: Optional[str] = field(default_factory=lambda: os.getenv("TELEGRAM_PROXY", "").strip() or None)

    # API ключи для площадок. Оставлены для будущей официальной API-интеграции.
    makerworld_api_key: Optional[str] = field(default_factory=lambda: os.getenv("MAKERWORLD_API_KEY", None) or None)
    thingiverse_api_key: Optional[str] = field(default_factory=lambda: os.getenv("THINGIVERSE_API_KEY", None) or None)
    grabcad_api_key: Optional[str] = field(default_factory=lambda: os.getenv("GRABCAD_API_KEY", None) or None)

    # LLM API
    llm_base_url: str = field(
        default_factory=lambda: (
            os.getenv("LLM_BASE_URL", "").strip()
            or "https://api.openai.com/v1"
        )
    )
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", "").strip())
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "").strip() or "gpt-4o-mini")
    llm_fallback_model: str = field(
        default_factory=lambda: os.getenv("LLM_FALLBACK_MODEL", "").strip() or "gemini-3.1-flash-lite"
    )
    llm_max_tokens: int = field(default_factory=lambda: _int_env("LLM_MAX_TOKENS", 1000))
    llm_temperature: float = field(default_factory=lambda: _float_env("LLM_TEMPERATURE", 0.7))

    # Telegram
    telegram_bot_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", "").strip())
    telegram_chat_id: str = field(default_factory=lambda: os.getenv("TELEGRAM_CHAT_ID", "").strip())

    # Отладка
    debug: bool = field(default_factory=lambda: _bool_env("DEBUG", False))
    headless: bool = field(default_factory=lambda: _bool_env("HEADLESS", True))

    @property
    def http_proxy(self) -> Optional[str]:
        """Устаревший alias: весь трафик парсера теперь в scraper_proxy."""
        return self.scraper_proxy

    @property
    def https_proxy(self) -> Optional[str]:
        """Устаревший alias: весь трафик парсера теперь в scraper_proxy."""
        return self.scraper_proxy

    @property
    def is_configured(self) -> bool:
        """Проверяет, что все необходимые переменные настроены."""
        return bool(
            self.llm_api_key
            and self.llm_base_url
            and self.llm_model
            and self.telegram_bot_token
            and self.telegram_chat_id
        )


def load_config() -> Config:
    """Создает экземпляр конфигурации из переменных окружения."""
    return Config()
