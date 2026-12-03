# install_deps.ps1
# Скрипт для установки всех зависимостей 3D Model Radar

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Установка зависимостей 3D Model Radar" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
echo.

# Проверяем Python
python --version
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Python не найден! Установите Python 3.11+" -ForegroundColor Red
    exit 1
}

echo.
Write-Host "[1/2] Установка pip зависимостей..." -ForegroundColor Green
pip install --upgrade pip
pip install -r requirements.txt

if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Ошибка установки pip зависимостей!" -ForegroundColor Red
    exit 1
}

echo.
Write-Host "[2/2] Инициализация базы данных..." -ForegroundColor Green
python init_db.py

echo.
Write-Host "========================================" -ForegroundColor Green
Write-Host "  ✓ Все зависимости установлены!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
echo.
Write-Host "Далее:" -ForegroundColor Yellow
echo "1. Скопируйте конфигурацию: copy .env.example .env"
Write-Host "2. Заполните токены бота, API-ключи и прокси"
echo.
Write-Host "Запуск: python main.py --dry-run" -ForegroundColor Cyan