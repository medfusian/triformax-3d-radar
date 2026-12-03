#!/usr/bin/env python3
"""
Парсер для Thingiverse
Категория Car Parts (category_id=156) и популярные практичные модели (Tools, Household, Gadgets)
"""

import logging
from typing import List, Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from .base import ModelItem, Scraper
from config import Config

logger = logging.getLogger(__name__)


class ThingiverseScraper(Scraper):
    """Парсер для Thingiverse.com"""

    NAME = "Thingiverse"

    # URL RSS/страницы для категорий
    CATEGORY_URLS = {
        "car_parts": "https://www.thingiverse.com/car-parts/popular",
        "tools": "https://www.thingiverse.com/category/156/collections",  # Tools
        "household": "https://www.thingiverse.com/household/popular",
        "gadgets": "https://www.thingiverse.com/gadgets/popular",
    }

    async def scrape(self) -> List[ModelItem]:
        """Собирает модели со всех категорий Thingiverse."""
        models = []

        async with httpx.AsyncClient(**self._get_httpx_kwargs()) as client:
            for category_name, url in self.CATEGORY_URLS.items():
                try:
                    category_models = await self._scrape_category(client, category_name, url)
                    models.extend(category_models)
                    logger.info(f"{self.NAME} ({category_name}): {len(category_models)} моделей")
                except Exception as e:
                    logger.error(f"Ошибка парсинга категории {category_name}: {e}")

        return models

    async def _scrape_category(self, client: httpx.AsyncClient, category: str, url: str) -> List[ModelItem]:
        """Собирает модели из одной категории."""
        models = []

        response = await self._make_request(client, url)
        if response is None or self._is_blocked(response):
            return models

        soup = BeautifulSoup(response.text, "lxml")

        # Современный Thingiverse использует /thing:12345, старые ссылки /items/...
        model_links = soup.select(
            'a[href^="https://www.thingiverse.com/thing:"], '
            'a[href^="/thing:"], '
            'a[href^="https://www.thingiverse.com/items/"], '
            'a[href^="/items/"], '
            'a[itemprop="url"]'
        )

        seen_urls = set()
        for link in model_links:
            href = link.get('href', '')
            if not href:
                continue
            model_url = urljoin("https://www.thingiverse.com", href)
            if not model_url.startswith("https://www.thingiverse.com/"):
                continue
            if not ("/thing:" in model_url or "/items/" in model_url):
                continue
            if model_url in seen_urls:
                continue
            seen_urls.add(model_url)

        for model_url in list(seen_urls)[:15]:
            try:
                model = await self._parse_model(client, model_url, category)
                if model:
                    models.append(model)
            except Exception as e:
                logger.debug(f"Ошибка парсинга модели {model_url}: {e}")

        return models

    async def _parse_model(self, client: httpx.AsyncClient, url: str, category: str) -> Optional[ModelItem]:
        """Парсит отдельную модель."""
        response = await self._make_request(client, url)
        if response is None or self._is_blocked(response):
            return None

        soup = BeautifulSoup(response.text, "lxml")

        # Заголовок
        title_elem = soup.select_one('h1[itemprop="name"], h1.title, h1')
        title = title_elem.get_text(strip=True) if title_elem else "Без названия"

        # Описание
        desc_elem = soup.select_one('div[itemprop="description"], div.description, .description')
        description = desc_elem.get_text(strip=True) if desc_elem else ""

        # Теги
        tags = []
        for tag_elem in soup.select('a.tags-field, span.tag, a[rel="tag"]'):
            tag_text = tag_elem.get_text(strip=True).lower()
            if tag_text and len(tag_text) > 2 and tag_text not in ['tags', 'tag']:
                tags.append(tag_text)

        if category:
            tags.append(category)

        # Превью-картинка
        preview_url = None
        img_elem = soup.select_one('meta[property="og:image"], meta[property="og:image:url"]')
        if img_elem:
            preview_url = img_elem.get('content')

        if not preview_url:
            img_elem = soup.select_one('img.preview-image, img[alt="Preview"], .img-fluid img')
            if img_elem:
                preview_url = img_elem.get('src')

        if preview_url:
            preview_url = urljoin(url, preview_url)

        # Лайки/скачивания
        likes = 0
        for stat_elem in soup.select('strong.likes, .like-count, span[title*="like"], div.stat-item'):
            text = stat_elem.get_text(strip=True)
            if text.isdigit():
                likes = int(text)
                break

        return ModelItem(
            title=title,
            url=url,
            description=description,
            tags=tags,
            preview_url=preview_url,
            source=self.NAME,
            likes=likes,
        )
