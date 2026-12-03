#!/usr/bin/env python3
"""
Тестовый запуск 3D Model Radar
Показывает что найдено, но не сохраняет в БД и не отправляет в Telegram
"""

import argparse
import asyncio
import logging
import sys
import os

# Добавляем корень проекта в путь
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import Config, load_config
from models import ModelDatabase
from scrapers.makerworld import MakerWorldScraper
from scrapers.thingiverse import ThingiverseScraper
from scrapers.grand3dtoday import Grand3dtodayScraper
from scrapers.cults3d import Cults3dScraper
from scrapers.grabcad import GrabCADScraper
from llm.analyzer import LLMAnalyzer

# Настройка логирования
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s | %(levelname)s | %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("test_run.log", encoding="utf-8"),
    ]
)
logger = logging.getLogger(__name__)


async def test_scrape():
    """Тестирует сбор моделей со всех площадок."""
    config = load_config()

    print("\n" + "="*60)
    print("  ТЕСТЫЙ ЗАПУСК 3D Model Radar")
    print("="*60 + "\n")

    scrapers = [
        MakerWorldScraper(config),
        ThingiverseScraper(config),
        Grand3dtodayScraper(config),
        Cults3dScraper(config),
        GrabCADScraper(config),
    ]

    total_models = 0

    for scraper in scrapers:
        print(f"\n--- {scraper.name} ---")
        try:
            models = await scraper.scrape()
            print(f"Найдено: {len(models)} моделей\n")

            for i, model in enumerate(models[:5], 1):  # Показываем первые 5
                print(f"  {i}. {model.title}")
                print(f"     URL: {model.url}")
                print(f"     Source: {model.source}")
                print(f"     Tags: {', '.join(model.tags[:5])}{'...' if len(model.tags) > 5 else ''}")
                print(f"     Likes: {model.likes}")
                if model.preview_url:
                    print(f"     Preview: {model.preview_url[:80]}...")
                print()

            total_models += len(models)

        except Exception as e:
            print(f"  [ERROR] {e}")
            logger.error(f"Ошибка {scraper.name}: {e}")

    print("\n" + "="*60)
    print(f"  ИТОГО: {total_models} моделей найдено")
    print("="*60 + "\n")


async def test_llm_analysis():
    """Тестирует LLM-анализ."""
    config = load_config()

    print("\n" + "="*60)
    print("  ТЕСТ LLM-АНАЛИЗА")
    print("="*60 + "\n")

    if not config.llm_api_key:
        print("[WARN] LLM_API_KEY не настроен в .env")
        print("LLM-анализ будет отключен.")
        return

    analyzer = LLMAnalyzer(config)
    await analyzer.initialize()

    # Тестовая модель
    from scrapers.base import ModelItem

    test_model = ModelItem(
        title="Кронштейн для держателя смартфона в подлокотник",
        description="Универсальный кронштейн для прикрепления смартфона к подлокотнику автомобиля. Позволяет удобно смотреть навигацию во время поездки.",
        tags=["авто", "кронштейн", "смартфон", "подлокотник"],
        preview_url="https://example.com/preview.jpg",
        download_url="https://example.com/download.stl",
        source="MakerWorld",
        likes=150,
    )

    print(f"Тестируемый запрос: {test_model.title}")
    print(f"Площадка: {test_model.source}")
    print(f"Теги: {', '.join(test_model.tags)}")
    print(f"Лайки: {test_model.likes}")
    print()

    result = await analyzer.analyze_model(test_model)

    if result:
        print(f"✓ Одобрено: {result.approved}")
        print(f"✓ Оценка: {result.score}/10")
        print(f"✓ Ниша: {result.niche}")
        print(f"✓ Цена: {result.estimated_price_byn}")
        print(f"\nОписание: {result.summary_ru}")
        print(f"\nПочему продастся: {result.why_it_sells_ru}")
        print(f"\nЗаметки по печати: {result.print_notes_ru}")
    else:
        print("[ERROR] Не удалось получить ответ от LLM")

    await analyzer.close()

    print("\n" + "="*60 + "\n")


async def main():
    """Главная функция тестирования."""
    parser = argparse.ArgumentParser(description="Тестовый запуск 3D Model Radar")
    parser.add_argument("--scrapers", action="store_true", help="Тест парсинга")
    parser.add_argument("--llm", action="store_true", help="Тест LLM-анализа")
    parser.add_argument("--all", action="store_true", help="Все тесты")

    args = parser.parse_args()

    if not any([args.scrapers, args.llm, args.all]):
        args.all = True  # По умолчанию тестируем всё

    if args.scrapers or args.all:
        await test_scrape()

    if args.llm or args.all:
        await test_llm_analysis()


if __name__ == "__main__":
    asyncio.run(main())