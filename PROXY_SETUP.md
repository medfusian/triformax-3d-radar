# Настройка прокси

Проект использует три независимых прокси, чтобы трафик парсеров, LLM и Telegram
не смешивался:

| Переменная | Для чего | Поведение по умолчанию |
|------------|----------|------------------------|
| `SCRAPER_PROXY` | MakerWorld, Printables | пусто = напрямую |
| `LLM_PROXY` | Gemini / OpenAI-совместимый API | пусто = напрямую |
| `TELEGRAM_PROXY` | Telegram Bot API | пусто = напрямую |

Формат значения:

```
socks5://user:pass@host:port
# или
http://user:pass@host:port
```

## Зачем разделять

- Gemini из некоторых регионов возвращает `400`, поэтому `LLM_PROXY` может быть
  обязательным, даже если парсеры работают напрямую.
- Telegram обычно доступен напрямую — `TELEGRAM_PROXY` можно оставить пустым.
- Прокси парсера не должен замедлять отправку сообщений и запросы к LLM.

## Docker

Если прокси-клиент запущен на хосте и в `.env` указан `127.0.0.1`/`localhost`,
внутри контейнера этот адрес указывает на сам контейнер. Замените его на
`host.docker.internal`:

```
SCRAPER_PROXY=socks5://user:pass@host.docker.internal:1080
```

В `docker-compose.yml` уже добавлен `extra_hosts` с `host.docker.internal:host-gateway`.

## Диагностика

```bash
# Проверить, что прокси отвечает (пример для SOCKS5)
curl --socks5-hostname user:pass@host:port https://httpbin.org/ip

# Логи приложения
docker compose logs -f
```

## Частые проблемы

- **403 / 429 от площадки** — прокси заблокирован или слишком «грязный»;
  попробуйте другой IP и увеличьте `REQUEST_DELAY`.
- **Таймауты** — увеличьте `REQUEST_TIMEOUT`.
- **Gemini 400** — запрос ушёл напрямую вместо `LLM_PROXY`; проверьте `.env`.
- **Обрыв TLS через SOCKS5 в Docker** — уменьшите MTU сети (в проекте уже
  выставлено `com.docker.network.driver.mtu: 1350`).
