# AGENTS.md — памятка для будущих сессий OpenCode

## Стек
- Python (asyncio).
- SQLite, база `models.db` (модели, вердикты LLM, дедупликация).
- `curl_cffi` с `impersonate="chrome"` для парсинга.
- Telegram Bot API для публикации отобранных моделей.
- OpenAI-совместимый клиент (`AsyncOpenAI`) для Google Gemini.

## Оборудование (фильтр отбора моделей)
- Открытый FDM-принтер, стол **180×180×180 мм**.
- Материалы: **PLA / PETG / TPU**.
- Без смолы (SLA/DLP) и без ABS/ASA (нет закрытой термокамеры).

## Прокси (разделены в `.env`)
- `SCRAPER_PROXY` — рабочий SOCKS5.
- `LLM_PROXY` — тот же рабочий SOCKS5. **Важно:** напрямую Gemini отдаёт 400 из-за региона, поэтому LLM только через прокси.
- `TELEGRAM_PROXY` — пустой, Telegram работает напрямую.
- Системный прокси на ПК не используется (`trust_env=False` в клиентах).
- Playwright/Chromium не используются: обе площадки работают через JSON/GraphQL.
  `proxy_bridge.py` остался только для legacy-парсеров.

## LLM
- Основная: `gemini-3.5-flash-lite` (500 RPD).
- Резервная: `gemini-3.1-flash-lite` (500 RPD).
- **Не переключать** на `gemini-3.8-flash` — там лимит всего 20 RPD.

## Парсинг
- Активны `ENABLED_SCRAPERS=makerworld,printables`.
- Источник 1 — MakerWorld, внутренний JSON API:
  `https://makerworld.com/api/v1/search-service/select/design2` с параметром `keyword=`.
- Без HTML-парсинга и без Playwright: обе площадки отдают JSON/GraphQL.
- Пул ключевых слов — `MAKERWORLD_KEYWORDS` (18 слов по разным нишам).
  На каждый запуск каждый парсер случайно берёт `KEYWORDS_PER_RUN=4` слова,
  чтобы выдача не приедалась.
- Дедупликация по URL **до** вызова LLM, отдельно по каждой площадке.
- Отклонённые модели сохраняются в БД с `approved=0` (не теряются).
- Второй источник — **Printables** через официальный внутренний GraphQL API
  `https://api.printables.com/graphql/` (`searchPrints2(query, limit, offset)`,
  поля `id, name, slug, likesCount, downloadCount, makesCount, images { filePath }`).
  Ссылка модели: `https://www.printables.com/model/{id}-{slug}`,
  обложка: `https://media.printables.com/{filePath}`. Ключевые слова —
  `PRINTABLES_KEYWORDS` (пусто = общий `MAKERWORLD_KEYWORDS`).
- Баланс 50/50: сначала отсеиваются URL, уже имеющиеся в `models.db`, по каждой
  площадке отдельно, и только потом свежие модели чередуются (round-robin).
  Так при `TARGET_APPROVED_PER_RUN=4` в подборке стабильно есть обе площадки.

## Цикл работы
- `TARGET_APPROVED_PER_RUN=4` — сколько одобренных моделей нужно за прогон.
- `MAX_ANALYZE_PER_RUN=18` — максимум вызовов LLM за прогон.
- `KEYWORDS_PER_RUN=4` — сколько случайных слов из пула брать на запуск.
- `SCRAPE_INTERVAL=720` — интервал между прогонами, 12 часов (2 раза в день).

## Docker
- `Dockerfile` — на `python:3.11-slim`, ставит `requirements.txt` (включая
  `curl_cffi`), без Playwright/Chromium.
- `docker-compose.yml`: `env_file: .env`, `restart: unless-stopped`,
  volume `./data:/app/data`, `DB_PATH=/app/data/models.db`.
- Если прокси задан как `127.0.0.1`/`localhost` (клиент на хосте), внутри
  контейнера его нужно заменить на `host.docker.internal`
  (в compose уже есть `extra_hosts: host.docker.internal:host-gateway`).

## Правила работы в проекте
- Не читать `.venv`, `__pycache__`, `models.db`, логи и старые тесты без прямой необходимости.
- Цены в `SYSTEM_PROMPT` (`llm/analyzer.py`) держать реалистичными для рынка BYN:
  мелкие аксессуары 10–25, средние изделия 20–45, крупные/модульные наборы 45–90 BYN.
