#!/usr/bin/env python3
"""
Парсер для Cults3D
Строго с фильтром Free, теги: car, automotive, tool, organizer, fdm
"""

import logging
from typing import List, Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from .base import ModelItem, Scraper
from config import Config

logger = logging.getLogger(__name__)


class Cults3dScraper(Scraper):
    """Парсер для Cults3D.com"""

    NAME = "Cults3D"

    # URL для поиска бесплатных моделей с нужными тегами
    SEARCH_URLS = [
        "https://cults3d.com/en/free-models?categories=1&tags=car",  # Авто
        "https://cults3d.com/en/free-models?categories=1&tags=automotive",
        "https://cults3d.com/en/free-models?categories=1&tags=tool",  # Инструменты
        "https://cults3d.com/en/free-models?categories=1&tags=organizer",
        "https://cults3d.com/en/free-models?categories=1&tags=fdm",
    ]

    async def scrape(self) -> List[ModelItem]:
        """Собирает модели со всех поисковых запросов Cults3D."""
        models = []

        async with httpx.AsyncClient(**self._get_httpx_kwargs()) as client:
            for search_url in self.SEARCH_URLS:
                try:
                    search_models = await self._scrape_search(client, search_url)
                    models.extend(search_models)
                    logger.info(f"{self.NAME}: {len(search_models)} моделей")
                except Exception as e:
                    logger.error(f"Ошибка парсинга поискового запроса: {e}")

        return models

    async def _scrape_search(self, client: httpx.AsyncClient, url: str) -> List[ModelItem]:
        """Собирает модели из поисковой выдачи."""
        models = []

        response = await self._make_request(client, url)
        if response is None or self._is_blocked(response):
            return models

        soup = BeautifulSoup(response.text, "lxml")

        # Ищем сетку моделей (Cults3D использует card-структуру)
        model_cards = soup.select('div.card-body, .product-card, .model-item')

        for card in model_cards[:15]:
            try:
                link_elem = card.select_one('a[href^="/en/3d-model/"]') or card.select_one('a[href*="/en/3d-model/"]')
                if not link_elem:
                    continue

                model_url = link_elem.get('href')
                if not model_url:
                    continue
                model_url = urljoin("https://cults3d.com", model_url)

                model = await self._parse_model(client, model_url)
                if model:
                    models.append(model)
            except Exception as e:
                logger.debug(f"Ошибка обработки карточки: {e}")

        return models

    async def _parse_model(self, client: httpx.AsyncClient, url: str) -> Optional[ModelItem]:
        """Парсит отдельную модель."""
        response = await self._make_request(client, url)
        if response is None or self._is_blocked(response):
            return None

        soup = BeautifulSoup(response.text, "lxml")

        # Проверяем, что модель бесплатная
        price_elem = soup.select_one('.price, .product-price, .model-price')
        if price_elem and '€' in price_elem.get_text():
            price_text = price_elem.get_text(strip=True)
            if '€0' in price_text or 'Free' in price_text or 'FREE' in price_text:
                pass  # Бесплатная
            else:
                logger.debug(f"Модель платная, пропускаем: {url}")
                return None

        # Заголовок
        title_elem = soup.select_one('h1[itemprop="name"], h1.title, h1')
        title = title_elem.get_text(strip=True) if title_elem else "Без названия"

        # Описание
        desc_elem = soup.select_one('div[itemprop="description"], .description, .product-description')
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
            img_elem = soup.select_one('img.preview-image, img[alt="Preview"], .gallery img:first-child')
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

        # Ищем кнопку загрузки для получения download_url
        download_url = None
        download_btn = soup.select_one('a[href*="download"], a[download]')
        if download_btn:
            href = download_btn.get('href')
            if href:
                download_url = urljoin(url, href)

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
