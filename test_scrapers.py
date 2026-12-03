#!/usr/bin/env python3
"""
Тестирование парсеров 3D Model Radar

Внимание: Многие сайты используют Cloudflare защиту и блокируют скрипты.
Если тесты не работают из-за 403 ошибок, используйте test_dryrun_models.py
для тестирования остальной части системы с тестовыми данными.
"""

import argparse
import asyncio
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# Добавляем корень проекта в путь
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import load_config
from scrapers.makerworld import MakerWorldScraper
from scrapers.thingiverse import ThingiverseScraper
from scrapers.grand3dtoday import Grand3dtodayScraper
from scrapers.cults3d import Cults3dScraper
from scrapers.grabcad import GrabCADScraper


def get_test_models() -> list:
    """Возвращает тестовые модели для проверки системы."""
    from scrapers.base import ModelItem

    return [
        ModelItem(
            title="Кронштейн для держателя смартфона в подлокотник автомобиля",
            url="https://www.makerworld.com/models/12345",
            description="Прочный кронштейн для удобного держания смартфона во время поездки. Работает с большинством авто.",
            tags=["cars", "phone-mount", "holder", "vehicle-accessories", "fdm"],
            preview_url="https://example.com/preview1.jpg",
            download_url="https://example.com/download1.stl",
            source="MakerWorld",
            likes=150,
        ),
        ModelItem(
            title="Органайзер для инструмента на стену",
            url="https://cults3d.com/en/models/67890",
            description="Модульный органайзер для систематизации инструментов на стене или столе. Легко собирается по мере необходимости.",
            tags=["tool", "organizer", "workplace", "wall-mount", "fdm"],
            preview_url="https://example.com/preview2.jpg",
            download_url="https://example.com/download2.stl",
            source="Cults3D",
            likes=200,
        ),
        ModelItem(
            title="Подушка для ноутбуки с вентиляцией",
            url="https://www.thingiverse.com/thing:xyz",
            description="Поддержка для ноутбука с вентиляционными отверстиями для лучшего охлаждения. Регулируемая высота.",
            tags=["laptop", "support", "cooling", "accessories", "fdm"],
            preview_url="https://example.com/preview3.jpg",
            source="Thingiverse",
            likes=80,
        ),
    ]


async def test_scraper(scraper_class, name, config):
    """Тестирует один парсер."""
    print(f"\n--- {name} ---")

    scraper = scraper_class(config)

    try:
        models = await scraper.scrape()

        print(f"✓ Найдено: {len(models)} моделей")

        # Показываем первые 3
        for i, model in enumerate(models[:3], 1):
            print(f"\n  [{i}] {model.title}")
            print(f"      URL: {model.url}")
            print(f"      Source: {model.source}")
            print(f"      Tags: {', '.join(model.tags[:5])}{'...' if len(model.tags) > 5 else ''}")
            print(f"      Likes: {model.likes}")
            if model.preview_url:
                print(f"      Preview: {model.preview_url[:80]}...")
            if model.download_url:
                print(f"      Download: {model.download_url[:80]}...")

        return models

    except Exception as e:
        print(f"[ERROR] {e}")
        return []


async def test_all_scrapers():
    """Тестирует все парсеры."""
    config = load_config()

    print("\n" + "="*60)
    print("  ТЕСТ ПАРСЕРОВ 3D Model Radar")
    print("="*60 + "\n")

    scrapers = [
        (MakerWorldScraper, "MakerWorld"),
        (ThingiverseScraper, "Thingiverse"),
        (Grand3dtodayScraper, "3DToday"),
        (Cults3dScraper, "Cults3D"),
        (GrabCADScraper, "GrabCAD"),
    ]

    total = 0
    results = {}

    for scraper_class, name in scrapers:
        models = await test_scraper(scraper_class, name, config)
        results[name] = len(models)
        total += len(models)

    print("\n" + "="*60)
    print("  ИТОГИ:")
    print("="*60)

    for name, count in results.items():
        print(f"  {name}: {count} моделей")

    print(f"\n  ВСОГО: {total} моделей")

    # Если ничего не нашли, показываем тестовые данные
    if total == 0:
        print("\n" + "="*60)
        print("  Нет данных от парсеров. Показываем тестовые модели:")
        print("="*60)

        test_models = get_test_models()
        for i, model in enumerate(test_models, 1):
            print(f"\n  [{i}] {model.title}")
            print(f"      URL: {model.url}")
            print(f"      Source: {model.source}")

    print("="*60 + "\n")


async def test_with_mock_data():
    """Тестирует LLM-анализ и отправку в Telegram с тестовыми данными."""
    from llm.analyzer import LLMAnalyzer
    from telegram_notifier import TelegramNotifier

    config = load_config()

    print("\n" + "="*60)
    print("  ТЕСТ LLM-АНАЛИЗА И ОТПРАВКИ (с тестовыми данными)")
    print("="*60 + "\n")

    # Инициализируем LLM
    print("[1/2] Инициализация LLM анализатора...")
    llm = LLMAnalyzer(config)
    await llm.initialize()

    # Тестируем анализ
    print("[2/2] Анализ тестовых моделей...")

    test_models = get_test_models()

    for model in test_models[:2]:  # Тестируем первые 2
        print(f"\n  Анализ: {model.title[:50]}...")

        analysis = await llm.analyze_model(model)

        if analysis:
            status = "✓ ОДОБРЕНО" if analysis.approved else "✗ ОТКЛОНЕНО"
            print(f"    {status}: score={analysis.score}/10, niche={analysis.niche}")
            print(f"    Цена: {analysis.estimated_price_byn}")
        else:
            print("    [LLM не ответил]")

    print("\n" + "="*60)


async def test_single_scraper():
    """Тестирует только указанный парсер."""
    import argparse

    parser = argparse.ArgumentParser(description="Тест парсера")
    parser.add_argument("scraper", choices=["makerworld", "thingiverse", "3dtoday", "cults3d", "grabcad"],
                       help="Название парсера для тестирования")

    args = parser.parse_args()

    config = load_config()

    scraper_map = {
        "makerworld": MakerWorldScraper,
        "thingiverse": ThingiverseScraper,
        "3dtoday": Grand3dtodayScraper,
        "cults3d": Cults3dScraper,
        "grabcad": GrabCADScraper,
    }

    scraper_class = scraper_map[args.scraper]
    await test_scraper(scraper_class, args.scraper.title(), config)


if __name__ == "__main__":
    asyncio.run(test_all_scrapers())