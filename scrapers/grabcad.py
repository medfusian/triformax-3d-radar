#!/usr/bin/env python3
"""
Парсер для GrabCAD
Библиотека CAD-моделей (поиск по автодеталям, кронштейнам, аксессуарам)
"""

import logging
from typing import List, Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from .base import ModelItem, Scraper
from config import Config

logger = logging.getLogger(__name__)


class GrabCADScraper(Scraper):
    """Парсер для GrabCAD.com"""

    NAME = "GrabCAD"

    # Поисковые запросы
    SEARCH_QUERIES = [
        "car+part+holder",  # Держатели авто
        "mount+bracket",    # Кронштейны
        "organizer+tool",   # Органайзеры для инструмента
        "adapter+accessory",
        "car+clip+free",
        "dashboard+holder",  # Держатели для приборов
        "phone+mount+car",
    ]

    async def scrape(self) -> List[ModelItem]:
        """Собирает модели с GrabCAD."""
        models = []

        async with httpx.AsyncClient(**self._get_httpx_kwargs()) as client:
            for query in self.SEARCH_QUERIES:
                try:
                    query_models = await self._scrape_search(client, query)
                    models.extend(query_models)
                    logger.info(f"{self.NAME} (query='{query}'): {len(query_models)} моделей")
                except Exception as e:
                    logger.error(f"Ошибка поиска '{query}': {e}")

        return models

    async def _scrape_search(self, client: httpx.AsyncClient, query: str) -> List[ModelItem]:
        """Собирает модели по поисковому запросу."""
        models = []

        url = f"https://grabcad.com/library?search={query}&sort=popular"

        response = await self._make_request(client, url)
        if response is None or self._is_blocked(response):
            return models

        soup = BeautifulSoup(response.text, "lxml")

        # Ссылки на модели могут быть относительными `/library/models/...`.
        model_links = soup.select('a[href^="/library/models/"]:not([href*="#"]), a[href*="grabcad.com/library/models/"]:not([href*="#"]), a.model-link')

        seen_urls = set()
        for link in model_links:
            href = link.get('href', '')
            if not href:
                continue
            model_url = urljoin("https://grabcad.com", href)
            if '/library/models/' not in model_url:
                continue
            if model_url not in seen_urls:
                seen_urls.add(model_url)

        for model_url in list(seen_urls)[:15]:
            try:
                model = await self._parse_model(client, model_url)
                if model:
                    models.append(model)
            except Exception as e:
                logger.debug(f"Ошибка парсинга модели {model_url}: {e}")

        return models

    async def _parse_model(self, client: httpx.AsyncClient, url: str) -> Optional[ModelItem]:
        """Парсит отдельную модель."""
        response = await self._make_request(client, url)
        if response is None or self._is_blocked(response):
            return None

        soup = BeautifulSoup(response.text, "lxml")

        # Заголовок
        title_elem = soup.select_one('h1[itemprop="name"], h1.title, h1')
        title = title_elem.get_text(strip=True) if title_elem else "Без названия"

        # Описание
        desc_elem = soup.select_one('div[itemprop="description"], .description, .model-description')
        description = desc_elem.get_text(strip=True) if desc_elem else ""

        # Теги
        tags = []
        for tag_elem in soup.select('a.tag, .tags a, [itemprop="keywords"]'):
            tag_text = tag_elem.get_text(strip=True).lower()
            if tag_text and len(tag_text) > 2:
                tags.append(tag_text)

        # Превью-картинка
        preview_url = None
        img_elem = soup.select_one('meta[property="og:image"], meta[property="og:image:url"]')
        if img_elem:
            preview_url = img_elem.get('content')

        if not preview_url:
            img_elem = soup.select_one('img.preview-image, img[alt="Preview"], .model-viewer img')
            if img_elem:
                preview_url = img_elem.get('src')

        if preview_url:
            preview_url = urljoin(url, preview_url)

        # Лайки/скачивания
        likes = 0
        for stat_elem in soup.select('.stats a, .likes a, .downloads a'):
            text = stat_elem.get_text(strip=True)
            if text.isdigit():
                likes = int(text)
                break

        # Ищем формат файлов (STL, STEP)
        file_formats = []
        for file_elem in soup.select('a[href*=".stl"], a[href*=".step"], a[href*=".step214"]'):
            href = file_elem.get('href', '')
            if '.stl' in href:
                file_formats.append('stl')
            elif '.step' in href:
                file_formats.append('step')

        # Кнопка загрузки
        download_url = None
        for link in soup.select('a[href*="download"], a[download]'):
            href = link.get('href', '')
            if href:
                download_url = urljoin(url, href)
                break

        # Маркируем формат файлов в теги
        file_formats = list(set(file_formats))
        if file_formats:
            tags.extend(file_formats)

        return ModelItem(
            title=title,
            url=url,
            description=description,
            tags=tags,
            preview_url=preview_url,
            download_url=download_url,
            source=self.NAME,
            likes=likes,
        )
