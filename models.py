#!/usr/bin/env python3
"""
Модель данных и работа с базой данных SQLite
"""

import aiosqlite
import logging
from datetime import datetime
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)


class ModelDatabase:
    """Асинхронная работа с базой данных SQLite."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.db: Optional[aiosqlite.Connection] = None

    async def initialize(self):
        """Инициализация базы данных и создание таблиц."""
        self.db = await aiosqlite.connect(self.db_path)
        self.db.row_factory = aiosqlite.Row

        # Таблица для сохраненных моделей
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS models (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                tags TEXT,
                source TEXT NOT NULL,
                preview_url TEXT,
                download_url TEXT,
                likes INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                approved INTEGER DEFAULT 0,
                score INTEGER DEFAULT 0,
                niche TEXT,
                estimated_price TEXT,
                summary TEXT,
                why_it_sells TEXT,
                print_notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                analyzed_at TIMESTAMP,
                sent_to_telegram INTEGER DEFAULT 0
            )
        """)

        # Миграция для существующих БД: добавляем approved, если колонки ещё нет.
        try:
            await self.db.execute("ALTER TABLE models ADD COLUMN approved INTEGER DEFAULT 0")
        except Exception:
            pass
        await self.db.execute("UPDATE models SET approved=1 WHERE status='approved' AND approved=0")

        # Индексы для ускорения поиска
        await self.db.execute("CREATE INDEX IF NOT EXISTS idx_models_url ON models(url)")
        await self.db.execute("CREATE INDEX IF NOT EXISTS idx_models_source ON models(source)")
        await self.db.execute("CREATE INDEX IF NOT EXISTS idx_models_approved ON models(score) WHERE score >= 8")
        await self.db.execute("CREATE INDEX IF NOT EXISTS idx_models_unsent ON models(sent_to_telegram, status)")

        # Служебное состояние бота: last_run_at и прочие ключи.
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS bot_state (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        await self.db.commit()
        logger.info(f"База данных инициализирована: {self.db_path}")

    async def model_exists(self, url: str, require_sent: bool = False) -> bool:
        """Проверяет, существует ли модель в базе.

        require_sent=True проверяет, что модель уже отправлена в Telegram,
        чтобы не блокировать retry для sent_to_telegram=0.
        """
        if not self.db:
            return False

        if require_sent:
            sql = "SELECT 1 FROM models WHERE url = ? AND sent_to_telegram = 1"
        else:
            sql = "SELECT 1 FROM models WHERE url = ?"

        async with self.db.execute(sql, (url,)) as cursor:
            result = await cursor.fetchone()
            return result is not None

    async def count_models(self) -> int:
        """Возвращает количество моделей в базе."""
        if not self.db:
            return 0
        async with self.db.execute("SELECT COUNT(*) FROM models") as cursor:
            row = await cursor.fetchone()
            return int(row[0]) if row else 0

    async def save_model(
        self,
        model_item: 'ModelItem',
        analysis: 'LLMAnalysis'
    ) -> int:
        """
        Сохраняет модель и результат анализа в базу.

        ON CONFLICT(url) обновляет анализ, но не сбрасывает sent_to_telegram/created_at/id.

        Returns:
            ID сохраненной модели
        """
        if not self.db:
            raise RuntimeError("База данных не инициализирована")

        now = datetime.now()

        async with self.db.execute("""
            INSERT INTO models (
                url, title, description, tags, source, preview_url,
                download_url, likes, status, approved, score, niche,
                estimated_price, summary, why_it_sells, print_notes,
                created_at, analyzed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                title=excluded.title,
                description=excluded.description,
                tags=excluded.tags,
                source=excluded.source,
                preview_url=excluded.preview_url,
                download_url=excluded.download_url,
                likes=excluded.likes,
                status=excluded.status,
                approved=excluded.approved,
                score=excluded.score,
                niche=excluded.niche,
                estimated_price=excluded.estimated_price,
                summary=excluded.summary,
                why_it_sells=excluded.why_it_sells,
                print_notes=excluded.print_notes,
                analyzed_at=excluded.analyzed_at
        """, (
            model_item.url,
            model_item.title,
            model_item.description,
            ','.join(model_item.tags) if model_item.tags else None,
            model_item.source,
            model_item.preview_url,
            model_item.download_url,
            model_item.likes,
            'approved' if analysis.approved else 'rejected',
            1 if analysis.approved else 0,
            analysis.score,
            analysis.niche,
            analysis.estimated_price_byn,
            analysis.summary_ru,
            analysis.why_it_sells_ru,
            analysis.print_notes_ru,
            now,
            now
        )) as cursor:
            await self.db.commit()
            # На INSERT lastrowid заполнен; на UPDATE может быть 0/None.
            if cursor.lastrowid:
                return cursor.lastrowid

        async with self.db.execute("SELECT id FROM models WHERE url = ?", (model_item.url,)) as cursor:
            row = await cursor.fetchone()
            return int(row[0]) if row else 0

    async def get_all_models(self) -> list:
        """Возвращает все модели из базы."""
        if not self.db:
            return []

        async with self.db.execute("""
            SELECT * FROM models ORDER BY created_at DESC
        """) as cursor:
            return await cursor.fetchall()

    async def get_approved_models(self, limit: int = 100) -> list:
        """Возвращает одобренные и ещё не отправленные модели."""
        if not self.db:
            return []

        async with self.db.execute("""
            SELECT * FROM models
            WHERE status = 'approved' AND sent_to_telegram = 0
            ORDER BY created_at DESC
            LIMIT ?
        """, (limit,)) as cursor:
            return await cursor.fetchall()

    async def mark_as_sent(self, url: str):
        """Помечает модель как отправленную в Telegram."""
        if not self.db:
            return

        await self.db.execute(
            "UPDATE models SET sent_to_telegram = 1 WHERE url = ?",
            (url,)
        )
        await self.db.commit()

    async def get_state(self, key: str) -> Optional[str]:
        """Возвращает служебное значение из bot_state."""
        if not self.db:
            return None

        async with self.db.execute(
            "SELECT value FROM bot_state WHERE key = ?", (key,)
        ) as cursor:
            row = await cursor.fetchone()
            return str(row[0]) if row and row[0] is not None else None

    async def set_state(self, key: str, value: str):
        """Сохраняет служебное значение в bot_state."""
        if not self.db:
            return

        await self.db.execute("""
            INSERT INTO bot_state (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """, (key, value))
        await self.db.commit()

    async def get_last_run_at(self) -> Optional[datetime]:
        """Возвращает UTC-время последнего успешного прогона."""
        raw = await self.get_state("last_run_at")
        if not raw:
            return None
        try:
            return datetime.fromisoformat(raw)
        except (TypeError, ValueError):
            logger.warning(f"Некорректный last_run_at в bot_state: {raw!r}")
            return None

    async def set_last_run_at(self, when: Optional[datetime] = None):
        """Записывает UTC-время последнего успешного прогона."""
        when = when or datetime.utcnow()
        await self.set_state("last_run_at", when.isoformat(timespec="seconds"))

    async def close(self):
        """Закрывает соединение с базой данных."""
        if self.db:
            await self.db.close()
            logger.info("Соединение с базой данных закрыто")
