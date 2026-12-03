#!/usr/bin/env python3
"""
Парсер Printables через официальный внутренний GraphQL API.

Использует curl_cffi с TLS-отпечатком Chrome и SCRAPER_PROXY.
HTML-страницы и Playwright не нужны: API отдаёт готовый JSON.
Поиск идёт по ключевым словам PRINTABLES_KEYWORDS (или общему списку
MAKERWORLD_KEYWORDS), результат дедуплицируется по id модели до LLM.
"""

import logging
import random
from typing import List, Optional

from .base import ModelItem, Scraper
from config import Config

logger = logging.getLogger(__name__)


class PrintablesScraper(Scraper):
    """Парсер printables.com через GraphQL API."""

    NAME = "Printables"
    PREFER_CURL_CFFI = True

    API_URL = "https://api.printables.com/graphql/"
    MODEL_URL_TEMPLATE = "https://www.printables.com/model/{id}-{slug}"
    MEDIA_URL_TEMPLATE = "https://media.printables.com/{file_path}"

    SEARCH_QUERY = """
    query SearchPrints($query: String!, $limit: Int!, $offset: Int!) {
      searchPrints2(query: $query, limit: $limit, offset: $offset) {
        items {
          id
          name
          slug
          likesCount
          downloadCount
          makesCount
          images { filePath }
        }
      }
    }
    """

    def __init__(self, config: Config):
        super().__init__(config)
        self.last_keywords: List[str] = []

    @staticmethod
    def _as_int(value) -> int:
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    def _headers(self) -> dict:
        headers = self._get_default_headers()
        headers.update({
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Origin": "https://www.printables.com",
            "Referer": "https://www.printables.com/",
        })
        return headers

    def _parse_item(self, item: dict, keyword: str) -> Optional[ModelItem]:
        """Преобразует один элемент items в ModelItem."""
        model_id = item.get("id")
        if not model_id:
            return None

        name = str(item.get("name") or "").strip() or f"Printables model {model_id}"
        slug = str(item.get("slug") or "").strip()

        url = self.MODEL_URL_TEMPLATE.format(id=model_id, slug=slug or "model")

        images = item.get("images") or []
        preview_url = None
        if isinstance(images, list) and images:
            first = images[0] if isinstance(images[0], dict) else {}
            file_path = str(first.get("filePath") or "").strip()
            if file_path:
                preview_url = self.MEDIA_URL_TEMPLATE.format(file_path=file_path)

        likes = self._as_int(item.get("likesCount"))
        downloads = self._as_int(item.get("downloadCount"))
        makes = self._as_int(item.get("makesCount"))

        description = (
            f"Поисковый запрос: {keyword}. "
            f"Метрики Printables: лайки {likes}, скачивания {downloads}, "
            f"печати (makes) {makes}."
        )

        return ModelItem(
            title=name,
            url=url,
            description=description,
            tags=[],
            preview_url=preview_url,
            source=self.NAME,
            likes=likes,
            downloads=downloads,
            prints=makes,
        )

    async def _fetch_keyword(self, keyword: str) -> List[ModelItem]:
        """Один GraphQL-запрос по ключевому слову."""
        payload = {
            "query": self.SEARCH_QUERY,
            "variables": {"query": keyword, "limit": 10, "offset": 0},
        }
        response = await self._curl_cffi_post(self.API_URL, json_body=payload, headers=self._headers())
        if response is None:
            logger.error(f"Printables keyword='{keyword}': API недоступен")
            return []

        status = getattr(response, "status_code", None)
        if status != 200:
            logger.error(
                f"Printables keyword='{keyword}': HTTP {status}: "
                f"{(response.text or '')[:200]}"
            )
            return []

        try:
            body = response.json()
        except Exception as e:
            logger.error(
                f"Printables keyword='{keyword}': JSON не разобран: "
                f"{type(e).__name__}: {e}"
            )
            return []

        if not isinstance(body, dict):
            logger.error(f"Printables keyword='{keyword}': неожиданный формат ответа")
            return []

        if body.get("errors"):
            logger.error(
                f"Printables keyword='{keyword}': GraphQL errors: "
                f"{str(body['errors'])[:300]}"
            )
            return []

        items = ((body.get("data") or {}).get("searchPrints2") or {}).get("items")
        if not isinstance(items, list):
            logger.error(f"Printables keyword='{keyword}': в ответе нет items")
            return []

        models = []
        seen_ids = set()
        for item in items:
            if not isinstance(item, dict):
                continue
            model_id = item.get("id")
            if not model_id or model_id in seen_ids:
                continue
            seen_ids.add(model_id)

            model = self._parse_item(item, keyword)
            if model:
                models.append(model)

        logger.info(f"Printables keyword='{keyword}': {len(models)} моделей")
        return models

    async def scrape(self) -> List[ModelItem]:
        """Ищет модели по ключевым словам и убирает дубликаты по id."""
        keywords = list(dict.fromkeys(self.config.printables_keywords or []))
        if not keywords:
            keywords = list(dict.fromkeys(self.config.makerworld_keywords or []))
        if not keywords:
            keywords = ["organizer", "holder"]

        # Ротация: каждый запуск — случайные KEYWORDS_PER_RUN слов из пула.
        k = max(1, min(self.config.keywords_per_run, len(keywords)))
        keywords = random.sample(keywords, k)
        self.last_keywords = list(keywords)
        logger.info(f"Printables: ключевые слова на этот запуск: {', '.join(keywords)}")

        per_keyword: List[List[ModelItem]] = []
        for keyword in keywords:
            models = await self._fetch_keyword(keyword)
            if models:
                per_keyword.append(models)

        if not per_keyword:
            logger.warning("Printables: ни один keyword не вернул моделей")
            return []

        # Round-robin: по одной модели из каждого keyword, чтобы в топ
        # не попали 5 однотипных органайзеров подряд.
        result: List[ModelItem] = []
        seen_urls = set()
        max_len = max(len(models) for models in per_keyword)

        for index in range(max_len):
            for models in per_keyword:
                if index >= len(models):
                    continue
                model = models[index]
                if model.url in seen_urls:
                    continue
                seen_urls.add(model.url)
                result.append(model)

        logger.info(
            f"Printables: {len(result)} уникальных моделей после дедупликации "
            f"по {len(per_keyword)} keyword"
        )
        return result
