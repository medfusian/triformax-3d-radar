@echo off
REM Запуск 3D Model Radar
REM Использование: run_radar.bat [--once] [--dry-run] [--debug]

title 3D Model Radar

cd /d "%~dp0"

echo.
echo ========================================
echo    3D Model Radar - Запуск
echo ========================================
echo.

REM Проверяем наличие .env файла
if not exist ".env" (
    echo [WARN] Файл .env не найден!
    echo Скопируйте конфигурацию: copy .env.example .env
    echo И заполните токены бота и API ключи.
    echo.
    pause
    exit /b 1
)

REM Запускаем приложение
python main.py %*

pause