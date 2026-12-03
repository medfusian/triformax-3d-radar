#!/usr/bin/env python3
"""
Инициализация базы данных 3D Model Radar
"""

import asyncio
import os
import sys

# Добавляем корень проекта в путь
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from models import ModelDatabase
from config import load_config


async def init_db():
    """Инициализирует базу данных."""
    config = load_config()
    db = ModelDatabase(config.db_path)

    print(f"Инициализация базы данных: {config.db_path}")

    await db.initialize()

    print("✓ База данных готова к использованию")

    await db.close()


if __name__ == "__main__":
    asyncio.run(init_db())