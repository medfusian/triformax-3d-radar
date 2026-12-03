#!/usr/bin/env python3
"""
Локальный прокси-мост для Playwright/Chrome.

Зачем: Chrome не поддерживает SOCKS5 с логином/паролем и сбрасывает
соединение (ERR_CONNECTION_RESET). Мост поднимает локальный HTTP-прокси
на 127.0.0.1 без авторизации и пробрасывает трафик в SCRAPER_PROXY
(HTTP или SOCKS5, с авторизацией или без).
"""

import asyncio
import base64
import logging
import ssl
import struct
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

BUFFER_SIZE = 65536


class ProxyBridgeError(RuntimeError):
    """Ошибка подключения к upstream-прокси."""


class ProxyBridge:
    """HTTP-прокси на loopback, туннелирующий трафик в upstream-прокси."""

    def __init__(self, upstream_url: str):
        self.upstream_url = upstream_url
        parts = urlsplit(upstream_url)
        if parts.scheme not in ("http", "https", "socks5", "socks5h"):
            raise ProxyBridgeError(f"Неподдерживаемая схема прокси: {parts.scheme}")
        if not parts.hostname or not parts.port:
            raise ProxyBridgeError("В SCRAPER_PROXY нужен host и port")

        self.scheme = parts.scheme
        self.host = parts.hostname
        self.port = parts.port
        self.username = parts.username or ""
        self.password = parts.password or ""
        self._server = None
        self.port_local = None

    async def start(self) -> int:
        self._server = await asyncio.start_server(self._handle_client, "127.0.0.1", 0)
        self.port_local = self._server.sockets[0].getsockname()[1]
        logger.info("Прокси-мост запущен: 127.0.0.1:%s -> %s", self.port_local, self.scheme)
        return self.port_local

    async def close(self):
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        upstream_writer = None
        try:
            header = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10)
            first_line = header.split(b"\r\n", 1)[0].decode("latin-1")
            method, target, version = first_line.split(" ", 2)

            if method.upper() == "CONNECT":
                host, port = self._split_host_port(target, 443)
                up_reader, upstream_writer = await self._open_tunnel(host, port)
                writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                await writer.drain()
            else:
                # Обычный HTTP-запрос в absolute-form: оставляем его прокси,
                # либо переписываем в origin-form и идём туннелем.
                parts = urlsplit(target)
                host = parts.hostname
                port = parts.port or (443 if parts.scheme == "https" else 80)
                if not host:
                    raise ProxyBridgeError("Не удалось разобрать URL запроса")

                if self.scheme in ("http", "https"):
                    up_reader, upstream_writer = await self._open_http_proxy()
                    if self.username and b"proxy-authorization:" not in header.lower():
                        token = base64.b64encode(
                            f"{self.username}:{self.password}".encode()
                        ).decode()
                        header = header.replace(
                            b"\r\n\r\n",
                            f"\r\nProxy-Authorization: Basic {token}\r\n\r\n".encode("latin-1"),
                        )
                    upstream_writer.write(header)
                    await upstream_writer.drain()
                else:
                    up_reader, upstream_writer = await self._open_tunnel(host, port)
                    path = parts.path or "/"
                    if parts.query:
                        path += "?" + parts.query
                    lines = header.split(b"\r\n")
                    lines[0] = f"{method} {path} {version}".encode("latin-1")
                    upstream_writer.write(b"\r\n".join(lines))
                    await upstream_writer.drain()

            await asyncio.gather(
                self._pipe(reader, upstream_writer),
                self._pipe(up_reader, writer),
            )
        except Exception as exc:
            logger.debug("Прокси-мост: соединение закрыто (%s: %s)", type(exc).__name__, exc)
        finally:
            for w in (upstream_writer, writer):
                if w is not None:
                    try:
                        w.close()
                    except Exception:
                        pass

    @staticmethod
    def _split_host_port(target: str, default_port: int):
        if target.startswith("["):
            host, _, rest = target[1:].partition("]")
            port = int(rest.lstrip(":") or default_port)
            return host, port
        host, sep, port = target.rpartition(":")
        if not sep:
            return target, default_port
        return host, int(port)

    async def _open_http_proxy(self):
        ssl_context = ssl.create_default_context() if self.scheme == "https" else None
        return await asyncio.open_connection(self.host, self.port, ssl=ssl_context)

    async def _open_tunnel(self, host: str, port: int):
        if self.scheme in ("socks5", "socks5h"):
            return await self._open_socks5(host, port)

        reader, writer = await self._open_http_proxy()
        auth = ""
        if self.username:
            token = base64.b64encode(f"{self.username}:{self.password}".encode()).decode()
            auth = f"Proxy-Authorization: Basic {token}\r\n"
        request = (
            f"CONNECT {host}:{port} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"{auth}"
            "\r\n"
        )
        writer.write(request.encode("latin-1"))
        await writer.drain()

        status_line = await reader.readuntil(b"\r\n")
        if b" 200 " not in status_line:
            # Дочитываем заголовки, чтобы корректно закрыть соединение.
            try:
                while (await reader.readuntil(b"\r\n")) != b"\r\n":
                    pass
            except Exception:
                pass
            writer.close()
            raise ProxyBridgeError(f"HTTP-прокси отказал: {status_line.decode('latin-1').strip()}")
        while (await reader.readuntil(b"\r\n")) != b"\r\n":
            pass
        return reader, writer

    async def _open_socks5(self, host: str, port: int):
        reader, writer = await asyncio.open_connection(self.host, self.port)

        methods = b"\x00\x02" if self.username else b"\x00"
        writer.write(b"\x05" + bytes([len(methods)]) + methods)
        await writer.drain()
        response = await reader.readexactly(2)
        if response[0] != 5 or response[1] == 0xFF:
            writer.close()
            raise ProxyBridgeError("SOCKS5: нет подходящего метода авторизации")

        if response[1] == 0x02:
            user = self.username.encode()
            password = self.password.encode()
            writer.write(b"\x01" + bytes([len(user)]) + user + bytes([len(password)]) + password)
            await writer.drain()
            auth_response = await reader.readexactly(2)
            if auth_response[1] != 0:
                writer.close()
                raise ProxyBridgeError("SOCKS5: неверный логин/пароль")

        host_bytes = host.encode("idna")
        writer.write(
            b"\x05\x01\x00\x03"
            + bytes([len(host_bytes)])
            + host_bytes
            + struct.pack("!H", port)
        )
        await writer.drain()

        reply = await reader.readexactly(4)
        if reply[1] != 0:
            writer.close()
            raise ProxyBridgeError(f"SOCKS5: ошибка подключения (код {reply[1]})")
        atyp = reply[3]
        if atyp == 1:
            await reader.readexactly(4)
        elif atyp == 3:
            length = (await reader.readexactly(1))[0]
            await reader.readexactly(length)
        elif atyp == 4:
            await reader.readexactly(16)
        await reader.readexactly(2)
        return reader, writer

    @staticmethod
    async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            while True:
                data = await reader.read(BUFFER_SIZE)
                if not data:
                    break
                writer.write(data)
                await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass


_bridge = None
_bridge_lock = None


async def ensure_bridge(upstream_url: str) -> ProxyBridge:
    """Возвращает уже запущенный мост для этого upstream (или создаёт его)."""
    global _bridge, _bridge_lock

    if _bridge_lock is None:
        _bridge_lock = asyncio.Lock()

    async with _bridge_lock:
        if _bridge is not None and _bridge.upstream_url == upstream_url and _bridge.port_local:
            return _bridge
        if _bridge is not None:
            await _bridge.close()
        _bridge = ProxyBridge(upstream_url)
        await _bridge.start()
        return _bridge
