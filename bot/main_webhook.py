"""Точка входа webhook для Railway (python-telegram-bot, режим сервера).

Why: предыдущая версия импортировала telebot и loguru, которых нет в
requirements.txt, и 11 функций из bot/handlers, отсутствовавших в репозитории.
Контейнер умирал на импорте. Теперь webhook построен поверх BotDispatcher из
bot/main.py: одна бизнес-логика для polling и webhook.
Proved: tests/test_webhook_entry.py (импорт, сборка application, регистрация
обработчиков); общий pytest-контракт bot/main.py не изменён.

Сервисные переменные Railway: BOT_TOKEN (обязательно), PORT (Railway задаёт сам),
RAILWAY_PUBLIC_DOMAIN (из Public Networking) либо WEBHOOK_URL целиком.
"""
import logging
import os

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s: %(message)s",
)
logger = logging.getLogger("main_webhook")


def webhook_url():
    full = os.getenv("WEBHOOK_URL")
    if full:
        return full
    domain = os.getenv("RAILWAY_PUBLIC_DOMAIN") or os.getenv("WEBHOOK_DOMAIN")
    if not domain:
        return None
    return "https://" + domain + "/webhook"


def run():
    from bot.main import build_application  # импорт после настройки логов

    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN не задан — добавьте в Railway Service Variables")
    url = webhook_url()
    if not url:
        raise RuntimeError(
            "Не задан RAILWAY_PUBLIC_DOMAIN или WEBHOOK_URL — включите "
            "Public Networking на сервисе и укажите домен"
        )
    port = int(os.getenv("PORT", "8080"))
    application = build_application(token)
    logger.info("Webhook-запуск на порту %s, адрес %s", port, url)
    application.run_webhook(
        listen="0.0.0.0",
        port=port,
        url_path="webhook",
        webhook_url=url,
    )


if __name__ == "__main__":
    os.makedirs("logs", exist_ok=True)
    run()
