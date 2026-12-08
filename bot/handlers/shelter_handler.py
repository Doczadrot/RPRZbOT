"""
Обработчик "Ближайшее укрытие": шаг геолокации, список убежищ, экшены карты.

Вынесено из монолитного bot/main.py без изменения текстов и клавиатур
(pin-тесты tests/test_main_pinned_behavior.py).
"""
from telegram import Update
from telegram.ext import ContextTypes

from bot.base.base_handler import BaseHandler


class ShelterHandler(BaseHandler):
    """Поиск ближайшего укрытия."""

    def __init__(self, logger, state_manager, keyboard_factory, shelter_service):
        super().__init__(logger, state_manager)
        self.keyboard_factory = keyboard_factory
        self.shelter_service = shelter_service

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Кнопка '🏠 Ближайшее укрытие': лог + шаг геолокации."""
        user = update.effective_user
        self.logger.log_activity(user.id, user.username, "shelter_finder_started")
        self.state_manager.set_user_state(user.id, {
            'state': 'shelter_location',
            'data': {},
        })
        await update.message.reply_text(
            "🏠 **Ближайшее укрытие**\n\n"
            "Для поиска ближайших убежищ отправьте вашу геолокацию или "
            "пропустите этот шаг.",
            reply_markup=self.keyboard_factory.create_location_request(),
            parse_mode='Markdown',
        )

    async def route_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
        """Текст в shelter_location: кнопка геолокации или пропуск."""
        text = update.message.text
        if text == "📍 Отправить геолокацию":
            await update.message.reply_text(
                "Отправьте вашу геолокацию кнопкой ниже",
                reply_markup=self.keyboard_factory.create_location_send_button(),
            )
            return True
        if text in ["⏭️⏩ Пропустить", "⏭️ Пропустить"]:
            await self.show_shelters(update, context)
            return True
        return False

    async def handle_actions(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
        """Кнопки под карточкой убежища (заглушки карты, как на HEAD)."""
        text = update.message.text
        kb = self.keyboard_factory
        if text == "🔍 Показать на карте":
            await update.message.reply_text(
                "📍 **Местоположение убежища**\n\n"
                "Координаты: 55.7558, 37.6176 (заглушка)\n"
                "В реальной версии здесь будет отправлена геолокация убежища.",
                reply_markup=kb.create_back_to_main(),
                parse_mode='Markdown',
            )
        elif text == "🌐 Открыть в Яндекс.Картах":
            await update.message.reply_text(
                "🌐 **Ссылка на Яндекс.Карты**\n\n"
                "https://yandex.ru/maps/?pt=37.6176,55.7558&z=16&l=map\n"
                "В реальной версии здесь будет ссылка на конкретное убежище.",
                reply_markup=kb.create_back_to_main(),
                parse_mode='Markdown',
            )
        else:
            return False
        return True

    async def process_location(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Сообщение-геолокация: кэш координат + список убежищ."""
        user_id = update.effective_user.id
        user_state = self.state_manager.get_user_state(user_id)
        if not user_state or user_state['state'] != 'shelter_location':
            await update.message.reply_text(
                "Пожалуйста, выберите функцию из главного меню.",
                reply_markup=self.keyboard_factory.create_main_menu(),
            )
            return
        if update.message.location:
            user_state['data']['user_lat'] = update.message.location.latitude
            user_state['data']['user_lon'] = update.message.location.longitude
        await self.show_shelters(update, context)

    async def show_shelters(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Показать первые 3 убежища (фото, если файл есть) и снять состояние."""
        shelters = self.shelter_service.get_shelters()
        kb = self.keyboard_factory
        if not shelters:
            await update.message.reply_text(
                "❌ Информация об убежищах временно недоступна.",
                reply_markup=kb.create_back_to_main(),
            )
            return
        for shelter in shelters[:3]:
            text = f"🏠 **{shelter.name}**\n\n{shelter.description}\n\n"
            text += f"📍 Координаты: {shelter.lat}, {shelter.lon}"
            await self._send_shelter_card(update, shelter, text)
        self.state_manager.clear_user_state(update.effective_user.id)

    async def _send_shelter_card(self, update, shelter, text: str) -> None:
        """Карточка убежища: фото с подписью, при отсутствии файла — текст."""
        try:
            with open(shelter.photo_path, 'rb') as photo:
                await update.message.reply_photo(
                    photo=photo,
                    caption=text,
                    reply_markup=self.keyboard_factory.create_shelter_buttons(),
                    parse_mode='Markdown',
                )
        except FileNotFoundError:
            await update.message.reply_text(
                text,
                reply_markup=self.keyboard_factory.create_shelter_buttons(),
                parse_mode='Markdown',
            )
