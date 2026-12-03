#!/usr/bin/env python3
"""
Отправка моделей в Telegram через Bot API
"""

import html
import logging
import os
import re
import tempfile
from typing import Optional
from urllib.parse import urljoin

import httpx
from telegram import Bot
from telegram.error import TelegramError
from telegram.request import HTTPXRequest

from config import Config
from llm.base import LLMAnalysis
from scrapers.base import ModelItem

logger = logging.getLogger(__name__)

MAX_TELEGRAM_FILE_SIZE = 45 * 1024 * 1024


def _esc(value) -> str:
    """Экранирование для Telegram HTML."""
    return html.escape("" if value is None else str(value), quote=True)


class TelegramNotifier:
    """Уведомления о новых моделях через Telegram Bot API."""

    def __init__(self, config: Config):
        self.config = config
        self.bot: Optional[Bot] = None

    async def initialize(self):
        """Инициализация бота."""
        if not self.config.telegram_bot_token:
            logger.warning("TELEGRAM_BOT_TOKEN не настроен, отправка в Telegram отключена")
            return

        proxy = getattr(self.config, "telegram_proxy", None)
        if proxy:
            self.bot = Bot(
                token=self.config.telegram_bot_token,
                request=HTTPXRequest(proxy=proxy, connect_timeout=15, read_timeout=30),
            )
            logger.info("Telegram использует TELEGRAM_PROXY")
        else:
            self.bot = Bot(token=self.config.telegram_bot_token)

        # Проверяем подключение
        try:
            # python-telegram-bot v20: Bot может работать без Application, но initialize() полезен.
            try:
                await self.bot.initialize()
            except Exception:
                pass

            me = await self.bot.get_me()
            logger.info(f"Telegram бот инициализирован: @{me.username}")
        except TelegramError as e:
            logger.error(f"Ошибка подключения к Telegram: {e}")

    def _build_caption(self, model: ModelItem, analysis: LLMAnalysis) -> str:
        """Формирует подпись к фото в HTML-формате с экранированием."""
        niche_emoji = {
            "Авто": "🚗",
            "Инструмент": "🔧",
            "Декор": "🎨",
            "Быт": "🏠",
            "Гейминг": "🎮",
        }
        emoji = niche_emoji.get(analysis.niche, "✨")

        title = _esc(model.title)
        source = _esc(model.source)
        niche = _esc(analysis.niche)
        price = _esc(analysis.estimated_price_byn)
        summary = _esc(analysis.summary_ru)
        why = _esc(analysis.why_it_sells_ru)
        print_notes = _esc(analysis.print_notes_ru)
        url = _esc(model.url)

        caption = f"""
<b>🔥 {title}</b>

<b>📦 Площадка:</b> {source}
<b>{emoji} Ниша:</b> {niche}
<b>⭐ Оценка:</b> {analysis.score}/10

<b>💰 Ориент. цена:</b> {price}

<b>📝 Описание:</b>
{summary}

<b>❓ Почему продастся:</b>
{why}

<b>🖨️ Печать:</b>
{print_notes}

<b>🔗 Ссылка:</b> <a href="{url}">Перейти на модель</a>
"""
        return caption

    async def send_model(self, model: ModelItem, analysis: LLMAnalysis):
        """
        Отправляет модель в Telegram.

        1. Отправляет фото с подписью или текст
        2. Если есть download_url и файл < 45MB — отправляет документ
        """
        if not self.bot:
            raise RuntimeError("Telegram бот не инициализирован")

        chat_id = self.config.telegram_chat_id
        if not chat_id:
            raise RuntimeError("TELEGRAM_CHAT_ID не настроен")

        caption = self._build_caption(model, analysis)

        sent_primary = False

        # Отправляем фото. `disable_web_page_preview` НЕ передаётся в send_photo.
        if model.preview_url:
            try:
                await self.bot.send_photo(
                    chat_id=chat_id,
                    photo=model.preview_url,
                    caption=caption,
                    parse_mode="HTML",
                )
                logger.info(f"Отправлено фото: {model.title}")
                sent_primary = True
            except TelegramError as e:
                logger.error(f"Ошибка отправки фото: {e}")
                # Пробуем отправить без фото
                await self._send_text_message(chat_id=chat_id, text=caption)
                logger.info(f"Отправлено сообщение вместо фото: {model.title}")
                sent_primary = True

        if not sent_primary:
            await self._send_text_message(chat_id=chat_id, text=caption)
            logger.info(f"Отправлено текстовое сообщение: {model.title}")

        # Пытаемся скачать и отправить документ независимо от наличия превью.
        if model.download_url:
            doc_result = await self._try_send_document(model, analysis)
            if doc_result:
                logger.info(f"Отправлен документ: {model.title}")

    async def _send_text_message(self, chat_id: str, text: str):
        """Отправляет текстовое сообщение с HTML; fallback обёрнут в try/except."""
        try:
            await self.bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
        except TelegramError:
            # Последний fallback: без HTML/parse_mode, чтобы не умереть на entities.
            plain = html.unescape(re.sub(r'<[^>]+>', '', text))
            await self.bot.send_message(
                chat_id=chat_id,
                text=plain,
                disable_web_page_preview=True,
            )

    async def _try_send_document(self, model: ModelItem, analysis: LLMAnalysis) -> bool:
        """
        Пытается скачать файл и отправить как документ.

        Returns:
            True если успешно
        """
        if not self.bot or not model.download_url:
            return False

        tmp_path = None
        download_url = urljoin(model.url, model.download_url)

        try:
            proxy = self.config.https_proxy or self.config.http_proxy or None
            client_kwargs = {
                "follow_redirects": True,
                "timeout": 60.0,
                "trust_env": True,
            }
            if proxy:
                client_kwargs["proxy"] = proxy

            headers = {"User-Agent": self.config.user_agent or "Mozilla/5.0"}

            # httpx streaming: `client.stream`, а не `client.get(..., stream=True)`.
            async with httpx.AsyncClient(**client_kwargs) as client:
                async with client.stream("GET", download_url, headers=headers) as response:
                    if response.status_code != 200:
                        logger.debug(f"Не удалось скачать файл: {response.status_code}")
                        return False

                    # Проверяем размер (ограничение 45MB для Telegram)
                    content_length = response.headers.get('content-length')
                    if content_length:
                        try:
                            if int(content_length) > MAX_TELEGRAM_FILE_SIZE:
                                logger.debug(f"Файл слишком большой: {content_length} байт")
                                return False
                        except ValueError:
                            pass

                    # Сохраняем во временный файл. Читаем streaming и проверяем фактический размер.
                    with tempfile.NamedTemporaryFile(delete=False, suffix='.zip') as tmp:
                        tmp_path = tmp.name
                        total = 0
                        async for chunk in response.aiter_bytes():
                            total += len(chunk)
                            if total > MAX_TELEGRAM_FILE_SIZE:
                                logger.debug(f"Файл слишком большой при скачивании: {total} байт")
                                return False
                            tmp.write(chunk)

                    caption = f"📦 {_esc(model.title)} — файл для скачивания"

                    with open(tmp_path, 'rb') as f:
                        await self.bot.send_document(
                            chat_id=self.config.telegram_chat_id,
                            document=f,
                            caption=caption,
                            parse_mode="HTML",
                        )

                    return True

        except Exception as e:
            logger.error(f"Ошибка при отправке документа: {e}")
            return False
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    async def close(self):
        """Закрывает соединение с Telegram."""
        if self.bot:
            try:
                await self.bot.close()
            except Exception as e:
                # Flood control/сетевые ошибки при закрытии не должны ронять процесс.
                logger.debug(f"Ошибка закрытия Telegram: {type(e).__name__}: {e}")
            logger.info("Telegram соединение закрыто")
