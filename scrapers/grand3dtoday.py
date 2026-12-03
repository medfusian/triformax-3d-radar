#!/usr/bin/env python3
"""
Парсер для 3DToday.ru
Раздел бесплатных 3D-моделей (авто, инструменты, быт)
"""

import logging
from typing import List, Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from .base import ModelItem, Scraper
from config import Config

logger = logging.getLogger(__name__)


class Grand3dtodayScraper(Scraper):
    """Парсер для 3dtoday.ru"""

    NAME = "3DToday"

    # Разделы сайта
    SECTIONS = {
        "auto": "https://3dtoday.ru/free/auto/",
        "tools": "https://3dtoday.ru/free/tools/",
        "household": "https://3dtoday.ru/free/household/",  # быт
    }

    async def scrape(self) -> List[ModelItem]:
        """Собирает модели со всех разделов 3DToday."""
        models = []

        async with httpx.AsyncClient(**self._get_httpx_kwargs()) as client:
            for section_name, url in self.SECTIONS.items():
                try:
                    section_models = await self._scrape_section(client, section_name, url)
                    models.extend(section_models)
                    logger.info(f"{self.NAME} ({section_name}): {len(section_models)} моделей")
                except Exception as e:
                    logger.error(f"Ошибка парсинга раздела {section_name}: {e}")

        return models

    async def _scrape_section(self, client: httpx.AsyncClient, section: str, url: str) -> List[ModelItem]:
        """Собирает модели из одного раздела."""
        models = []

        response = await self._make_request(client, url)
        if response is None or self._is_blocked(response):
            return models

        soup = BeautifulSoup(response.text, "lxml")

        # Ищем сетку/список моделей; ссылки могут быть относительными.
        model_links = soup.select('a[href*="/model/"]:not([href*="#"]), a[itemprop="url"], .item a.href')

        seen_urls = set()
        for link in model_links:
            href = link.get('href', '')
            if not href:
                continue
            model_url = urljoin(url, href)
            if '3dtoday.ru' not in model_url:
                continue
            if model_url not in seen_urls:
                seen_urls.add(model_url)

        for model_url in list(seen_urls)[:15]:
            try:
                model = await self._parse_model(client, model_url, section)
                if model:
                    models.append(model)
            except Exception as e:
                logger.debug(f"Ошибка парсинга модели {model_url}: {e}")

        return models

    async def _parse_model(self, client: httpx.AsyncClient, url: str, section: str) -> Optional[ModelItem]:
        """Парсит отдельную модель."""
        response = await self._make_request(client, url)
        if response is None or self._is_blocked(response):
            return None

        soup = BeautifulSoup(response.text, "lxml")

        # Заголовок
        title_elem = soup.select_one('h1[itemprop="name"], h1.title, h1')
        title = title_elem.get_text(strip=True) if title_elem else "Без названия"

        # Описание
        desc_elem = soup.select_one('div[itemprop="description"], div.description, .post-content')
        description = desc_elem.get_text(strip=True) if desc_elem else ""

        # Теги
        tags = []
        for tag_elem in soup.select('a.tag, span.tag, .tags a'):
            tag_text = tag_elem.get_text(strip=True).lower()
            if tag_text and len(tag_text) > 2:
                tags.append(tag_text)

        if section:
            tags.append(section)

        # Превью-картинка
        preview_url = None
        img_elem = soup.select_one('meta[property="og:image"], meta[property="og:image:url"]')
        if img_elem:
            preview_url = img_elem.get('content')

        if not preview_url:
            img_elem = soup.select_one('img.post-thumbnail, img.thumbnail, .featured-image img')
            if img_elem:
                preview_url = img_elem.get('src')

        if preview_url:
            preview_url = urljoin(url, preview_url)

        # Лайки/скачивания
        likes = 0
        for stat_elem in soup.select('.stats a, .metrics a, .download-count'):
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
