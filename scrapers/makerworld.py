#!/usr/bin/env python3
"""
Парсер MakerWorld через внутренний JSON API.

Использует curl_cffi с TLS-отпечатком Chrome и SCRAPER_PROXY.
HTML-страницы и Playwright не нужны: API отдаёт готовый JSON.
Поиск идёт по ключевым словам MAKERWORLD_KEYWORDS, результат
дедуплицируется по id модели до отправки в LLM.
"""

import logging
import random
from typing import List, Optional
from urllib.parse import quote

from .base import ModelItem, Scraper
from config import Config

logger = logging.getLogger(__name__)


class MakerWorldScraper(Scraper):
    """Парсер MakerWorld.com через search-service API."""

    NAME = "MakerWorld"
    PREFER_CURL_CFFI = True

    API_BASE = "https://makerworld.com/api/v1/search-service/select/design2"
    MODEL_URL_TEMPLATE = "https://makerworld.com/en/models/{id}"

    def __init__(self, config: Config):
        super().__init__(config)
        self.last_keywords: List[str] = []

    @staticmethod
    def _as_int(value) -> int:
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _clean_cover(value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        value = str(value).strip()
        if value.startswith("//"):
            return "https:" + value
        return value or None

    def _api_url(self, keyword: Optional[str]) -> str:
        query = "categories=&orderBy=hotScore&limit=10&offset=0"
        if keyword:
            query += f"&keyword={quote(keyword, safe='')}"
        return f"{self.API_BASE}?{query}"

    def _parse_hit(self, hit: dict, keyword: Optional[str]) -> Optional[ModelItem]:
        """Преобразует один элемент hits в ModelItem."""
        model_id = hit.get("id")
        if not model_id:
            return None

        title = (
            str(hit.get("titleTranslated") or "").strip()
            or str(hit.get("title") or "").strip()
            or f"MakerWorld model {model_id}"
        )

        cover = self._clean_cover(
            hit.get("cover") or hit.get("coverPortrait") or hit.get("coverLandscape")
        )

        tags = [
            str(tag).strip()
            for tag in (hit.get("tags") or [])
            if str(tag).strip()
        ][:12]

        creator = ""
        creator_data = hit.get("designCreator")
        if isinstance(creator_data, dict):
            creator = str(creator_data.get("name") or "").strip()

        likes = self._as_int(hit.get("likeCount"))
        downloads = self._as_int(hit.get("downloadCount"))
        prints = self._as_int(hit.get("printCount"))
        collections = self._as_int(hit.get("collectionCount"))

        description_parts = []
        if keyword:
            description_parts.append(f"Поисковый запрос: {keyword}.")
        if creator:
            description_parts.append(f"Автор: {creator}.")
        if tags:
            description_parts.append(f"Теги: {', '.join(tags)}.")
        description_parts.append(
            f"Метрики MakerWorld: лайки {likes}, скачивания {downloads}, "
            f"печати {prints}, коллекции {collections}."
        )

        return ModelItem(
            title=title,
            url=self.MODEL_URL_TEMPLATE.format(id=model_id),
            description=" ".join(description_parts),
            tags=tags,
            preview_url=cover,
            source=self.NAME,
            likes=likes,
            downloads=downloads,
            prints=prints,
            collections=collections,
        )

    async def _fetch_keyword(self, keyword: Optional[str], headers: dict) -> List[ModelItem]:
        """Один запрос к API по ключевому слову."""
        response = await self._curl_cffi_get(self._api_url(keyword), headers=headers)
        if response is None:
            logger.error(f"MakerWorld keyword='{keyword}': API недоступен")
            return []

        status = getattr(response, "status_code", None)
        if status != 200:
            logger.error(
                f"MakerWorld keyword='{keyword}': HTTP {status}: "
                f"{(response.text or '')[:200]}"
            )
            return []

        try:
            payload = response.json()
        except Exception as e:
            logger.error(
                f"MakerWorld keyword='{keyword}': JSON не разобран: "
                f"{type(e).__name__}: {e}"
            )
            return []

        hits = payload.get("hits") if isinstance(payload, dict) else None
        if not isinstance(hits, list):
            logger.error(f"MakerWorld keyword='{keyword}': в ответе нет hits")
            return []

        models = []
        seen_in_response = set()
        for hit in hits:
            if not isinstance(hit, dict):
                continue
            model_id = hit.get("id")
            if not model_id or model_id in seen_in_response:
                continue
            seen_in_response.add(model_id)

            model = self._parse_hit(hit, keyword)
            if model:
                models.append(model)

        logger.info(f"MakerWorld keyword='{keyword}': {len(models)} моделей")
        return models

    async def scrape(self) -> List[ModelItem]:
        """Ищет модели по ключевым словам и убирает дубликаты по id."""
        headers = self._get_default_headers()
        headers.update({
            "Accept": "application/json",
            "Referer": "https://makerworld.com/",
        })

        keywords = list(dict.fromkeys(self.config.makerworld_keywords or []))
        if not keywords:
            keywords = [None]
        else:
            # Ротация: каждый запуск — случайные KEYWORDS_PER_RUN слов из пула.
            k = max(1, min(self.config.keywords_per_run, len(keywords)))
            keywords = random.sample(keywords, k)
            self.last_keywords = list(keywords)
            logger.info(f"MakerWorld: ключевые слова на этот запуск: {', '.join(keywords)}")

        per_keyword: List[List[ModelItem]] = []
        for keyword in keywords:
            models = await self._fetch_keyword(keyword, headers)
            if models:
                per_keyword.append(models)

        if not per_keyword:
            logger.warning("MakerWorld: ни один keyword не вернул моделей")
            return []

        # Round-robin: берём по одной модели из каждого keyword,
        # чтобы в топ не попали 5 органайзеров подряд.
        result: List[ModelItem] = []
        seen_urls = set()
        max_len = max(len(models) for models in per_keyword)

        for index in range(max_len):
            for models in per_keyword:
                if index >= len(models):
                    continue
                model = models[index]
                # URL содержит id модели, поэтому дедупликация по URL = по id.
                if model.url in seen_urls:
                    continue
                seen_urls.add(model.url)
                result.append(model)

        logger.info(
            f"MakerWorld: {len(result)} уникальных моделей после дедупликации "
            f"по {len(per_keyword)} keyword"
        )
        return result
