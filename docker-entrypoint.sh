#!/bin/sh
set -e

# Инициализируем базу данных при первом запуске.
# Путь берём из DB_PATH (в Docker это /app/data/models.db).
DB_FILE="${DB_PATH:-/app/data/models.db}"
if [ ! -f "$DB_FILE" ]; then
    echo "Инициализация базы данных: $DB_FILE"
    python init_db.py
fi

# Выполняем команду
exec "$@"
