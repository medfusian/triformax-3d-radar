# 3D Model Radar - Docker Run Script
# Этот скрипт помогает запустить приложение в Docker

param(
    [string]$Action = "up",
    [string]$Mode = "detached"
)

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  3D Model Radar - Docker Manager" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Функция для проверки Docker
function Test-Docker {
    try {
        $dockerVersion = docker --version
        Write-Host "✓ Docker найден: $dockerVersion" -ForegroundColor Green
        return $true
    } catch {
        Write-Host "✗ Docker не установлен!" -ForegroundColor Red
        Write-Host "  Скачайте и установите: https://www.docker.com/products/docker-desktop" -ForegroundColor Yellow
        return $false
    }
}

# Функция для проверки .env файла
function Test-EnvFile {
    if (-not (Test-Path ".env")) then {
        Write-Host "✗ Файл .env не найден!" -ForegroundColor Red
        Write-Host "  Скопируйте конфигурацию:" -ForegroundColor Yellow
        Write-Host "  Copy .env.example .env" -ForegroundColor Gray
        Write-Host "  И заполните токены бота и API ключи" -ForegroundColor Gray
        return $false
    }
    Write-Host "✓ Файл .env найден" -ForegroundColor Green
    return $true
}

# Функция для сборки образа
function Build-Image {
    Write-Host "`nСборка Docker образа..." -ForegroundColor Cyan
    docker compose build --no-cache
    if ($LASTEXITCODE -eq 0) {
        Write-Host "✓ Образ успешно собран" -ForegroundColor Green
        return $true
    } else {
        Write-Host "✗ Ошибка сборки образа" -ForegroundColor Red
        return $false
    }
}

# Функция для запуска
function Start-Radar {
    param($Detached = $true)

    Write-Host "`nЗапуск 3D Model Radar..." -ForegroundColor Cyan

    if ($Detached) {
        docker compose up -d
    } else {
        docker compose up
    }

    if ($LASTEXITCODE -eq 0) {
        Write-Host "✓ Приложение запущено" -ForegroundColor Green
        Write-Host "`nПолезные команды:" -ForegroundColor Yellow
        Write-Host "  docker compose logs -f   # Просмотр логов" -ForegroundColor Gray
        Write-Host "  docker compose ps        # Статус контейнера" -ForegroundColor Gray
        Write-Host "  docker compose stop      # Остановить" -ForegroundColor Gray
        Write-Host "  docker compose down      # Остановить и удалить" -ForegroundColor Gray
        return $true
    } else {
        Write-Host "✗ Ошибка запуска" -ForegroundColor Red
        return $false
    }
}

# Функция для остановки
function Stop-Radar {
    Write-Host "`nОстановка 3D Model Radar..." -ForegroundColor Cyan
    docker compose down
    if ($LASTEXITCODE -eq 0) {
        Write-Host "✓ Приложение остановлено" -ForegroundColor Green
        return $true
    } else {
        Write-Host "✗ Ошибка остановки" -ForegroundColor Red
        return $false
    }
}

# Главное меню
switch ($Action) {
    "build" {
        if (Test-Docker -and Test-EnvFile) {
            Build-Image
        }
    }
    "up" {
        if (Test-Docker -and Test-EnvFile) {
            Start-Radar -Detached ($Mode -eq "detached")
        }
    }
    "down" {
        Stop-Radar
    }
    "logs" {
        docker compose logs -f
    }
    "status" {
        docker compose ps
    }
    "restart" {
        Stop-Radar
        Start-Radar -Detached $true
    }
    default {
        Write-Host "`nИспользование: .\docker-run.ps1 [команда]" -ForegroundColor Yellow
        Write-Host "`nКоманды:" -ForegroundColor Gray
        Write-Host "  up        # Запустить контейнер" -ForegroundColor Gray
        Write-Host "  down      # Остановить контейнер" -ForegroundColor Gray
        Write-Host "  build     # Собрать образ заново" -ForegroundColor Gray
        Write-Host "  logs      # Просмотреть логи (в режиме реального времени)" -ForegroundColor Gray
        Write-Host "  status    # Показать статус контейнера" -ForegroundColor Gray
        Write-Host "  restart   # Перезапустить контейнер" -ForegroundColor Gray
    }
}