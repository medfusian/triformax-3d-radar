#!/usr/bin/env python3
"""
Альтернативные источники данных для парсинга 3D-моделей

Этот файл содержит URL и методы для получения данных,
которые обычно работают без Cloudflare защиты:
- RSS ленты
- Публичные JSON API
- Готовые кэши
"""

import logging
from typing import List
from urllib.parse import urljoin

from .base import ModelItem

logger = logging.getLogger(__name__)

# RSS ленты и публичные API (работают без Cloudflare)
FALLBACK_SOURCES = {
    # Thingiverse через RSS (иногда работает)
    "thingiverse_rss": {
        "url": "https://www.thingiverse.com/feed",
        "type": "rss",
        "categories": ["car-parts", "tools", "gadgets"],
    },

    # Printables.com (меньше защиты)
    "printables": {
        "api_url": "https://api.printables.com/models.json",
        "type": "json_api",
        "params": {
            "sort": "latest",
            "tags": "car,automotive,vehicle",
            "limit": 10,
        },
    },

    # MyMiniFactory API
    "myminifactory": {
        "api_url": "https://myminifactory.com/api/v1/models.json",
        "type": "json_api",
        "params": {
            "page": 1,
            "per_page": 20,
        },
    },

    # Reddit 3DPrinting (через RSS)
    "reddit_3dprinting": {
        "url": "https://www.reddit.com/r/3Dprinting/.rss",
        "type": "rss",
        "search": "free model",
    },
}

# Заглушка-данные для тестирования (когда нет доступа к источникам)
TEST_MODELS = [
    {
        "title": "Кронштейн для держателя смартфона в подлокотник автомобиля",
        "url": "https://example.com/model/1",
        "description": "Прочный кронштейн для удобного держания смартфона во время поездки. Работает с большинством авто.",
        "tags": ["car", "phone-mount", "holder", "vehicle-accessories", "fdm"],
        "preview_url": "https://example.com/preview1.jpg",
        "download_url": "https://example.com/download1.stl",
        "source": "MakerWorld",
        "likes": 150,
    },
    {
        "title": "Органайзер для инструмента на стену",
        "url": "https://example.com/model/2",
        "description": "Модульный органайзер для систематизации инструментов на стене или столе. Легко собирается по мере необходимости.",
        "tags": ["tool", "organizer", "workplace", "wall-mount", "fdm"],
        "preview_url": "https://example.com/preview2.jpg",
        "download_url": "https://example.com/download2.stl",
        "source": "Cults3D",
        "likes": 200,
    },
    {
        "title": "Подушка для ноутбуки с вентиляцией",
        "url": "https://example.com/model/3",
        "description": "Поддержка для ноутбука с вентиляционными отверстиями для лучшего охлаждения. Регулируемая высота и угол наклона.",
        "tags": ["laptop", "support", "cooling", "accessories", "fdm"],
        "preview_url": "https://example.com/preview3.jpg",
        "source": "Thingiverse",
        "likes": 80,
    },
]


def get_test_models() -> List[ModelItem]:
    """Возвращает список тестовых моделей для проверки системы. Не использовать в production."""
    return [ModelItem(**data) for data in TEST_MODELS]


def _safe_text(value, default="") -> str:
    if value is None:
        return default
    return str(value)


def _safe_tags(value) -> list:
    if isinstance(value, list):
        return [str(x) for x in value if x is not None][:10]
    if isinstance(value, str):
        return [x.strip() for x in value.split(",") if x.strip()][:10]
    return []


async def scrape_from_api_source(source_name: str, config) -> List[ModelItem]:
    """
    Парсит данные из альтернативного источника (API/RSS).

    Args:
        source_name: Название источника из FALLBACK_SOURCES
        config: Конфигурация

    Returns:
        Список найденных моделей
    """
    import httpx

    models = []

    if source_name not in FALLBACK_SOURCES:
        logger.warning(f"Неизвестный источник: {source_name}")
        return models

    source = FALLBACK_SOURCES[source_name]

    # httpx принимает `proxy`, `trust_env`; для socks нужен httpx[socks].
    proxy = getattr(config, "https_proxy", None) or getattr(config, "http_proxy", None) or None
    client_kwargs = {
        "timeout": config.request_timeout,
        "follow_redirects": True,
        "trust_env": True,
    }
    if proxy:
        client_kwargs["proxy"] = proxy

    async with httpx.AsyncClient(**client_kwargs) as client:
        headers = {
            "User-Agent": config.user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        }

        try:
            if source["type"] == "json_api":
                # JSON API запрос
                url = source["api_url"]
                params = source.get("params", {})

                response = await client.get(url, params=params, headers=headers)

                if response.status_code == 200:
                    data = response.json()

                    # Обрабатываем данные в зависимости от формата API
                    if isinstance(data, dict) and "results" in data:
                        items = data["results"]
                    elif isinstance(data, list):
                        items = data
                    else:
                        items = [data]

                    if not isinstance(items, list):
                        items = [items]

                    for item in items[:15]:
                        if not isinstance(item, dict):
                            continue
                        model = ModelItem(
                            title=_safe_text(item.get("title", item.get("name", "Без названия")), "Без названия"),
                            url=_safe_text(item.get("url", item.get("detail", ""))),
                            description=_safe_text(item.get("description", ""))[:500],
                            tags=_safe_tags(item.get("tags", [])),
                            preview_url=item.get("image_url") or item.get("preview_url"),
                            download_url=item.get("download_url"),
                            source=source_name.title(),
                            likes=item.get("likes", 0) or 0,
                        )
                        if model.url:
                            models.append(model)

            elif source["type"] == "rss":
                # RSS парсинг (требует lxml)
                from bs4 import BeautifulSoup

                response = await client.get(source["url"], headers=headers)

                if response.status_code == 200:
                    soup = BeautifulSoup(response.text, "lxml-xml")

                    for item in soup.select("item")[:15]:
                        title_elem = item.select_one("title")
                        link_elem = item.select_one("link")
                        desc_elem = item.select_one("description")

                        if link_elem:
                            link = link_elem.get_text(strip=True)
                            model = ModelItem(
                                title=title_elem.get_text(strip=True) if title_elem else "Без названия",
                                url=urljoin(source["url"], link),
                                description=desc_elem.get_text(strip=True) if desc_elem else "",
                                tags=["rss", "free"],
                                source="RSS",
                                likes=0,
                            )
                            models.append(model)

        except Exception as e:
            logger.error(f"Ошибка парсинга {source_name}: {e}")

    return models


async def scrape_all_fallback_sources(config) -> List[ModelItem]:
    """Парсит данные из всех альтернативных источников."""
    all_models = []

    for source_name in FALLBACK_SOURCES:
        try:
            models = await scrape_from_api_source(source_name, config)
            all_models.extend(models)
            logger.info(f"{source_name}: {len(models)} моделей")
        except Exception as e:
            logger.error(f"Ошибка с {source_name}: {e}")

    return all_models
