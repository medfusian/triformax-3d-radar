#!/usr/bin/env python3
"""
Полный тест 3D Model Radar
Запускает все компоненты и выводит результат в консоль
"""

import argparse
import asyncio
import logging
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# Добавляем корень проекта в путь
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
    ]
)

from config import Config, load_config
from models import ModelDatabase
from scrapers.base import ModelItem, Scraper
from scrapers.makerworld import MakerWorldScraper
from scrapers.thingiverse import ThingiverseScraper
from scrapers.grand3dtoday import Grand3dtodayScraper
from scrapers.cults3d import Cults3dScraper
from scrapers.grabcad import GrabCADScraper
from llm.analyzer import LLMAnalyzer
from llm.base import LLMAnalysis
from telegram_notifier import TelegramNotifier


class TestRunner:
    """Тестовый runner для проверки всех компонентов."""

    def __init__(self, config: Config):
        self.config = config
        self.db = ModelDatabase(config.db_path)
        self.llm = LLMAnalyzer(config)
        self.telegram = TelegramNotifier(config)
        self.scrapers = []

    async def setup(self):
        """Инициализация компонентов."""
        print("\n" + "="*60)
        print("  ИНИЦИАЛИЗАЦИЯ 3D Model Radar (ТЕСТ)")
        print("="*60 + "\n")

        await self.db.initialize()
        print("✓ База данных инициализирована")

        await self.llm.initialize()
        print("✓ LLM клиент инициализирован")

        await self.telegram.initialize()
        if self.telegram.bot:
            print("✓ Telegram бот инициализирован")
        else:
            print("⚠ Telegram бот не инициализирован (тестируем формат)")

        self.scrapers = [
            MakerWorldScraper(self.config),
            ThingiverseScraper(self.config),
            Grand3dtodayScraper(self.config),
            Cults3dScraper(self.config),
            GrabCADScraper(self.config),
        ]
        print("✓ Парсеры настроены\n")

    async def run_scrape(self):
        """Запускает сбор моделей."""
        print("="*60)
        print("  СБОР МОДЕЛЕЙ")
        print("="*60 + "\n")

        all_models = []

        for scraper in self.scrapers:
            try:
                print(f"Парсим {scraper.name}...", end=" ")
                models = await scraper.scrape()
                print(f"✓ {len(models)} моделей")

                all_models.extend(models)

            except Exception as e:
                print(f"✗ Ошибка: {e}")

        print(f"\nИТОГО: {len(all_models)} моделей собрано\n")
        return all_models

    async def run_llm_analysis(self, models: list, dry_run: bool = True):
        """Анализирует модели через LLM."""
        if not models:
            print("Нет моделей для анализа")
            return []

        print("="*60)
        print("  LLM-АНАЛИЗ")
        print("="*60 + "\n")

        if not self.llm.client:
            print("⚠ LLM клиент не инициализирован (нет API ключа)")
            print("Пропускаем анализ...\n")

            # Имитируем одобренные модели для тестирования в правильном формате.
            demo_titles = [
                ("Кронштейн для держателя смартфона в подлокотник", "Авто", 9, "45-60 BYN"),
                ("Органайзер для инструмента на стену", "Инструмент", 8, "35-45 BYN"),
            ]
            demo_models = []
            for title, niche, score, price in demo_titles:
                model = ModelItem(title=title, url=f"https://example.com/{len(demo_models)+1}", source="Demo")
                analysis = LLMAnalysis(
                    approved=True,
                    score=score,
                    niche=niche,
                    estimated_price_byn=price,
                    summary_ru="Demo.",
                    why_it_sells_ru="Demo.",
                    print_notes_ru="Demo.",
                )
                demo_models.append({"model": model, "analysis": analysis})

            print("Demo модели (из-за отсутствия API ключа):")
            for item in demo_models:
                m = item["model"]
                a = item["analysis"]
                print(f"  ✓ {m.title} - score={a.score}, niche={a.niche}")

            return demo_models

        approved = []

        for model in models[:5]:  # Тестируем первые 5
            print(f"Анализируем: {model.title[:50]}...", end=" ")

            result = await self.llm.analyze_model(model)

            if result:
                if result.approved:
                    print(f"✓ ОДОБРЕНО (score={result.score})")
                    approved.append({
                        "model": model,
                        "analysis": result,
                    })
                else:
                    print(f"✗ Отклонено (score={result.score})")
            else:
                print("✗ Ошибка анализа")

        print(f"\nОдобрено: {len(approved)} моделей")
        return approved

    async def run_telegram_preview(self, approved_models: list):
        """Показывает превью сообщений в Telegram."""
        if not approved_models:
            return

        print("\n" + "="*60)
        print("  ПРЕВЬЮ СООБЩЕНИЙ В TELEGRAM")
        print("="*60 + "\n")

        for item in approved_models[:2]:  # Показываем первые 2
            model = item["model"]
            analysis = item["analysis"]

            print(f"--- {model.title} ---")

            # Собираем подпись
            niche_emoji = {
                "Авто": "🚗",
                "Инструмент": "🔧",
                "Декор": "🎨",
                "Быт": "🏠",
                "Гейминг": "🎮",
            }
            emoji = niche_emoji.get(analysis.niche, "✨")

            print(f"\n📦 Площадка: {model.source}")
            print(f"{emoji} Ниша: {analysis.niche}")
            print(f"⭐ Оценка: {analysis.score}/10")
            print(f"💰 Цена: {analysis.estimated_price_byn}")
            print(f"\n📝 Описание:\n{analysis.summary_ru}")
            print(f"\n❓ Почему продастся:\n{analysis.why_it_sells_ru}")
            print(f"\n🖨️ Печать:\n{analysis.print_notes_ru}")
            print(f"\n🔗 URL: {model.url}")

            print("\n" + "-"*40 + "\n")

    async def cleanup(self):
        """Очистка ресурсов."""
        await self.db.close()
        if self.llm.client:
            await self.llm.close()
        if self.telegram.bot:
            await self.telegram.close()


async def main():
    """Главная функция тестирования."""
    import argparse

    parser = argparse.ArgumentParser(description="Тест 3D Model Radar")
    parser.add_argument("--dry-run", action="store_true",
                       help="Тестовый запуск без записи в БД и отправки")
    parser.add_argument("--models-only", action="store_true",
                       help="Только сбор моделей")
    parser.add_argument("--llm-only", action="store_true",
                       help="Только LLM-анализ (требуются модели)")

    args = parser.parse_args()

    print("\n" + "="*60)
    print("  3D Model Radar - Полный тест")
    print("="*60)

    config = load_config()
    runner = TestRunner(config)

    try:
        await runner.setup()

        if args.models_only:
            await runner.run_scrape()
        elif args.llm_only:
            print("LLM-анализ требует моделей. Используйте --models-only или запустите без аргументов.")
        else:
            models = await runner.run_scrape()
            approved = await runner.run_llm_analysis(models, dry_run=args.dry_run)
            await runner.run_telegram_preview(approved)

    finally:
        await runner.cleanup()

    print("\n" + "="*60)
    print("  ✓ ТЕСТ ЗАВЕРШЁН")
    print("  Запуск: python main.py --dry-run")
    print("  Запуск: python main.py --once")
    print("="*60 + "\n")


if __name__ == "__main__":
    asyncio.run(main())