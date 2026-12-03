# 3D Model Radar - Docker Image (Lightweight)
# Обе площадки (MakerWorld, Printables) работают через JSON/GraphQL API,
# поэтому Playwright и Chromium в образ не ставятся.
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# CA-сертификаты нужны для HTTPS (MakerWorld/Printables/Gemini/Telegram).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Зависимости (включая curl_cffi) — отдельным слоем для кеширования.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Исходный код
COPY . .

# Директории для базы и логов + права на entrypoint.
RUN mkdir -p /app/data /app/logs \
    && chmod +x /app/docker-entrypoint.sh /app/main.py /app/init_db.py

ENTRYPOINT ["/app/docker-entrypoint.sh"]

# По умолчанию запускаем в фоновом режиме
CMD ["python", "main.py"]
