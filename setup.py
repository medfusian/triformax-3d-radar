#!/usr/bin/env python3
"""
Скрипт установки и инициализации 3D Model Radar
"""

import subprocess
import sys


def main():
    """Основная функция установки."""
    print("\n" + "=" * 60)
    print("  Установка 3D Model Radar")
    print("=" * 60)

    # Проверяем Python
    python_version = sys.version_info
    print(f"\nPython версия: {python_version.major}.{python_version.minor}.{python_version.micro}")

    if python_version.major < 3 or (python_version.major == 3 and python_version.minor < 11):
        print("[ERROR] Требуется Python 3.11+")
        return False

    print("✓ Версия Python подходит")

    # Шаг 1: Установка pip
    print("\n[1/3] Обновляем pip...")
    subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"], check=True)

    # Шаг 2: Установка зависимостей
    print("\n[2/3] Устанавливаем зависимости...")
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], check=True)
        print("✓ Зависимости установлены")
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] Ошибка установки зависимостей: {e}")
        return False

    # Шаг 3: Инициализация БД
    print("\n[3/3] Инициализируем базу данных...")
    try:
        subprocess.run([sys.executable, "init_db.py"], check=True)
        print("✓ База данных готова")
    except subprocess.CalledProcessError:
        print("⚠ База данных уже существует или ошибка инициализации")

    print("\n✓ Установка завершена. Скопируйте .env.example в .env и заполните секреты.")
    return True


def main_menu():
    """Главное меню установки."""
    print("\n" + "=" * 60)
    print("  3D Model Radar - Меню установки")
    print("=" * 60)

    print("\n1. Полная установка")
    print("2. Только установка pip зависимостей")
    print("3. Инициализация базы данных")
    print("4. Выход")

    choice = input("\nВыберите пункт (1-4): ").strip()

    if choice == "1":
        main()
    elif choice == "2":
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
    elif choice == "3":
        subprocess.run([sys.executable, "init_db.py"])
    else:
        print("Выход...")
        return

    print("\n✓ Готово!")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        main()
    else:
        main_menu()
