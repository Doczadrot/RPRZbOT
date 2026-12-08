"""
Обработчик "Консультант по безопасности РПРЗ": меню, документы, вопросы.

Вынесено из монолитного bot/main.py 1-в-1 по текстам/клавиатурам
(pin-тесты tests/test_main_pinned_behavior.py).
"""
from telegram import Update
from telegram.ext import ContextTypes

from bot.base.base_handler import BaseHandler

DOC_PREFIX = "📄 Открыть документ "


class ConsultantHandler(BaseHandler):
    """Консультант по безопасности."""

    def __init__(self, logger, state_manager, keyboard_factory, consultant_service):
        super().__init__(logger, state_manager)
        self.keyboard_factory = keyboard_factory
        self.consultant_service = consultant_service

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Кнопка '🧑‍🏫 Консультант': лог + меню консультанта."""
        user = update.effective_user
        self.logger.log_activity(user.id, user.username, "safety_consultant_started")
        self.state_manager.set_user_state(user.id, {
            'state': 'consultant_menu',
            'data': {},
        })
        await update.message.reply_text(
            "🧑‍🏫 **Консультант по безопасности РПРЗ**\n\n"
            "Выберите нужную функцию:",
            reply_markup=self.keyboard_factory.create_consultant_menu(),
            parse_mode='Markdown',
        )

    async def route_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
        """Текст в consultant_* состояниях; True = потреблено."""
        user_state = self.state_manager.get_user_state(update.effective_user.id)
        if not user_state:
            return False
        state = user_state['state']
        text = update.message.text
        if state == 'consultant_menu':
            if text == "📄 Список документов":
                await self._documents_list(update, context)
                return True
            if text in ["❓💬 Задать вопрос", "❓ Задать вопрос"]:
                await self._ask_question(update, context)
                return True
            return False
        if state == 'waiting_question':
            await self._question_response(update, context, text)
            return True
        if state == 'question_answered':
            return await self._answered_button(update, context, text)
        return False

    async def _answered_button(self, update, context, text: str) -> bool:
        kb = self.keyboard_factory
        if text in ["📖📋 Подробнее", "📖 Подробнее"]:
            await self._detailed_answer(update, context)
        elif text in ["📄📑 Открыть PDF", "📄 Открыть PDF"]:
            await self._open_question_pdf(update, context)
        elif text in ["❓🔄 Задать другой вопрос", "❓ Задать другой вопрос"]:
            await self._another_question(update, context)
        else:
            return False
        return True

    async def _documents_list(self, update, context) -> None:
        documents = self.consultant_service.get_documents()
        kb = self.keyboard_factory
        if not documents:
            await update.message.reply_text(
                "❌ Документы временно недоступны.",
                reply_markup=kb.create_back_button(),
            )
            return
        text = "📄 **Список документов**\n\n"
        for i, doc in enumerate(documents, 1):
            text += f"{i}. **{doc.title}**\n   {doc.description}\n\n"
        await update.message.reply_text(
            text,
            reply_markup=kb.create_document_buttons(len(documents)),
            parse_mode='Markdown',
        )

    async def handle_document_button(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
        """Кнопка '📄 Открыть документ N' (обрабатывается вне состояний, как на HEAD)."""
        text = update.message.text
        if not text.startswith(DOC_PREFIX):
            return False
        kb = self.keyboard_factory
        try:
            index = int(text.split()[-1]) - 1
        except ValueError:
            await update.message.reply_text(
                "❌ Неверный номер документа.",
                reply_markup=kb.create_back_button(),
            )
            return True
        document = self.consultant_service.get_document_by_index(index)
        if document is None:
            await update.message.reply_text(
                "❌ Документ не найден.",
                reply_markup=kb.create_back_button(),
            )
            return True
        try:
            with open(document.file_path, 'rb') as pdf_file:
                await update.message.reply_document(
                    document=pdf_file,
                    filename=f"{document.title}.pdf",
                    caption=f"📄 **{document.title}**\n\n{document.description}",
                )
        except FileNotFoundError:
            await update.message.reply_text(
                f"❌ Файл документа '{document.title}' не найден.",
                reply_markup=kb.create_back_button(),
            )
        return True

    async def _ask_question(self, update, context) -> None:
        self.state_manager.set_user_state(update.effective_user.id, {
            'state': 'waiting_question',
            'data': self.state_manager.get_user_state(update.effective_user.id)['data'],
        })
        await update.message.reply_text(
            "❓ **Задать вопрос**\n\n"
            "Опишите ваш вопрос по безопасности труда. Будьте максимально конкретны:\n"
            "• В чем именно нужна помощь?\n"
            "• Какая ситуация возникла?\n"
            "• Какие документы или процедуры вас интересуют?",
            reply_markup=self.keyboard_factory.create_back_button(),
            parse_mode='Markdown',
        )

    async def _question_response(self, update, context, text: str) -> None:
        user_id = update.effective_user.id
        user_state = self.state_manager.get_user_state(user_id)
        user_state['data']['question'] = text
        user_state['state'] = 'question_answered'
        self.consultant_service.log_question(
            user_id, update.effective_user.username, text)
        template = self.consultant_service.get_answer_template(text)
        answer_text = f"❓ **Ваш вопрос:** {text}\n\n"
        answer_text += f"💡 **Ответ:** {template['answer']}\n\n"
        answer_text += f"📚 **Источник:** {template['source']}"
        await update.message.reply_text(
            answer_text,
            reply_markup=self.keyboard_factory.create_question_buttons(),
            parse_mode='Markdown',
        )

    async def _detailed_answer(self, update, context) -> None:
        template = self.consultant_service.get_answer_template(
            self.state_manager.get_user_state(update.effective_user.id)['data'].get('question', ''))
        await update.message.reply_text(
            f"📖 **Подробная информация**\n\n{template['detailed']}",
            reply_markup=self.keyboard_factory.create_answer_followup_buttons(),
            parse_mode='Markdown',
        )

    async def _open_question_pdf(self, update, context) -> None:
        try:
            with open('assets/pdfs/dummy.pdf', 'rb') as pdf_file:
                await update.message.reply_document(
                    document=pdf_file,
                    filename="Документ_по_безопасности.pdf",
                    caption="📄 **Документ по безопасности**\n\n"
                            "Справочный материал по вашему вопросу.",
                )
        except FileNotFoundError:
            await update.message.reply_text(
                "❌ Документ временно недоступен.",
                reply_markup=self.keyboard_factory.create_back_button(),
            )

    async def _another_question(self, update, context) -> None:
        user_state = self.state_manager.get_user_state(update.effective_user.id)
        if user_state is None:
            return
        user_state['state'] = 'waiting_question'
        await update.message.reply_text(
            "❓ **Задать другой вопрос**\n\n"
            "Опишите ваш новый вопрос по безопасности труда:",
            reply_markup=self.keyboard_factory.create_back_button(),
            parse_mode='Markdown',
        )
