"""
Точка входа polling-бота РПРЗ.

Рефакторинг handle_message (было: одна функция CC=36, CRAP=1332) в тонкий
диспетчер: спам-гейт → состояние диалога (route_text у small-хендлеров) →
кнопки навигации/экшенов → кнопки главного меню → фолбэк. Вся бизнес-логика
в bot/handlers/* и bot/services/*; тексты и клавиатуры 1-в-1 сохранены
pin-тестами tests/test_main_pinned_behavior.py.
"""
import os
import logging

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# Загружаем переменные окружения
load_dotenv()

# Создаем директорию для логов перед настройкой логирования
os.makedirs('logs', exist_ok=True)

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[
        logging.FileHandler('logs/app.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

from bot.utils.activity_logger import ActivityLogger
from bot.utils.state_manager import StateManager
from bot.utils.file_manager import FileManager
from bot.utils.keyboard_factory import KeyboardFactory
from bot.services.danger_report_service import DangerReportService
from bot.services.shelter_service import ShelterService
from bot.services.consultant_service import ConsultantService
from bot.services.history_service import HistoryService
from bot.handlers.danger_report_handler import DangerReportHandler
from bot.handlers.shelter_handler import ShelterHandler
from bot.handlers.consultant_handler import ConsultantHandler, DOC_PREFIX

SPAM_WARNING = "⚠️ Слишком много сообщений. Подождите минуту и попробуйте снова."
FALLBACK_HINT = "Пожалуйста, выберите одну из предложенных функций."
WELCOME = (
    "🛡️ Добро пожаловать в систему безопасности РПРЗ!\n\n"
    "Выберите нужную функцию:"
)
MENU_TITLE = "Главное меню"
MENU_HINT = "Пожалуйста, выберите функцию из главного меню."
BACK_BUTTONS = ("⬅️ Назад", "🏠⬅️ Главное меню", "⬅️🔙 Назад", "⬅️ Главное меню")
# Кнопка телефона → кому звоним (дубль handle_security_call/handle_safety_call
# на HEAD сведён в один параметризованный _call_stub).
CALL_STUBS = {
    "📞 Позвонить в службу безопасности": "службу безопасности",
    "📞 Позвонить в охрану труда": "охрану труда",
}


class BotDispatcher:
    """Собирает зависимости и роутит сообщения по small-хендлерам."""

    def __init__(self):
        self.logger = ActivityLogger()
        self.state_manager = StateManager()
        self.file_manager = FileManager()
        self.keyboard_factory = KeyboardFactory()

        self.danger_service = DangerReportService(self.file_manager, self.logger)
        self.shelter_service = ShelterService(self.file_manager, self.logger)
        self.consultant_service = ConsultantService(self.file_manager, self.logger)
        self.history_service = HistoryService(
            self.file_manager, self.logger, self.logger.log_file)

        self.danger_handler = DangerReportHandler(
            self.logger, self.state_manager, self.keyboard_factory,
            self.danger_service)
        self.shelter_handler = ShelterHandler(
            self.logger, self.state_manager, self.keyboard_factory,
            self.shelter_service)
        self.consultant_handler = ConsultantHandler(
            self.logger, self.state_manager, self.keyboard_factory,
            self.consultant_service)

        self._state_routes = {
            'danger_description': self.danger_handler,
            'danger_location': self.danger_handler,
            'danger_media': self.danger_handler,
            'danger_confirm': self.danger_handler,
            'shelter_location': self.shelter_handler,
            'consultant_menu': self.consultant_handler,
            'waiting_question': self.consultant_handler,
            'question_answered': self.consultant_handler,
        }
        self._entry_routes = {
            "❗ Сообщите об опасности": self.danger_handler.start,
            "🚨❗ Сообщите об опасности": self.danger_handler.start,
            "🏠 Ближайшее укрытие": self.shelter_handler.start,
            "🏠🛡️ Ближайшее укрытие": self.shelter_handler.start,
            "🧑‍🏫 Консультант по безопасности РПРЗ": self.consultant_handler.start,
            "🧑‍🏫📚 Консультант по безопасности РПРЗ": self.consultant_handler.start,
        }

    # ---------- главный диспетчер ----------

    async def handle_message(self, update: Update,
                             context: ContextTypes.DEFAULT_TYPE) -> None:
        """Диспетчер текста: состояние → кнопки → пункты меню → фолбэк."""
        user = update.effective_user
        text = update.message.text
        if not self.state_manager.check_spam_protection(user.id):
            await update.message.reply_text(
                SPAM_WARNING, reply_markup=self.keyboard_factory.create_main_menu())
            return
        logger.info(f"Пользователь {user.id} отправил сообщение: {text}")
        self.logger.log_activity(user.id, user.username, "text_message", text[:50])
        for dispatch in (self._dispatch_state, self._dispatch_button,
                         self._dispatch_entry):
            if await dispatch(update, context, text):
                return
        await update.message.reply_text(
            FALLBACK_HINT, reply_markup=self.keyboard_factory.create_main_menu())

    async def _dispatch_state(self, update, context, text) -> bool:
        handler = self._state_routes.get(self._current_state(update))
        if handler is None:
            return False
        return await handler.route_text(update, context)

    def _current_state(self, update) -> str:
        state = self.state_manager.get_user_state(update.effective_user.id)
        return state['state'] if state else ""

    async def _dispatch_button(self, update, context, text) -> bool:
        if text in BACK_BUTTONS:
            self.state_manager.clear_user_state(update.effective_user.id)
            await update.message.reply_text(
                MENU_TITLE, reply_markup=self.keyboard_factory.create_main_menu())
            return True
        if text in CALL_STUBS:
            await self._call_stub(update, CALL_STUBS[text])
            return True
        if await self.shelter_handler.handle_actions(update, context):
            return True
        if text.startswith(DOC_PREFIX):
            return await self.consultant_handler.handle_document_button(update, context)
        return False

    async def _dispatch_entry(self, update, context, text) -> bool:
        start = self._entry_routes.get(text)
        if start is None:
            return False
        await start(update, context)
        return True

    async def _call_stub(self, update, who: str) -> None:
        """Заглушка звонка (один метод вместо двух копий на HEAD)."""
        await update.message.reply_text(
            f"📞 **Звонок в {who}**\n\n"
            "Звонок (заглушка)\n"
            f"В реальной версии здесь будет номер телефона {who}.",
            reply_markup=self.keyboard_factory.create_back_to_main())

    # ---------- медиа и геолокация ----------

    async def handle_media(self, update: Update,
                           context: ContextTypes.DEFAULT_TYPE) -> None:
        state = self.state_manager.get_user_state(update.effective_user.id)
        if state and state['state'] == 'danger_media':
            await self.danger_handler.process_media(update, context)
        else:
            await update.message.reply_text(
                MENU_HINT, reply_markup=self.keyboard_factory.create_main_menu())

    async def handle_location(self, update: Update,
                              context: ContextTypes.DEFAULT_TYPE) -> None:
        await self.shelter_handler.process_location(update, context)

    # ---------- команды ----------

    async def start(self, update: Update,
                    context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        logger.info(f"Пользователь {user.id} ({user.username}) запустил бота")
        self.logger.log_activity(user.id, user.username, "start_command")
        await update.message.reply_text(
            WELCOME, reply_markup=self.keyboard_factory.create_main_menu())

    async def my_history(self, update: Update,
                         context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        self.logger.log_activity(user.id, user.username, "history_requested")
        try:
            activities = self.history_service.get_user_activities(user.id)
            text = self.history_service.format_activity_history(activities)
            if not activities:
                await update.message.reply_text(
                    text, reply_markup=self.keyboard_factory.create_main_menu())
            else:
                await self._send_long_text(update, text)
        except Exception as e:
            logger.error(f"Ошибка получения истории пользователя {user.id}: {e}")
            await update.message.reply_text(
                "❌ Ошибка получения истории. Попробуйте позже.",
                reply_markup=self.keyboard_factory.create_main_menu())

    async def _send_long_text(self, update, text: str) -> None:
        """Отправка длинной истории частями по ≤4000 символов."""
        if len(text) <= 4000:
            await update.message.reply_text(
                text, reply_markup=self.keyboard_factory.create_main_menu(),
                parse_mode='Markdown')
            return
        kb = self.keyboard_factory.create_main_menu()
        current = ""
        for part in text.split('\n\n'):
            if len(current + part) > 4000:
                await update.message.reply_text(current, reply_markup=kb,
                                                parse_mode='Markdown')
                current = part + "\n\n"
            else:
                current += part + "\n\n"
        if current.strip():
            await update.message.reply_text(current, reply_markup=kb,
                                            parse_mode='Markdown')


app = BotDispatcher()

# Совместимость: старый модульный контракт bot/main.py.
user_states = app.state_manager.user_states
check_spam_protection = app.state_manager.check_spam_protection
get_main_menu = app.keyboard_factory.create_main_menu


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await app.start(update, context)


async def my_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await app.my_history(update, context)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await app.handle_message(update, context)


async def handle_media(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await app.handle_media(update, context)


async def handle_location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await app.handle_location(update, context)


def main():
    # Получаем токен бота
    bot_token = os.getenv('BOT_TOKEN')
    if not bot_token:
        logger.error("BOT_TOKEN не найден в переменных окружения")
        return

    # Создаем приложение
    application = Application.builder().token(bot_token).build()

    # Добавляем обработчики
    application.add_handler(CommandHandler("start", app.start))
    application.add_handler(CommandHandler("my_history", app.my_history))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,
                                           app.handle_message))
    application.add_handler(MessageHandler(filters.PHOTO | filters.VIDEO,
                                           app.handle_media))
    application.add_handler(MessageHandler(filters.LOCATION,
                                           app.handle_location))

    # Запускаем бота
    logger.info("Запуск бота...")
    application.run_polling()


if __name__ == '__main__':
    main()
