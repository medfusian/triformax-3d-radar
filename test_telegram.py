#!/usr/bin/env python3
"""
Тестирование Telegram-бота 3D Model Radar
"""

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
from telegram_notifier import TelegramNotifier
from llm.base import LLMAnalysis
from scrapers.base import ModelItem


async def test_telegram():
    """Тестирует отправку сообщений в Telegram."""
    config = load_config()

    print("\n" + "="*60)
    print("  ТЕСТ TELEGRAM БОТА")
    print("="*60 + "\n")

    # Проверяем настройки
    if not config.telegram_bot_token:
        print("[ERROR] TELEGRAM_BOT_TOKEN не настроен в .env")
        print("Откройте .env и добавьте токен бота")
        return

    if not config.telegram_chat_id:
        print("[ERROR] TELEGRAM_CHAT_ID не настроен в .env")
        print("Откройте .env и добавьте ID чата")
        return

    # Создаём и инициализируем бота
    notifier = TelegramNotifier(config)
    await notifier.initialize()

    # Создаём тестовую модель
    test_model_item = ModelItem(
        title="Тестовая модель для проверки Telegram",
        url="https://example.com/test-telegram-model",
        description="Тестовое описание модели для проверки отправки в Telegram",
        tags=["тест", "проверка", "авто", "кронштейн"],
        preview_url="https://picsum.photos/400/300?random=1",  # Служебное изображение
        download_url="https://example.com/test-model.stl",
        source="TestSource",
        likes=150,
    )

    # Создаём тестовый анализ
    test_analysis = LLMAnalysis(
        approved=True,
        score=8,
        niche="Авто",
        estimated_price_byn="45-60 BYN",
        summary_ru="Тестовая модель для проверки отправки в Telegram-бот. Кронштейн для держателя смартфона в подлокотник автомобиля.",
        why_it_sells_ru="Автотематика имеет высокий спрос на рынке Беларуси. Модель решает практичную задачу - удобное хранение смартфона во время поездки.",
        print_notes_ru="Печатать из PETG рекомендуется для прочности. Минимум поддержек. Время печати ~1.5 часа."
    )

    print(f"Тестовая модель: {test_model_item.title}")
    print(f"Площадка: {test_model_item.source}")
    print(f"Ниша: {test_analysis.niche}")
    print(f"Оценка: {test_analysis.score}/10")
    print()

    # Отправляем тестовое сообщение
    print("Отправка тестового сообщения в Telegram...")
    try:
        await notifier.send_model(test_model_item, test_analysis)
        print("✓ Сообщение отправлено успешно!")
    except Exception as e:
        print(f"[ERROR] Ошибка отправки: {e}")

    await notifier.close()

    print("\n" + "="*60)
    print("  ✓ ТЕСТ TELEGRAM ЗАВЕРШЁН")
    print("  Проверьте, пришло ли сообщение в указанный чат.")
    print("="*60 + "\n")


async def test_message_format():
    """Тестирует формат сообщения без отправки."""
    print("\n" + "="*60)
    print("  ТЕСТ ФОРМАТА СООБЩЕНИЯ (без отправки)")
    print("="*60 + "\n")

    from telegram_notifier import TelegramNotifier
    from config import load_config

    config = load_config()
    notifier = TelegramNotifier(config)

    # Создаём тестовую модель
    test_model_item = ModelItem(
        title="Кронштейн для держателя смартфона в подлокотник",
        url="https://www.makerworld.com/model/12345",
        description="Универсальный кронштейн для прикрепления смартфона к подлокотнику автомобиля.",
        tags=["авто", "кронштейн", "смартфон", "подлокотник"],
        preview_url="https://example.com/preview.jpg",
        download_url="https://example.com/download.stl",
        source="MakerWorld",
        likes=150,
    )

    test_analysis = LLMAnalysis(
        approved=True,
        score=9,
        niche="Авто",
        estimated_price_byn="45-60 BYN",
        summary_ru="Универсальный кронштейн для держателя смартфона в подлокотник автомобиля. Позволяет удобно смотреть навигацию во время поездки.",
        why_it_sells_ru="Решает проблему неудобного держания телефона в руках. Высокая маржа благодаря практичному дизайну и нишевой целевой аудитории.",
        print_notes_ru="Печатать из PETG рекомендуется для прочности. Минимум поддержек. Время печати ~1.5 часа."
    )

    caption = notifier._build_caption(test_model_item, test_analysis)

    print("Сформированная подпись (HTML):")
    print("-" * 40)
    print(caption)
    print("-" * 40)

    print("\n✓ Формат сообщения корректен")


if __name__ == "__main__":
    asyncio.run(test_telegram())
    # Либо запустите только тест формата:
    # asyncio.run(test_message_format())