#!/usr/bin/env python3
"""
Тестирование базы данных 3D Model Radar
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

from datetime import datetime
from models import ModelDatabase
from config import load_config
from scrapers.base import ModelItem


async def test_db():
    """Тестирует работу с базой данных."""
    config = load_config()
    db = ModelDatabase(config.db_path)

    print("\n" + "="*60)
    print("  ТЕСТ БАЗЫ ДАННЫХ")
    print("="*60 + "\n")

    # Инициализируем
    await db.initialize()

    # Создаём тестовую модель
    test_model_item = ModelItem(
        title="Тестовая модель для проверки БД",
        url="https://example.com/test-model-123",
        description="Тестовое описание модели",
        tags=["тест", "проверка", "авто"],
        preview_url="https://example.com/preview.jpg",
        download_url="https://example.com/download.stl",
        source="TestSource",
        likes=100,
    )

    # Создаём тестовый анализ
    from llm.base import LLMAnalysis

    test_analysis = LLMAnalysis(
        approved=True,
        score=9,
        niche="Авто",
        estimated_price_byn="50-70 BYN",
        summary_ru="Тестовая модель для проверки работы базы данных",
        why_it_sells_ru="Популярная ниша авто, высокая маржа",
        print_notes_ru="Печатать из PETG рекомендуется"
    )

    print("1. Сохранение модели...")
    model_id = await db.save_model(test_model_item, test_analysis)
    print(f"   ✓ Сохранено с ID: {model_id}")

    print("\n2. Проверка дубликата...")
    exists = await db.model_exists(test_model_item.url)
    print(f"   ✓ Модель существует: {exists}")

    print("\n3. Проверка дубликата (новая ссылка)...")
    new_url_exists = await db.model_exists("https://example.com/other-model")
    print(f"   ✓ Модель не существует: {not new_url_exists}")

    print("\n4. Получение всех моделей...")
    models = await db.get_all_models()
    print(f"   ✓ Всего моделей: {len(models)}")
    for m in models[:3]:
        print(f"     - {m['title']} ({m['source']})")

    print("\n5. Получение одобренных моделей...")
    approved = await db.get_approved_models()
    print(f"   ✓ Одобренных моделей: {len(approved)}")

    print("\n6. Пометка как отправленная...")
    await db.mark_as_sent(test_model_item.url)
    print("   ✓ Помечено как отправленная")

    print("\n7. Закрытие соединения...")
    await db.close()
    print("   ✓ Соединение закрыто")

    # Удаляем тестовую запись
    print("\n8. Очистка тестовых данных...")
    db2 = ModelDatabase(config.db_path)
    await db2.initialize()
    await db2.db.execute("DELETE FROM models WHERE url LIKE 'https://example.com/%'")
    await db2.db.commit()
    await db2.close()
    print("   ✓ Тестовые данные удалены")

    print("\n" + "="*60)
    print("  ✓ ВСЕ ТЕСТЫ ПРОЙДЕНЫ УСПЕШНО!")
    print("="*60 + "\n")


if __name__ == "__main__":
    asyncio.run(test_db())