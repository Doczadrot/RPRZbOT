"""
Обработчик сообщений об опасности (поток danger_description → location →
media → confirm → отправка).

Публичный контракт для диспетчера bot/main.py:
- start(update, context) — нажатие кнопки "Сообщите об опасности";
- route_text(update, context) -> bool — обработка текста, пока пользователь
  в danger_* состоянии; True = сообщение потреблено;
- process_media(update, context) — фото/видео в danger_media.
Возврат bool нужен, чтобы диспетчер мог продолжить навигацию, когда кнопка
не распознана (так же себя вёл старый монолитный handle_message).
"""
from telegram import Update
from telegram.ext import ContextTypes

from bot.base.base_handler import BaseHandler
from bot.interfaces import IStateManager, IKeyboardFactory
from bot.services.danger_report_service import DangerReportService
from bot.models.user_state import DangerReportData

ATTACH_HINT = "Прикрепите фото или видео к следующему сообщению"


class DangerReportHandler(BaseHandler):
    """Обработчик сообщений об опасности"""

    def __init__(self, logger, state_manager: IStateManager,
                 keyboard_factory: IKeyboardFactory, danger_service: DangerReportService):
        super().__init__(logger, state_manager)
        self.keyboard_factory = keyboard_factory
        self.danger_service = danger_service

    async def handle(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Точка входа как команда: старт потока или продолжение диалога."""
        self.logger.log_activity(
            update.effective_user.id,
            update.effective_user.username,
            "danger_report_started",
            self._get_payload_summary(update),
        )
        await self._start_danger_report(update, context)

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Кнопка '❗ Сообщите об опасности': лог + первый шаг."""
        user = update.effective_user
        self.logger.log_activity(user.id, user.username, "danger_report_started")
        await self._start_danger_report(update, context)

    async def route_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
        """Обработать текст в danger_* состоянии; True, если потреблено."""
        user_state = self.state_manager.get_user_state(update.effective_user.id)
        if not user_state:
            return False
        state = user_state['state']
        data = user_state['data']
        if state == 'danger_description':
            await self._handle_description(update, context, data)
            return True
        if state == 'danger_location':
            await self._handle_location(update, context, data)
            return True
        if state == 'danger_media':
            return await self._handle_media(update, context, data)
        if state == 'danger_confirm':
            return await self._handle_confirmation(update, context, data)
        return False

    async def _start_danger_report(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Начать процесс сообщения об опасности."""
        self.state_manager.set_user_state(update.effective_user.id, {
            'state': 'danger_description',
            'data': {},
        })
        await update.message.reply_text(
            "🚨 **Сообщение об опасности**\n\n"
            "Опишите, что произошло. Будьте максимально конкретны:\n"
            "• Что именно случилось?\n"
            "• Когда это произошло?\n"
            "• Есть ли пострадавшие?",
            reply_markup=self.keyboard_factory.create_back_button(),
            parse_mode='Markdown',
        )

    async def _handle_description(self, update, context, data: dict) -> None:
        """Записать описание опасности и перейти к местоположению."""
        data['description'] = update.message.text
        self.state_manager.set_user_state(update.effective_user.id, {
            'state': 'danger_location',
            'data': data,
        })
        await update.message.reply_text(
            "📍 **Местоположение**\n\n"
            "Укажите, где именно произошла ситуация:\n"
            "• Адрес или номер корпуса\n"
            "• Этаж, кабинет, лаборатория\n"
            "• Любые ориентиры",
            reply_markup=self.keyboard_factory.create_back_button(),
            parse_mode='Markdown',
        )

    async def _handle_location(self, update, context, data: dict) -> None:
        """Записать местоположение и предложить медиа."""
        data['location'] = update.message.text
        self.state_manager.set_user_state(update.effective_user.id, {
            'state': 'danger_media',
            'data': data,
        })
        await update.message.reply_text(
            "📎 **Медиафайлы**\n\n"
            "Можете прикрепить фото или видео, если это поможет понять ситуацию.\n"
            "Максимальный размер: фото до 20 МБ, видео до 300 МБ",
            reply_markup=self.keyboard_factory.create_media_buttons(),
            parse_mode='Markdown',
        )

    async def _handle_media(self, update, context, data: dict) -> bool:
        """Кнопки шага медиа; False — текст не из шага (уходит в навигацию)."""
        text = update.message.text
        kb = self.keyboard_factory
        if text in ["📷🎥 Прикрепить фото/видео", "📷 Прикрепить фото/видео"]:
            await update.message.reply_text(ATTACH_HINT,
                                            reply_markup=kb.create_media_prompt_buttons())
        elif text in ["⏭️⏩ Пропустить", "⏭️ Пропустить"]:
            await self._show_confirmation(update, context, data)
        elif text in ["📷➕ Прикрепить еще", "📷 Прикрепить еще"]:
            await update.message.reply_text(ATTACH_HINT,
                                            reply_markup=kb.create_media_more_prompt_buttons())
        elif text in ["⏭️▶️ Продолжить", "⏭️ Продолжить"]:
            await self._show_confirmation(update, context, data)
        else:
            return False
        return True

    async def _handle_confirmation(self, update, context, data: dict) -> bool:
        """Кнопки подтверждения; False — текст не из шага."""
        user_id = update.effective_user.id
        text = update.message.text
        if text in ["✅📤 Отправить сообщение", "✅ Отправить сообщение"]:
            await self._send_incident(update, context, data)
        elif text in ["✏️📝 Редактировать", "✏️ Редактировать"]:
            await self._start_danger_report(update, context)
        elif text in ["❌🚫 Отменить", "❌ Отменить"]:
            self.state_manager.clear_user_state(user_id)
            await update.message.reply_text(
                "Сообщение об опасности отменено.",
                reply_markup=self.keyboard_factory.create_main_menu(),
            )
        else:
            return False
        return True

    async def _show_confirmation(self, update, context, data: dict) -> None:
        """Показать предварительный пакет на подтверждение."""
        self.state_manager.set_user_state(update.effective_user.id, {
            'state': 'danger_confirm',
            'data': data,
        })
        text = "📋 **Предварительный пакет**\n\n"
        text += f"**Описание:** {data['description']}\n\n"
        text += f"**Местоположение:** {data['location']}\n\n"
        if data.get('media_files'):
            text += f"**Медиафайлы:** {len(data['media_files'])} файлов\n\n"
        text += "Проверьте информацию и подтвердите отправку."
        await update.message.reply_text(
            text,
            reply_markup=self.keyboard_factory.create_confirmation_buttons(),
            parse_mode='Markdown',
        )

    async def _send_incident(self, update, context, data: dict) -> None:
        """Сохранить инцидент, уведомить админа, показать успех, снять состояние."""
        user_id = update.effective_user.id
        danger_data = DangerReportData(
            description=data['description'],
            location=data['location'],
            media_files=data.get('media_files', []),
        )
        await self.danger_service.save_incident(update, context, danger_data)
        await self.danger_service.send_to_admin(update, context, danger_data)
        await update.message.reply_text(
            "✅ **Сообщение отправлено!**\n\n"
            "Ваше сообщение об опасности передано службе безопасности.\n"
            "При необходимости вы можете связаться с соответствующими службами:",
            reply_markup=self.keyboard_factory.create_success_buttons(),
            parse_mode='Markdown',
        )
        self.state_manager.clear_user_state(user_id)

    async def process_media(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Фото/видео в danger_media: проверить размер, сохранить file_id."""
        user_id = update.effective_user.id
        kb = self.keyboard_factory
        media = self._pick_media(update)
        if media is None:
            await update.message.reply_text(
                "Пожалуйста, прикрепите фото или видео, или нажмите 'Пропустить'",
                reply_markup=kb.create_media_buttons(),
            )
            return
        file_id, file_size, file_type = media
        if not self.danger_service.validate_media_file(file_size, file_type):
            max_mb = "фото: 20 МБ" if file_type == 'photo' else "видео: 300 МБ"
            await update.message.reply_text(
                f"❌ Файл слишком большой. Максимальный размер {max_mb}",
                reply_markup=kb.create_back_button(),
            )
            return
        data = self.state_manager.get_user_state(user_id)['data']
        data.setdefault('media_files', []).append({
            'file_id': file_id,
            'file_type': file_type,
            'file_size': file_size,
        })
        kind = 'Фото' if file_type == 'photo' else 'Видео'
        await update.message.reply_text(
            f"✅ {kind} добавлено. Можете прикрепить еще файлы или продолжить.",
            reply_markup=kb.create_media_continue_buttons(),
        )

    @staticmethod
    def _pick_media(update):
        """(file_id, file_size, file_type) из фото/видео сообщения или None."""
        if update.message.photo:
            best = update.message.photo[-1]
            return best.file_id, best.file_size, 'photo'
        if update.message.video:
            return (update.message.video.file_id,
                    update.message.video.file_size, 'video')
        return None
