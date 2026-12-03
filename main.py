#!/usr/bin/env python3
"""
3D Model Radar — Автономный парсер с ИИ-аналитикой
Находит актуальные бесплатные 3D-модели с высокой маржинальностью,
отбирает лучшие через LLM API и отправляет их в Telegram-бот.
"""

import argparse
import asyncio
import logging
import sys
import time
from datetime import datetime
from typing import List, Optional

from loguru import logger

from config import Config, load_config
from models import ModelDatabase
from scrapers.base import ModelItem, Scraper
from scrapers.makerworld import MakerWorldScraper
from scrapers.printables import PrintablesScraper
from scrapers.thingiverse import ThingiverseScraper
from scrapers.grand3dtoday import Grand3dtodayScraper
from scrapers.cults3d import Cults3dScraper
from scrapers.grabcad import GrabCADScraper
from scrapers.fallback_sources import scrape_all_fallback_sources
from llm.analyzer import LLMAnalyzer
from telegram_notifier import TelegramNotifier


# Локальные тестовые модели для --mock-data (без парсинга сайтов).
MOCK_MODELS = [
    {
        "title": "Органайзер в подлокотник VAG",
        "url": "https://example.local/mock/vag-armrest-organizer",
        "description": "Сборный органайзер с отделениями под монеты, карты и кабель. Точная посадка в подлокотник популярных моделей VAG.",
        "tags": ["авто", "органайзер", "vag", "petg"],
        "source": "Mock Data",
        "likes": 412,
    },
    {
        "title": "Держатель АКБ Makita 18V на 4 слота",
        "url": "https://example.local/mock/makita-18v-4slot-holder",
        "description": "Настенный держатель для четырёх аккумуляторов Makita 18V с фиксацией и местом под биты. Печатается без поддержек.",
        "tags": ["инструмент", "makita", "организация", "petg"],
        "source": "Mock Data",
        "likes": 287,
    },
    {
        "title": "Дизайнерский светильник под LED E27",
        "url": "https://example.local/mock/designer-led-lamp-e27",
        "description": "Минималистичный абажур под стандартный патрон E27. Собирается из двух частей и подходит для спальни или рабочего стола.",
        "tags": ["декор", "светильник", "led", "pla"],
        "source": "Mock Data",
        "likes": 156,
    },
]


def build_mock_models() -> List[ModelItem]:
    """Возвращает 3 тестовые модели с уникальными URL для повторных прогонов."""
    run_id = int(time.time())
    models = []
    for data in MOCK_MODELS:
        item = ModelItem(**data)
        item.url = f"{item.url}?mock_run={run_id}"
        models.append(item)
    return models


# Настройка логирования
def setup_logging(debug: bool = False):
    """Настройка логирования через loguru."""
    # Windows: принудительный UTF-8, иначе русский текст в cp1251-консоли
    # превращается в кракозябры.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    logger.remove()
    level = "DEBUG" if debug else "INFO"

    # Консольный вывод
    logger.add(
        sys.stdout,
        level=level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>: {message}"
    )

    # Файловый вывод
    logger.add(
        "3d_radar.log",
        rotation="10 MB",
        retention="7 days",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}: {message}"
    )


class ModelRadar:
    """Главный класс приложения 3D Model Radar."""

    def __init__(self, config: Config):
        self.config = config
        self.db = ModelDatabase(config.db_path)
        self.llm = LLMAnalyzer(config)
        self.telegram = TelegramNotifier(config)
        self.scrapers: List[Scraper] = []
        self._initialized = False
        self.use_fallback = False
        self.use_mock_data = False

    async def initialize(self):
        """Инициализация компонентов."""
        if self._initialized:
            return

        logger.info("Инициализация 3D Model Radar...")

        # Инициализируем базу данных
        await self.db.initialize()

        # Инициализируем LLM анализатор
        await self.llm.initialize()

        # Инициализируем Telegram бота
        await self.telegram.initialize()

        # Создаем список парсеров и оставляем только включённые в ENABLED_SCRAPERS.
        all_scrapers = [
            MakerWorldScraper(self.config),
            PrintablesScraper(self.config),
            ThingiverseScraper(self.config),
            Grand3dtodayScraper(self.config),
            Cults3dScraper(self.config),
            GrabCADScraper(self.config),
        ]
        enabled = set(self.config.enabled_scrapers)
        self.scrapers = [s for s in all_scrapers if s._get_site_name() in enabled]
        logger.info(
            "Включённые парсеры: "
            + (", ".join(s.name for s in self.scrapers) if self.scrapers else "нет")
        )
        if not self.scrapers:
            logger.warning("ENABLED_SCRAPERS не содержит ни одного известного парсера")

        self._initialized = True
        logger.info("Инициализация завершена")

    async def run_scrape_cycle(self, dry_run: bool = False, use_fallback: Optional[bool] = None) -> dict:
        """
        Выполнение одного цикла сбора и анализа моделей.

        Args:
            dry_run: Если True, не сохраняет в БД и не отправляет в Telegram
            use_fallback: Если True, использует только альтернативные источники

        Returns:
            Статистика выполнения
        """
        if not self._initialized:
            await self.initialize()

        if use_fallback is None:
            use_fallback = self.use_fallback

        stats = {
            "scraped": 0,
            "analyzed": 0,
            "approved": 0,
            "skipped": 0,
            "errors": 0,
            "sent_to_telegram": 0,
            "duplicates": 0,
            "llm_calls": 0
        }

        logger.info(f"Начинаем цикл сбора моделей (dry_run={dry_run}, use_fallback={use_fallback})")

        # Собираем модели со всех парсеров
        all_models: List[ModelItem] = []

        if self.use_mock_data:
            logger.info("Используем локальные тестовые модели (--mock-data)")
            all_models.extend(build_mock_models())
            stats["scraped"] = len(all_models)
        elif use_fallback:
            logger.info("Используем только альтернативные источники (--use-fallback)")
            try:
                fallback_models = await scrape_all_fallback_sources(self.config)
                all_models.extend(fallback_models)
            except Exception as e:
                logger.error(f"Ошибка fallback источников: {e}")
                stats["errors"] += 1
        else:
            per_source: List[List[ModelItem]] = []
            for scraper in self.scrapers:
                try:
                    logger.debug(f"Парсим {scraper.name}...")
                    models = await scraper.scrape()
                    stats["scraped"] += len(models)

                    # Сначала отсеиваем то, что уже есть в models.db, отдельно
                    # по каждой площадке. Только потом делаем round-robin,
                    # иначе «съеденная» дублями площадка выпадает из выдачи.
                    fresh: List[ModelItem] = []
                    seen_platform = set()
                    for model in models:
                        if model.url in seen_platform:
                            stats["duplicates"] += 1
                            continue
                        seen_platform.add(model.url)

                        if await self.db.model_exists(model.url):
                            logger.debug(f"Уже проверена ранее, пропускаю: {model.title} ({model.url})")
                            stats["duplicates"] += 1
                            continue

                        fresh.append(model)

                    logger.info(
                        f"{scraper.name}: найдено {len(models)}, "
                        f"свежих для анализа {len(fresh)}; "
                        f"keywords={', '.join(getattr(scraper, 'last_keywords', []) or []) or '—'}"
                    )
                    if fresh:
                        per_source.append(fresh)
                except Exception as e:
                    logger.error(f"Ошибка парсинга {scraper.name}: {e}")
                    stats["errors"] += 1

            # Честный 50/50: чередуем только свежие модели MakerWorld/Printables,
            # чтобы при TARGET_APPROVED_PER_RUN=4 стабильно были обе площадки.
            if per_source:
                max_len = max(len(models) for models in per_source)
                for index in range(max_len):
                    for models in per_source:
                        if index < len(models):
                            all_models.append(models[index])

            # Если ничего не нашли и список парсеров не ограничен явно,
            # пробуем fallback. При ENABLED_SCRAPERS=makerworld сломанные
            # площадки не трогаем.
            if len(all_models) == 0 and not self.config.enabled_scrapers:
                logger.info("Парсеры не вернули данные, пробуем альтернативные источники...")
                try:
                    fallback_models = await scrape_all_fallback_sources(self.config)
                    if fallback_models:
                        logger.info(f"Альтернативные источники: найдено {len(fallback_models)} моделей")
                        all_models.extend(fallback_models)
                    else:
                        logger.warning("Fallback-источники тоже не вернули реальных моделей")
                except Exception as e:
                    logger.error(f"Ошибка fallback источников: {e}")
                    stats["errors"] += 1

        logger.info(f"Всего собрано моделей: {len(all_models)}")

        # Дедупликация и пропуск всего, что уже есть в БД (approved и rejected).
        candidates: List[ModelItem] = []
        seen_urls = set()
        for model in all_models:
            if model.url in seen_urls:
                stats["duplicates"] += 1
                continue
            seen_urls.add(model.url)

            if await self.db.model_exists(model.url):
                logger.debug(f"Уже проверена ранее, пропускаю: {model.title} ({model.url})")
                stats["duplicates"] += 1
                continue

            candidates.append(model)

        logger.info(
            f"К анализу: {len(candidates)} новых моделей "
            f"(дубликатов/уже проверенных: {stats['duplicates']})"
        )

        target = max(1, self.config.target_approved_per_run)
        max_analyze = max(1, self.config.max_analyze_per_run)

        # Анализируем модели через LLM до достижения цели или предохранителя.
        for model in candidates:
            if stats["llm_calls"] >= max_analyze:
                logger.info(
                    f"MAX_ANALYZE_PER_RUN={max_analyze}: предохранитель сработал, "
                    "останавливаю отправку в LLM"
                )
                break

            if dry_run and stats["approved"] >= target:
                logger.info(
                    f"TARGET_APPROVED_PER_RUN={target}: набрано "
                    f"{stats['approved']} одобренных, останавливаю цикл"
                )
                break
            if not dry_run and stats["sent_to_telegram"] >= target:
                logger.info(
                    f"TARGET_APPROVED_PER_RUN={target}: отправлено "
                    f"{stats['sent_to_telegram']} моделей, останавливаю цикл"
                )
                break

            try:
                stats["llm_calls"] += 1
                analysis = await self.llm.analyze_model(model)

                if analysis is None:
                    logger.warning(f"LLM не дал ответ для: {model.title}")
                    stats["skipped"] += 1
                    continue

                stats["analyzed"] += 1

                if analysis.approved:
                    logger.info(f"ОДОБРЕНО: [{model.source}] {model.title} (score={analysis.score})")
                    stats["approved"] += 1

                    if not dry_run:
                        try:
                            # Сохраняем перед отправкой, sent_to_telegram=0 пока не отправлено.
                            await self.db.save_model(model, analysis)
                            await self.telegram.send_model(model, analysis)
                            await self.db.mark_as_sent(model.url)
                            stats["sent_to_telegram"] += 1
                        except Exception as e:
                            logger.error(f"Ошибка отправки в Telegram / сохранения: {e}")
                            stats["errors"] += 1
                else:
                    logger.info(f"ОТКЛОНЕНО: [{model.source}] {model.title} (score={analysis.score})")
                    stats["skipped"] += 1

                    # Отклонённые тоже сохраняем, чтобы не гонять их через LLM снова.
                    if not dry_run:
                        try:
                            await self.db.save_model(model, analysis)
                        except Exception as e:
                            logger.error(f"Ошибка сохранения отклонённой модели: {e}")
                            stats["errors"] += 1

            except Exception as e:
                logger.error(f"Ошибка анализа {model.title}: {e}")
                stats["errors"] += 1

        return stats

    async def run_once(self, dry_run: bool = False, use_fallback: Optional[bool] = None) -> dict:
        """Однократный запуск (для cron)."""
        logger.info("=== Однократный запуск (разовый) ===")
        stats = await self.run_scrape_cycle(dry_run=dry_run, use_fallback=use_fallback)
        logger.info(f"Статистика: {stats}")
        return stats

    async def run_background(self, dry_run: bool = False, use_fallback: Optional[bool] = None):
        """
        Фоновый режим с проверкой по реальным часам.

        Раз в 15 минут просыпаемся и смотрим на last_run_at в SQLite.
        Если прошло SCRAPE_INTERVAL минут — запускаем цикл. В отличие от
        таймера APScheduler, этот подход не «замерзает» при уходе ПК в сон:
        после пробуждения проверка сразу увидит, что интервал истёк.
        """
        logger.info(f"=== Запуск в фоновом режиме === dry_run={dry_run}")

        # Важно: без инициализации self.db.db = None, и get_last_run_at()
        # всегда вернёт None — цикл запускался бы при каждом рестарте.
        if not self._initialized:
            await self.initialize()

        interval_seconds = max(1, self.config.scrape_interval) * 60
        check_seconds = min(15 * 60, max(60, interval_seconds))

        while True:
            try:
                last_run_at = await self.db.get_last_run_at()
                now = datetime.utcnow()

                if last_run_at is None:
                    due = True
                    info = "last_run_at ещё не сохранён"
                else:
                    elapsed = (now - last_run_at).total_seconds()
                    due = elapsed >= interval_seconds
                    info = (
                        f"с последнего прогона прошло {elapsed / 60:.0f} мин "
                        f"из {interval_seconds / 60:.0f} мин"
                    )

                if due:
                    logger.info(f"Пора запускать цикл ({info})")
                    await self.run_scrape_cycle(
                        dry_run=dry_run, use_fallback=use_fallback
                    )
                    if not dry_run:
                        finished_at = datetime.utcnow()
                        await self.db.set_last_run_at(finished_at)
                        logger.info(
                            "last_run_at обновлён: "
                            f"{finished_at.isoformat(timespec='seconds')} UTC"
                        )
                else:
                    remaining = max(0, interval_seconds - elapsed)
                    logger.info(
                        f"Цикл не нужен ({info}); до следующего запуска "
                        f"~{remaining / 60:.0f} мин"
                    )
            except asyncio.CancelledError:
                logger.info("Останавливаем фоновый режим...")
                raise
            except Exception as e:
                logger.error(f"Ошибка в фоновом цикле: {e}")

            try:
                await asyncio.sleep(check_seconds)
            except asyncio.CancelledError:
                logger.info("Останавливаем фоновый режим...")
                raise


async def main():
    """Главная функция."""
    parser = argparse.ArgumentParser(
        description="3D Model Radar — парсер с ИИ-аналитикой"
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Разовый прогон (для cron)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Тестовый прогон без отправки в Telegram и записи в БД. Безопасно и с --once, и без."
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Режим отладки"
    )
    parser.add_argument(
        "--use-fallback",
        action="store_true",
        help="Использовать только альтернативные источники данных"
    )
    parser.add_argument(
        "--mock-data",
        action="store_true",
        help="Взять 3 тестовые модели из локального словаря вместо парсинга сайтов"
    )
    parser.add_argument(
        "--mock-llm",
        action="store_true",
        help="Не вызывать LLM API, вернуть готовый валидный JSON-ответ"
    )

    args = parser.parse_args()

    # Настройка логирования
    setup_logging(debug=args.debug)

    # Загрузка конфигурации
    config = load_config()

    # Создаем и запускаем приложение
    app = ModelRadar(config)
    app.use_fallback = args.use_fallback
    app.use_mock_data = args.mock_data
    app.llm.mock = args.mock_llm

    try:
        if args.once:
            await app.run_once(dry_run=args.dry_run, use_fallback=args.use_fallback)
        else:
            await app.run_background(dry_run=args.dry_run, use_fallback=args.use_fallback)
    finally:
        await app.db.close()
        await app.telegram.close()
        await app.llm.close()


if __name__ == "__main__":
    asyncio.run(main())
