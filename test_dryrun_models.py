#!/usr/bin/env python3
"""
Тестирование LLM-анализа и отправки в Telegram с тестовыми данными

Этот файл позволяет протестировать работу LLM-фильтра и Telegram-бота
даже если парсеры не могут получить данные из-за защиты сайтов.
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
from scrapers.base import ModelItem


def get_test_models() -> list:
    """Возвращает список тестовых моделей для проверки системы."""
    return [
        ModelItem(
            title="Кронштейн для держателя смартфона в подлокотник автомобиля",
            url="https://www.makerworld.com/models/12345",
            description="Прочный кронштейн для удобного держания смартфона во время поездки. Работает с большинством авто. Идеален для длительных поездок, не мешает виду в спинку.",
            tags=["cars", "phone-mount", "holder", "vehicle-accessories", "fdm"],
            preview_url="https://example.com/preview1.jpg",
            download_url="https://example.com/download1.stl",
            source="MakerWorld",
            likes=150,
        ),
        ModelItem(
            title="Органайзер для инструмента на стену",
            url="https://cults3d.com/en/models/67890",
            description="Модульный органайзер для систематизации инструментов на стене или столе. Легко собирается по мере необходимости. Вместимость до 10 инструментов.",
            tags=["tool", "organizer", "workplace", "wall-mount", "fdm"],
            preview_url="https://example.com/preview2.jpg",
            download_url="https://example.com/download2.stl",
            source="Cults3D",
            likes=200,
        ),
        ModelItem(
            title="Подушка для ноутбуки с вентиляцией",
            url="https://www.thingiverse.com/thing:xyz",
            description="Поддержка для ноутбука с вентиляционными отверстиями для лучшего охлаждения. Регулируемая высота и угол наклона.",
            tags=["laptop", "support", "cooling", "accessories", "fdm"],
            preview_url="https://example.com/preview3.jpg",
            source="Thingiverse",
            likes=80,
        ),
        ModelItem(
            title="Кронштейн для камеры на стойку",
            url="https://grabcad.com/library/camera-bracket-1",
            description="Универсальный кронштейн для установки камеры на стойку. Совместим с большинством DSLR и Mirrorless камер. Партизанский дизайн.",
            tags=["camera", "bracket", "mount", "photography", "stl"],
            preview_url="https://example.com/preview4.jpg",
            source="GrabCAD",
            likes=85,
        ),
        ModelItem(
            title="Держатель для чашки кофе на столе",
            url="https://www.makerworld.com/models/54321",
            description="Элегантный держатель для чашки кофе или чая. Защищает стол от проливов. Легко печатается и складывается.",
            tags=["kitchen", "coffee", "holder", "accessories", "petg"],
            preview_url="https://example.com/preview5.jpg",
            source="MakerWorld",
            likes=65,
        ),
    ]


async def test_llm_analysis(config, models):
    """Тестирует LLM-анализ моделей."""
    print("\n" + "="*60)
    print("  LLM-АНАЛИЗ МОДЕЛЕЙ")
    print("="*60 + "\n")

    from llm.analyzer import LLMAnalyzer

    # Инициализируем анализатор
    print("[1/2] Инициализация LLM анализатора...")
    llm = LLMAnalyzer(config)
    await llm.initialize()

    # Анализируем модели
    print("[2/2] Анализ моделей через LLM...\n")

    results = []

    for model in models:
        print(f"  Модель: {model.title[:60]}")
        print(f"  URL: {model.url}")

        analysis = await llm.analyze_model(model)

        if analysis:
            status = "✓ ОДОБРЕНО" if analysis.approved else "✗ ОТКЛОНЕНО"
            print(f"  {status}")
            print(f"    Score: {analysis.score}/10")
            print(f"    Niche: {analysis.niche}")
            print(f"    Оценочная цена: {analysis.estimated_price_byn}")
            print(f"    Summary: {analysis.summary_ru[:80]}...")
            print()

            results.append({
                "model": model,
                "analysis": analysis,
            })
        else:
            print("  [LLM не ответил]\n")
            results.append({
                "model": model,
                "analysis": None,
            })

    return results


async def test_telegram_send(config, results):
    """Тестирует отправку одобренных моделей в Telegram."""
    print("\n" + "="*60)
    print("  ОТПРАВКА В TELEGRAM")
    print("="*60 + "\n")

    from telegram_notifier import TelegramNotifier

    # Фильтруем одобренные модели
    approved = [r for r in results if r["analysis"] and r["analysis"].approved]

    if not approved:
        print("  Нет одобренных моделей для отправки.")
        print("  (При полном запуске модели будут анализироваться автоматически)")
        return 0

    print(f"  Найдено {len(approved)} одобренных моделей для отправки.\n")

    # Инициализируем Telegram
    telegram = TelegramNotifier(config)
    await telegram.initialize()

    sent_count = 0

    for item in approved:
        model = item["model"]
        analysis = item["analysis"]

        print(f"  Отправляем: {model.title[:50]}...")

        try:
            await telegram.send_model(model, analysis)
            print("    ✓ Отправлено в Telegram")
            sent_count += 1
        except Exception as e:
            print(f"    ✗ Ошибка: {e}")

    return sent_count


async def test_database(config, models):
    """Тестирует работу с базой данных."""
    print("\n" + "="*60)
    print("  РАБОТА С БАЗОЙ ДАННЫХ")
    print("="*60 + "\n")

    from models import ModelDatabase

    db = ModelDatabase(config.db_path)
    await db.initialize()

    # Проверяем, сколько моделей уже в базе
    count = await db.count_models()
    print(f"  Моделей в базе: {count}")

    # Сохраняем тестовые модели
    print(f"\n  Сохраняем {len(models)} тестовых моделей...")

    from llm.analyzer import LLMAnalyzer
    llm = LLMAnalyzer(config)
    await llm.initialize()

    saved = 0
    for model in models:
        analysis = await llm.analyze_model(model)
        if analysis and analysis.approved:
            await db.save_model(model, analysis)
            saved += 1

    print(f"  Сохранено: {saved} моделей")

    # Проверяем итоговое состояние
    final_count = await db.count_models()
    print(f"  Итоговое количество: {final_count} моделей")

    await db.close()

    return saved


async def run_full_test():
    """Запускает полный тест системы."""
    config = load_config()

    print("\n" + "="*60)
    print("  ПОЛНЫЙ ТЕСТ 3D Model Radar (с тестовыми данными)")
    print("="*60)

    # Получаем тестовые модели
    models = get_test_models()
    print(f"\n  Загружено {len(models)} тестовых моделей")

    # Тест 1: LLM-анализ
    results = await test_llm_analysis(config, models)

    # Тест 2: База данных
    await test_database(config, models[:3])

    # Тест 3: Telegram
    sent_count = await test_telegram_send(config, results)

    # Итоги
    print("\n" + "="*60)
    print("  ИТОГИ ТЕСТА:")
    print("="*60)
    print(f"  Всего моделей: {len(models)}")
    print(f"  Проанализировано: {len([r for r in results if r['analysis']])}")
    print(f"  Одобрено: {len([r for r in results if r['analysis'] and r['analysis'].approved])}")
    print(f"  Отправлено в Telegram: {sent_count}")
    print("="*60 + "\n")


async def test_llm_only():
    """Тестирует только LLM-анализ."""
    config = load_config()

    print("\n" + "="*60)
    print("  ТЕСТ LLM-АНАЛИЗА")
    print("="*60 + "\n")

    models = get_test_models()

    from llm.analyzer import LLMAnalyzer
    llm = LLMAnalyzer(config)
    await llm.initialize()

    for model in models[:3]:
        print(f"\n  Модель: {model.title[:60]}")
        analysis = await llm.analyze_model(model)
        if analysis:
            status = "✓ ОДОБРЕНО" if analysis.approved else "✗ ОТКЛОНЕНО"
            print(f"  {status} (score={analysis.score}/10)")
            print(f"  Niche: {analysis.niche}")
            print(f"  Цена: {analysis.estimated_price_byn}")
        else:
            print("  [LLM не ответил]")

    print()


async def main():
    """Главная функция."""
    parser = argparse.ArgumentParser(
        description="Тест LLM-анализа и отправки в Telegram (с тестовыми данными)"
    )
    parser.add_argument(
        "--llm-only",
        action="store_true",
        help="Тестировать только LLM-анализ"
    )
    parser.add_argument(
        "--models",
        nargs="+",
        help="Список URL моделей для анализа (по одному)"
    )

    args = parser.parse_args()

    config = load_config()

    if args.llm_only:
        await test_llm_only()
    elif args.models:
        # Тестируем конкретные модели
        from scrapers.base import ModelItem

        test_models = [
            ModelItem(title="Тестовая модель", url=url, description="Test")
            for url in args.models
        ]

        from llm.analyzer import LLMAnalyzer
        llm = LLMAnalyzer(config)
        await llm.initialize()

        for model, url in zip(test_models, args.models):
            print(f"\n  Анализ: {url}")
            analysis = await llm.analyze_model(model)
            if analysis:
                print(f"  Результат: {analysis.approved} (score={analysis.score})")
    else:
        await run_full_test()


if __name__ == "__main__":
    asyncio.run(main())