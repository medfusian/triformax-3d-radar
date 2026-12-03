#!/usr/bin/env python3
"""
Базовый класс для парсеров
"""

import abc
import asyncio
import logging
import random
from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import urljoin

import httpx
from pydantic import BaseModel

try:
    from curl_cffi.requests import AsyncSession as CurlCffiAsyncSession
except ImportError:  # curl_cffi опционален: без него работает обычный httpx
    CurlCffiAsyncSession = None

logger = logging.getLogger(__name__)


@dataclass
class ModelItem:
    """Данные о 3D-модели."""
    title: str
    url: str
    description: str = ""
    tags: List[str] = field(default_factory=list)
    preview_url: Optional[str] = None
    download_url: Optional[str] = None
    source: str = ""
    likes: int = 0
    downloads: int = 0
    prints: int = 0
    collections: int = 0
    downloaded: bool = False

    def to_dict(self) -> dict:
        """Преобразует в словарь."""
        return {
            "title": self.title,
            "url": self.url,
            "description": self.description,
            "tags": self.tags,
            "preview_url": self.preview_url,
            "download_url": self.download_url,
            "source": self.source,
            "likes": self.likes,
            "downloads": self.downloads,
            "prints": self.prints,
            "collections": self.collections,
        }


class PlaywrightResponse:
    """Минимальная обёртка ответа Playwright совместимая с httpx.Response."""

    def __init__(self, text: str, status: int, headers: Optional[dict] = None, url: str = ""):
        self.text = text
        self.status = status
        self.status_code = status
        self.headers = headers or {}
        self.url = url


class Scraper(abc.ABC):
    """Абстрактный базовый класс для парсеров."""

    # Если True — сначала пробуем curl_cffi с TLS-отпечатком Chrome.
    PREFER_CURL_CFFI = False

    # Реалистичные User-Agent'и для разных сайтов
    USER_AGENTS = {
        "default": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "makerworld": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.2210.61",
        "thingiverse": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "3dtoday": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
        "grand3dtoday": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
        "cults3d": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "grabcad": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    }

    def __init__(self, config):
        self.config = config
        self.name = self.__class__.__name__

    @abc.abstractmethod
    async def scrape(self) -> List[ModelItem]:
        """Собирает список 3D-моделей с площадки."""
        pass

    def _get_site_name(self) -> str:
        """Определяет имя сайта для выбора User-Agent."""
        return self.name.replace("Scraper", "").lower()

    def _get_default_headers(self) -> dict:
        """Возвращает заголовки запросов по умолчанию с реалистичным User-Agent."""
        site_name = self._get_site_name()
        user_agent = self.config.user_agent or self.USER_AGENTS.get(site_name, self.USER_AGENTS["default"])

        return {
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,ru-RU;q=0.8,ru;q=0.7",
            # Не объявляем Brotli/Zstandard вручную: httpx сам выставит поддерживаемые кодеки.
            "Connection": "keep-alive",
            "Referer": "https://www.google.com/",
            "DNT": "1",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
        }

    def _get_proxy(self) -> Optional[str]:
        """Возвращает явный proxy URL. httpx также читает *_PROXY из окружения."""
        return self.config.https_proxy or self.config.http_proxy or None

    def _get_httpx_kwargs(self, **kwargs) -> dict:
        """Общие параметры httpx.AsyncClient для всех парсеров."""
        data = {
            "follow_redirects": True,
            "timeout": self.config.request_timeout,
            "trust_env": True,
        }
        proxy = self._get_proxy()
        if proxy:
            data["proxy"] = proxy
        data.update(kwargs)
        return data

    def _curl_cffi_proxy(self) -> Optional[str]:
        """curl_cffi: socks5h = удалённый DNS, иначе Cloudflare видит локальный IP."""
        proxy = self._get_proxy()
        if not proxy:
            return None
        if proxy.startswith("socks5://"):
            return "socks5h://" + proxy[len("socks5://"):]
        return proxy

    async def _curl_cffi_get(self, url: str, headers: Optional[dict] = None):
        """GET через curl_cffi с impersonate='chrome' (обход TLS/JA3-фингерпринта)."""
        if CurlCffiAsyncSession is None:
            return None

        kwargs = {
            "impersonate": "chrome",
            "timeout": max(20, self.config.request_timeout),
        }
        proxy = self._curl_cffi_proxy()
        if proxy:
            kwargs["proxy"] = proxy

        try:
            async with CurlCffiAsyncSession(**kwargs) as session:
                response = await session.get(
                    url,
                    headers=headers or self._get_default_headers(),
                )
            return response
        except Exception as e:
            logger.debug(f"curl_cffi не смог загрузить {url}: {type(e).__name__}: {e}")
            return None

    async def _curl_cffi_post(self, url: str, json_body: Optional[dict] = None,
                              headers: Optional[dict] = None):
        """POST JSON через curl_cffi с impersonate='chrome' (GraphQL API)."""
        if CurlCffiAsyncSession is None:
            return None

        kwargs = {
            "impersonate": "chrome",
            "timeout": max(20, self.config.request_timeout),
        }
        proxy = self._curl_cffi_proxy()
        if proxy:
            kwargs["proxy"] = proxy

        try:
            async with CurlCffiAsyncSession(**kwargs) as session:
                response = await session.post(
                    url,
                    json=json_body,
                    headers=headers or self._get_default_headers(),
                )
            return response
        except Exception as e:
            logger.debug(f"curl_cffi POST не смог загрузить {url}: {type(e).__name__}: {e}")
            return None

    async def _delayed_request(self, client, method: str, url: str, **kwargs):
        """Запрос с задержкой для обхода блокировок."""
        delay = self.config.request_delay + random.uniform(0, self.config.request_delay)
        await asyncio.sleep(max(1, delay))

        caller_headers = kwargs.get("headers") or {}
        try:
            caller_headers = dict(caller_headers)
        except Exception:
            caller_headers = {}

        # Пользовательские заголовки имеют приоритет, дефолты не затирают Authorization и т.п.
        kwargs["headers"] = {**self._get_default_headers(), **caller_headers}
        kwargs.setdefault("timeout", self.config.request_timeout)

        response = await client.request(method, url, **kwargs)
        return response

    async def _make_request(self, client, url: str, retries: Optional[int] = None) -> Optional[object]:
        """
        Сделать запрос с обработкой ошибок, retry и Playwright-fallback.

        Возвращает response object или None.
        """
        if retries is None:
            retries = self.config.max_retries

        # Для сайтов с Cloudflare/JA3 сначала идём через curl_cffi.
        # Возвращаем даже 403/400, чтобы не ждать таймаут httpx: решение
        # о блокировке принимает _is_blocked у вызывающего кода.
        if self.PREFER_CURL_CFFI:
            cffi_response = await self._curl_cffi_get(url)
            if cffi_response is not None:
                status = getattr(cffi_response, "status_code", None)
                logger.debug(f"curl_cffi {url} -> HTTP {status}")
                return cffi_response

        last_response = None

        for attempt in range(max(1, retries)):
            try:
                response = await self._delayed_request(client, "GET", url)
                last_response = response
                status = getattr(response, "status_code", getattr(response, "status", None))

                if status == 200 and not self._is_blocked(response):
                    return response

                # Для Cloudflare/403/429/503 пробуем реальный браузер (но не зависаем навсегда).
                if self._is_blocked(response):
                    try:
                        pw_response = await asyncio.wait_for(self._try_playwright(url), timeout=60)
                        if pw_response is not None and not self._is_blocked(pw_response):
                            return pw_response
                    except Exception:
                        pass

                if attempt < retries - 1:
                    backoff = (2 ** attempt) + random.uniform(0, 1)
                    await asyncio.sleep(min(backoff, 5))
                    continue

            except Exception:
                if attempt < retries - 1:
                    await asyncio.sleep(1 + random.uniform(0, 1))
                    continue

        # Финальная попытка через Playwright, если httpx не смог получить чистую страницу.
        try:
            pw_response = await asyncio.wait_for(self._try_playwright(url), timeout=60)
            if pw_response is not None and not self._is_blocked(pw_response):
                return pw_response
        except Exception:
            pass

        return None

    def _is_blocked(self, response) -> bool:
        """Проверяет, заблокирован ли запрос, включая Cloudflare-challenge."""
        if response is None:
            return True

        status = getattr(response, "status_code", getattr(response, "status", None))
        if status in [401, 403, 407, 429, 503]:
            return True

        text = getattr(response, "text", "") or ""
        lowered = text.lower()
        markers = [
            "access denied",
            "blocked",
            "captcha",
            "cf-challenge",
            "cf-ray",
            "cloudflare",
            "checking your browser",
            "attention required",
            "just a moment",
            "verify you are human",
        ]
        return any(marker in lowered for marker in markers)

    async def _try_playwright(self, url: str) -> Optional[object]:
        """
        Альтернативный метод получения страницы через Playwright.
        Возвращает объект совместимый с httpx.Response.
        """
        try:
            from playwright.async_api import async_playwright

            site_name = self._get_site_name()
            user_agent = self.config.user_agent or self.USER_AGENTS.get(site_name, self.USER_AGENTS["default"])
            proxy = self._get_proxy()
            headless = getattr(self.config, "headless", True)

            # Chrome не умеет SOCKS5 с логином/паролем и рвёт соединение.
            # Поднимаем локальный мост 127.0.0.1:<port> без авторизации.
            launch_args = ["--disable-ipv6", "--disable-quic"]
            if proxy:
                from proxy_bridge import ensure_bridge

                bridge = await ensure_bridge(proxy)
                launch_args.append(f"--proxy-server=http://127.0.0.1:{bridge.port_local}")

            launch_kwargs = {"headless": headless, "args": launch_args}

            browser = None
            async with async_playwright() as p:
                try:
                    browser = await p.chromium.launch(**launch_kwargs)
                except Exception:
                    # Если не скачался встроенный Chromium, пробуем системный Chrome.
                    alt_kwargs = dict(launch_kwargs)
                    alt_kwargs["channel"] = "chrome"
                    browser = await p.chromium.launch(**alt_kwargs)
                context = await browser.new_context(
                    user_agent=user_agent,
                    ignore_https_errors=True,
                    extra_http_headers={
                        k: v for k, v in self._get_default_headers().items()
                        if k.lower() not in {"accept-encoding", "connection", "content-length"}
                    },
                )
                page = await context.new_page()

                try:
                    response = await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    # Дать JS-challenge/странице дорисоваться, но не зависать на networkidle.
                    try:
                        await page.wait_for_timeout(1000)
                    except Exception:
                        pass

                    content = await page.content()
                    status = response.status if response else 200
                    headers = response.headers if response else {}

                    pw_response = PlaywrightResponse(
                        text=content,
                        status=status,
                        headers=dict(headers),
                        url=page.url,
                    )

                    if response and response.status == 200 and not self._is_blocked(pw_response):
                        return pw_response

                    # Даже если HTTP status не 200, но страница отрисовалась без challenge, иногда полезно вернуть контент.
                    if content and not self._is_blocked(pw_response):
                        return pw_response

                finally:
                    await context.close()

        except Exception:
            return None
        finally:
            try:
                if browser is not None:
                    await browser.close()
            except Exception:
                pass

        return None
