# 3D Model Radar — Docker

## Быстрый старт

1. Подготовьте конфигурацию:

```bash
cp .env.example .env
# заполните LLM_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID и прокси
```

2. Соберите и запустите:

```bash
docker compose up -d --build
```

3. Проверьте статус и логи:

```bash
docker compose ps
docker compose logs -f
```

## Данные

- `./data/models.db` — SQLite-база (монтируется в `/app/data/models.db`).
- `./logs/` — логи контейнера.

База и `last_run_at` сохраняются между перезапусками и пересборками.

## Основные параметры

Все параметры задаются в `.env` (см. `.env.example`):

| Переменная | Описание | По умолчанию |
|------------|----------|--------------|
| `SCRAPE_INTERVAL` | Интервал между прогонами, минуты | 720 (12 часов) |
| `TARGET_APPROVED_PER_RUN` | Сколько одобренных моделей за прогон | 4 |
| `MAX_ANALYZE_PER_RUN` | Максимум вызовов LLM за прогон | 18 |
| `KEYWORDS_PER_RUN` | Случайных ключевых слов на запуск | 4 |
| `REQUEST_DELAY` | Пауза между запросами, сек | 3 |
| `DEBUG` | Подробные логи | false |

## Особенности

- Планировщик проверяет реальное время каждые 15 минут, поэтому прогоны не
  пропускаются после сна ПК.
- `restart: unless-stopped` — контейнер поднимается автоматически.
- В образ не устанавливаются Playwright/Chromium: обе площадки работают через
  JSON/GraphQL API.
- Для прокси на хосте используйте `host.docker.internal` вместо `127.0.0.1`.

## Полезные команды

```bash
docker compose logs --tail=100     # последние логи
docker compose restart             # перезапуск
docker compose down                # остановить и удалить контейнер
docker compose up -d --build       # пересобрать и запустить
```
