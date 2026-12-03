# 3D Model Radar

Автономный Telegram-бот, который ищет бесплатные 3D-модели на **MakerWorld** и
**Printables**, оценивает их коммерческий потенциал через **Google Gemini**
(OpenAI-совместимый API) и присылает лучшие карточки в Telegram.

Ориентирован на небольшую мастерскую: открытый FDM-принтер со столом
180×180×180 мм, материалы PLA / PETG / TPU, продажи в Беларуси (цены в BYN).

---

## Возможности

- **Два источника через внутренние API** — MakerWorld JSON API и Printables
  GraphQL (`searchPrints2`). Без HTML-парсинга, Playwright и Chromium.
- **`curl_cffi` с `impersonate="chrome"`** — обход TLS/JA3-фингерпринта.
- **Ротация категорий** — на каждый запуск случайно выбираются
  `KEYWORDS_PER_RUN` слов из общего пула ниш.
- **Баланс 50/50** — URL, уже имеющиеся в БД, отсеиваются отдельно по каждой
  площадке, затем свежие модели чередуются перед отправкой в LLM.
- **Дедупликация в SQLite** — включая отклонённые модели (`approved=0`), чтобы
  не тратить запросы LLM повторно.
- **Резервная LLM-модель** — при `429/503` автоматически переключается с
  основной на резервную.
- **Раздельные прокси** — `SCRAPER_PROXY`, `LLM_PROXY`, `TELEGRAM_PROXY`.
- **Умный планировщик** — каждые 15 минут проверяет `last_run_at` в SQLite по
  реальным часам. После сна ПК прогон не пропускается.
- **Docker** — лёгкий образ `python:3.11-slim`, база и состояние сохраняются в
  `./data`.

## Стек

| Компонент | Технология |
|-----------|------------|
| Язык | Python 3.11+ |
| HTTP / парсинг | `httpx`, `curl_cffi` |
| Источники | MakerWorld JSON API, Printables GraphQL |
| База данных | SQLite (`aiosqlite`) |
| LLM | OpenAI-совместимый клиент → Google Gemini |
| Telegram | `python-telegram-bot` |
| Логирование | `loguru` |
| Деплой | Docker / Docker Compose |

## Быстрый старт

### Docker (рекомендуется)

```bash
git clone https://github.com/<your-username>/TriFormax.git
cd TriFormax

cp .env.example .env
# заполните LLM_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID и прокси

docker compose up -d --build
docker compose logs -f
```

База сохраняется в `./data/models.db`, контейнер перезапускается автоматически
(`restart: unless-stopped`).

### Локальный запуск

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
python init_db.py

python main.py             # фоновый режим
python main.py --once      # один прогон (для cron)
python main.py --once --dry-run   # без записи в БД и отправки в Telegram
python main.py --mock-data        # локальные тестовые модели
python main.py --mock-llm         # без реальных запросов к LLM
```

## Переменные окружения

Полный список с комментариями — в [`.env.example`](.env.example).

| Переменная | Назначение | По умолчанию |
|------------|------------|--------------|
| `DB_PATH` | Путь к SQLite-базе | `models.db` |
| `SCRAPE_INTERVAL` | Интервал между прогонами, минуты | `720` |
| `TARGET_APPROVED_PER_RUN` | Сколько одобренных моделей за прогон | `4` |
| `MAX_ANALYZE_PER_RUN` | Максимум вызовов LLM за прогон | `18` |
| `KEYWORDS_PER_RUN` | Случайных ключевых слов на запуск | `4` |
| `MAKERWORLD_KEYWORDS` | Пул ниш через запятую | 18 слов |
| `PRINTABLES_KEYWORDS` | Пул для Printables (пусто = общий) | — |
| `ENABLED_SCRAPERS` | Включённые площадки | `makerworld,printables` |
| `LLM_BASE_URL` | OpenAI-совместимый endpoint | `https://api.openai.com/v1` |
| `LLM_API_KEY` | Ключ LLM API | — |
| `LLM_MODEL` | Основная модель | `gpt-4o-mini` |
| `LLM_FALLBACK_MODEL` | Резервная модель при 429/503 | `gemini-3.1-flash-lite` |
| `TELEGRAM_BOT_TOKEN` | Токен Telegram-бота | — |
| `TELEGRAM_CHAT_ID` | ID чата для отправки | — |
| `SCRAPER_PROXY` | Прокси для парсеров | пусто |
| `LLM_PROXY` | Прокси для LLM API | пусто |
| `TELEGRAM_PROXY` | Прокси для Telegram | пусто |

> Секреты храните только в `.env`. Файл исключён из git.

## Как работает цикл

1. Планировщик проверяет `last_run_at` в таблице `bot_state`.
2. Если прошло `SCRAPE_INTERVAL` минут — запускается сбор.
3. Каждый парсер берёт 4 случайных ключевых слова из пула.
4. Уже известные URL отсеиваются **до** LLM, отдельно по каждой площадке.
5. Оставшиеся модели чередуются (MakerWorld / Printables / …).
6. LLM оценивает модель по фильтрам оборудования и маржинальности.
7. Одобренные сохраняются и отправляются в Telegram, отклонённые — в БД с
   `approved=0`.
8. После успешного прогона обновляется `last_run_at` (UTC).

## Структура проекта

```
main.py               — цикл, планировщик, оркестрация
config.py             — конфигурация из .env
models.py             — SQLite: модели и bot_state
llm/analyzer.py       — системный промпт и вызов LLM
scrapers/makerworld.py — MakerWorld JSON API
scrapers/printables.py — Printables GraphQL API
scrapers/base.py      — общий HTTP-слой (curl_cffi, httpx)
telegram_notifier.py  — отправка карточек
Dockerfile            — образ python:3.11-slim
docker-compose.yml    — запуск, volume, рестарт, MTU
```

## Ограничения

- Проект использует внутренние API площадок; их схемы могут меняться без
  предупреждения.
- Соблюдайте правила площадок и не создавайте чрезмерную нагрузку.
- Цены и коммерческие оценки носят рекомендательный характер.

## Лицензия

Проект распространяется в образовательных целях. Добавьте выбранную лицензию
перед публикацией (например, MIT).
