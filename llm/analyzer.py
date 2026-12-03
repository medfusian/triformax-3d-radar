#!/usr/bin/env python3
"""
LLM-анализатор для фильтрации моделей
"""

import json
import logging
import re
from typing import Optional, Dict, Any

import httpx
import openai
from loguru import logger as loguru_logger
from openai import AsyncOpenAI

from .base import LLMAnalysis
from scrapers.base import ModelItem

logger = logging.getLogger(__name__)

# Системный промт для анализа
SYSTEM_PROMPT = """
Ты — коммерческий аналитик 3D-печати на заказ. Отбираешь только те бесплатные модели, которые можно напечатать на открытом FDM-принтере со столом 180×180×180 мм и выгодно продать в Беларуси.

1. Оборудование (жёсткий стоп-фильтр):
- Только открытый FDM-принтер, стол 180×180×180 мм, материалы PLA / PETG / TPU.
- Сразу approved: false, если модель: XXL или крупногабаритная; не влезает на стол 180×180×180 даже по частям; требует фотополимерной смолы; требует ABS/ASA/нейлона/поликарбоната или закрытой термокамеры; требует сложной многодетальной сборки из десятков деталей; требует многочасовой печати (ориентировочно больше 12–15 часов) или обильных сложных поддержек.
- Если есть сомнение, что модель напечатается на 180×180×180 без переделки — отклоняй.

2. Маржинальность и сезонность (главный фильтр):
- Стоп-лист, сразу approved: false: дешёвые плоские безделушки — подарочные бирки, простые брелоки, базовые ёлочные шарики без дизайна, магниты, мелкие фигурки, тестовые модели, мелкие заглушки и клипсы, обычные подставки под телефон без уникальной функции.
- Сезонные и подарочные товары НЕ запрещены. Если товар выглядит премиально, имеет высокую воспринимаемую ценность, хорошую маржу и реальный сезонный спрос — его можно одобрять при score >= 8. Примеры: стильный праздничный декор, оригинальный подарок, качественный тематический набор, сезонный органайзер или аксессуар.
- Цель: прикладные вещи с понятной болью и высокой воспринимаемой ценностью, которые реально продавать по адекватной рыночной цене (см. раздел 4): автоаксессуары (органайзеры, крепления, ремкомплекты, детали салона), держатели инструмента и АКБ, органайзеры для ящиков и рабочего стола, крепления для техники и умного дома, полезные гаджеты для дома/рабочего места, функциональный декор с практическим применением.

3. Калибровка оценки:
- Используй всю шкалу 1–10. Не ставь 9 всем подряд.
- 9–10 — только исключительные товары: широкая аудитория, простая печать, высокая цена и очевидная практическая или подарочная ценность.
- 8 — хороший товар с понятной аудиторией, адекватным временем печати и нормальной маржой.
- 6–7 — сомнительно: узкая аудитория, безликий декор без функции, крупный размер или слабая маржа.
- 1–5 — отказ.
- Если колеблешься между 8 и 9 — ставь 8. 9 допустима только для действительно исключительного товара.
- approved: true только при score >= 8, понятной целевой аудитории и адекватном времени печати. Общие, безликие, декоративные без функции и крупногабаритные модели получают максимум 6–7 и approved: false. Премиальные сезонные и подарочные товары могут получать 8+ и одобряться.

4. Оценка цены (estimated_price_byn) — реалистичный рынок Беларуси:
- Цена должна быть адекватной и конкурентной относительно пластиковых аналогов на маркетплейсах (Kufar, Wildberries, Ozon BY, AliExpress). Не завышай: завышенная цена = товар не продаётся.
- Мелкие прикладные аксессуары (скребки, простые крючки, накладки, мелкие держатели): 10–25 BYN.
- Средние полезные изделия (держатели АКБ/инструмента, автоорганайзеры, подставки): 20–45 BYN.
- Крупные/модульные наборы или сложный декор (наборы Gridfinity, комплекты из нескольких деталей): 45–90 BYN.
- Ориентируйся на нижнюю–среднюю часть диапазона, если аналог легко найти в продаже. Простой скребок за 35–50 BYN — это завышение, правильная вилка 10–25 BYN.
- В estimated_price_byn указывай вилку внутри соответствующего диапазона, например "15-20 BYN".

5. Верни строго JSON без Markdown-обёртки:
{
  "approved": true/false,
  "score": 1-10,
  "niche": "Авто / Инструмент / Декор / Быт / Гейминг",
  "estimated_price_byn": "вилка цены продажи, например 15-20 BYN",
  "summary_ru": "Что это за товар и какую задачу решает (2 предложения).",
  "why_it_sells_ru": "Для approved=true — почему купят и за счёт чего маржа. Для approved=false — краткая причина отказа (1 предложение).",
  "print_notes_ru": "Рекомендуемый пластик (PLA/PETG/TPU), нужны ли доп. комплектующие (винты, магниты, LED), ориентировочное время печати и нюансы."
}
Все строковые поля заполняй на русском языке.
"""

USER_PROMPT_TEMPLATE = """
Проанализируй следующую 3D-модель:

НАЗВАНИЕ: {title}

ОПИСАНИЕ: {description}

ТЕГИ: {tags}

ИСТОЧНИК: {source}

ЛАЙКИ: {likes}

СКАЧИВАНИЯ: {downloads}

ПЕЧАТИ: {prints}

КОЛЛЕКЦИИ: {collections}

URL: {url}
"""


# Готовый валидный ответ для оффлайн-теста пайплайна (--mock-llm).
MOCK_ANALYSIS = {
    "approved": True,
    "score": 9,
    "niche": "Авто",
    "estimated_price_byn": "45-70 BYN",
    "summary_ru": "Органайзер в подлокотник автомобиля с точными посадочными местами. Закрывает бардак в салоне и удерживает мелочи под рукой.",
    "why_it_sells_ru": "Владельцы популярных авто ищут готовое решение без колхоза, а печать из PETG обходится в несколько рублей.",
    "print_notes_ru": "PETG, 4 стенки, 25% заполнение; могут понадобиться винты М3 и двусторонний скотч.",
}


class LLMAnalyzer:
    """Анализатор моделей через LLM API."""

    def __init__(self, config):
        self.config = config
        self.client: Optional[AsyncOpenAI] = None
        self._is_gemini = "gemini" in config.llm_base_url.lower() or "google" in config.llm_base_url.lower()
        self.mock = False
        self.last_model_used: Optional[str] = None

    async def initialize(self):
        """Инициализация клиента LLM."""
        if self.mock:
            logger.info("LLM в mock-режиме: реальные запросы не выполняются")
            return

        if not self.config.llm_api_key:
            logger.warning("LLM_API_KEY не настроен, ИИ-анализ будет отключен")
            return

        # LLM_PROXY пуст => строго напрямую (trust_env=False, без системных прокси).
        proxy = getattr(self.config, "llm_proxy", None)
        http_client = httpx.AsyncClient(
            proxy=proxy,
            trust_env=False,
            timeout=60.0,
        )

        # Поддержка OpenAI-совместимых API (включая Gemini-OpenAI endpoint, FreeLLMAPI, Gemini через proxy)
        self.client = AsyncOpenAI(
            base_url=self.config.llm_base_url,
            api_key=self.config.llm_api_key,
            http_client=http_client,
        )

        logger.info(
            f"LLM клиент инициализирован: {self.config.llm_base_url}, "
            f"model={self.config.llm_model}, proxy={'да' if proxy else 'нет'}"
        )

    def _build_prompt(self, model: ModelItem) -> str:
        """Формирует запрос к LLM."""
        return USER_PROMPT_TEMPLATE.format(
            title=model.title,
            description=(model.description or "Описание отсутствует")[:500],
            tags=', '.join(model.tags) if model.tags else "Теги не указаны",
            source=model.source,
            likes=model.likes,
            downloads=getattr(model, "downloads", 0),
            prints=getattr(model, "prints", 0),
            collections=getattr(model, "collections", 0),
            url=model.url,
        )

    async def _create_completion(self, messages: list, use_json_format: bool, model_name: str):
        kwargs = {
            "model": model_name,
            "messages": messages,
            "max_tokens": self.config.llm_max_tokens,
            "temperature": self.config.llm_temperature,
        }
        if use_json_format:
            kwargs["response_format"] = {"type": "json_object"}

        return await self.client.chat.completions.create(**kwargs)

    @staticmethod
    def _is_retryable_error(error: Exception) -> bool:
        """429/503 — повод переключиться на резервную модель."""
        status = getattr(error, "status_code", None)
        if status in (429, 503):
            return True
        if isinstance(error, openai.RateLimitError):
            return True
        text = str(error)
        return "Error code: 429" in text or "Error code: 503" in text

    def _parse_completion(self, response) -> Optional[Dict]:
        """Разбирает ответ LLM в JSON-объект."""
        try:
            content = response.choices[0].message.content
            if content is None:
                logger.error("LLM вернула пустой content")
                return None

            content = content.strip()

            # Иногда LLM возвращает JSON в кодовом блоке, разбираем.
            json_match = re.search(r'\{[\s\S]*\}', content)
            json_str = json_match.group() if json_match else content

            data = json.loads(json_str)
            if not isinstance(data, dict):
                logger.error("LLM вернула не JSON-объект")
                return None
            return data

        except Exception as e:
            logger.error(f"Ошибка разбора ответа LLM: {type(e).__name__}: {e}")
            return None

    async def _call_openai_api(self, model: ModelItem) -> Optional[Dict]:
        """Вызывает OpenAI-совместимый API с резервной моделью при 429/503."""
        messages = [
            # НЕ обрезаем системный промпт: в конце находится JSON-схема.
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": self._build_prompt(model)},
        ]

        primary = self.config.llm_model
        fallback = getattr(self.config, "llm_fallback_model", "") or "gemini-3.1-flash-lite"
        models = [primary]
        if fallback and fallback != primary:
            models.append(fallback)

        for model_name in models:
            response = None

            try:
                # Сначала пробуем с ответом в формате JSON.
                response = await self._create_completion(messages, True, model_name)
            except Exception as json_format_error:
                if self._is_retryable_error(json_format_error):
                    logger.warning(
                        f"LLM {model_name}: {type(json_format_error).__name__} (429/503), "
                        "пробую резервную модель"
                    )
                    continue

                logger.warning(
                    f"LLM {model_name}: response_format=json_object не сработал: "
                    f"{type(json_format_error).__name__}; пробую без response_format"
                )
                try:
                    response = await self._create_completion(messages, False, model_name)
                except Exception as e:
                    if self._is_retryable_error(e):
                        logger.warning(
                            f"LLM {model_name}: {type(e).__name__} (429/503), "
                            "пробую резервную модель"
                        )
                    else:
                        logger.error(f"Ошибка вызова LLM API ({model_name}): {type(e).__name__}: {e}")
                    continue

            self.last_model_used = model_name
            if model_name != primary:
                logger.info(f"LLM: использована резервная модель {model_name}")
            return self._parse_completion(response)

        logger.error(f"Все LLM-модели недоступны: {', '.join(models)}")
        return None

    async def analyze_model(self, model: ModelItem) -> Optional[LLMAnalysis]:
        """
        Анализирует модель через LLM.

        Returns:
            Объект анализа или None при ошибке
        """
        if self.mock:
            logger.info(f"LLM mock: {model.title} -> approved=True, score=9")
            return LLMAnalysis(**MOCK_ANALYSIS)

        if not self.client:
            logger.warning("LLM клиент не инициализирован")
            return None

        try:
            data = await self._call_openai_api(model)
            if data is None:
                return None

            analysis = LLMAnalysis(**data)

            # Единая строка вердикта: видно и одобренные, и отклонённые с причиной.
            loguru_logger.info(
                f"LLM-вердикт: {model.title} | approved={analysis.approved} | "
                f"score={analysis.score} | niche={analysis.niche} | "
                f"цена={analysis.estimated_price_byn} | {analysis.why_it_sells_ru}"
            )

            return analysis

        except json.JSONDecodeError as e:
            logger.error(f"Ошибка парсинга JSON от LLM: {e}")
            return None

        except Exception as e:
            logger.error(f"Ошибка LLM-анализа: {type(e).__name__}: {e}")
            return None

    async def close(self):
        """Закрывает соединение с LLM."""
        if self.client:
            await self.client.close()
            logger.info("LLM соединение закрыто")
