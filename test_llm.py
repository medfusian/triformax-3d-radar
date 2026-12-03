#!/usr/bin/env python3
"""
Тестирование LLM-анализа 3D Model Radar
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
from llm.analyzer import LLMAnalyzer, SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from scrapers.base import ModelItem


async def test_llm_analysis():
    """Тестирует LLM-анализ моделей."""
    config = load_config()

    print("\n" + "="*60)
    print("  ТЕСТ LLM-АНАЛИЗА")
    print("="*60 + "\n")

    # Проверяем настройки
    if not config.llm_api_key:
        print("[ERROR] LLM_API_KEY не настроен в .env")
        print("Откройте .env и добавьте API ключ")
        print("\nПример для OpenAI:")
        print("LLM_BASE_URL=https://api.openai.com/v1")
        print("LLM_API_KEY=sk-...")
        print("LLM_MODEL=gpt-4o-mini")
        return

    # Создаём и инициализируем анализатор
    analyzer = LLMAnalyzer(config)
    await analyzer.initialize()

    # Тестовые модели
    test_models = [
        ModelItem(
            title="Кронштейн для держателя смартфона в подлокотник",
            url="https://www.makerworld.com/models/12345",
            description="Универсальный кронштейн для прикрепления смартфона к подлокотнику автомобиля. Позволяет удобно смотреть навигацию во время поездки.",
            tags=["авто", "кронштейн", "смартфон", "подлокотник"],
            preview_url="https://example.com/preview1.jpg",
            download_url="https://example.com/download1.stl",
            source="MakerWorld",
            likes=150,
        ),
        ModelItem(
            title="Брелок-светильник на ключ",
            url="https://www.thingiverse.com/thing:12345",
            description="Миниатюрный светильник который прикрепляется к ключам. Делает светлое освещение в темных местах.",
            tags=["брелок", "светильник", "ключи"],
            preview_url="https://example.com/preview2.jpg",
            source="Thingiverse",
            likes=50,
        ),
        ModelItem(
            title="Органайзер для инструмента на стену",
            url="https://cults3d.com/en/3d-model/tool/organizer",
            description="Модульный органайзер для систематизации инструмента на стене. Легко собирается по мере необходимости.",
            tags=["инструмент", "органайзер", "рабочее_место"],
            preview_url="https://example.com/preview3.jpg",
            download_url="https://example.com/download3.stl",
            source="Cults3D",
            likes=200,
        ),
    ]

    print(f"Тестируем {len(test_models)} моделей\n")

    for i, model in enumerate(test_models, 1):
        print(f"[{i}/{len(test_models)}] {model.title}")
        print(f"    Source: {model.source}")
        print(f"    Tags: {', '.join(model.tags)}")
        print(f"    Likes: {model.likes}")

        result = await analyzer.analyze_model(model)

        if result:
            status = "✓ ОДОБРЕНО" if result.approved else "✗ Отклонено"
            print(f"    {status}: score={result.score}, niche={result.niche}")
            print(f"    Цена: {result.estimated_price_byn}")
            print(f"    Summary: {result.summary_ru[:60]}...")
        else:
            print("    [ERROR] Не удалось получить ответ")

        print()

    await analyzer.close()

    print("="*60)
    print("  ✓ ТЕСТ LLM-АНАЛИЗА ЗАВЕРШЁН")
    print("="*60 + "\n")


async def test_prompt_format():
    """Показывает формат запроса к LLM."""
    print("\n" + "="*60)
    print("  ТЕСТ ФОРМАТА ЗАПРОСА (для отладки)")
    print("="*60 + "\n")

    from config import load_config
    from llm.analyzer import LLMAAnalyzer

    config = load_config()
    analyzer = LLMAAnalyzer(config)

    test_model = ModelItem(
        title="Пример модели для тестирования",
        url="https://example.com/test-model",
        description="Пример описания модели",
        tags=["авто", "тест"],
        preview_url="https://example.com/img.jpg",
        download_url="https://example.com/model.stl",
        source="TestSource",
        likes=100,
    )

    prompt = analyzer._build_prompt(test_model)

    print("Системный промт:")
    print("-" * 40)
    print(SYSTEM_PROMPT[:500] + "...")
    print("-" * 40)
    print()
    print("Юзер-промт:")
    print("-" * 40)
    print(prompt)
    print("-" * 40)


if __name__ == "__main__":
    asyncio.run(test_llm_analysis())