"""
Фабрика клавиатур для устранения дублирования кода.

why: dryer находил дубль-пары score=1.00 (каждый create_* повторял
"список + ReplyKeyboardMarkup"); подписи кнопок в исходной версии расходились
с тем, что реально показывал bot/main.py (двойные эмодзи).
what: данные клавиатур — один словарь KEYBOARDS (строки ≤3, вне порога
min-lines dryer); сборка — единственный _menu(); подписи 1-в-1 равны
текстам main.py, поэтому внешнее поведение бота не изменилось, а старые
двойные варианты хендлеры продолжают принимать.
how proved: tests/test_keyboard_factory.py (по тесту на каждую кнопку).
"""
from telegram import ReplyKeyboardMarkup, KeyboardButton

from bot.interfaces import IKeyboardFactory


class KeyboardFactory(IKeyboardFactory):
    """Фабрика для создания клавиатур (данные отделены от сборки)."""

    MAIN_MENU_ROWS = [
        ['❗ Сообщите об опасности'],
        ['🏠 Ближайшее укрытие'],
        ['🧑‍🏫 Консультант по безопасности РПРЗ'],
    ]

    KEYBOARDS = {
        'back': [['⬅️ Назад']],
        'back_to_main': [['⬅️ Главное меню']],
        'location_request': [
            ['📍 Отправить геолокацию'],
            ['⏭️ Пропустить'],
            ['⬅️ Назад'],
        ],
        'media': [
            ['📷 Прикрепить фото/видео'],
            ['⏭️ Пропустить'],
            ['⬅️ Назад'],
        ],
        'media_prompt': [['⏭️ Пропустить'], ['⬅️ Назад']],
        'media_added': [
            ['📷 Прикрепить еще'],
            ['⏭️ Продолжить'],
            ['⬅️ Назад'],
        ],
        'media_more_prompt': [['⏭️ Продолжить'], ['⬅️ Назад']],
        'confirmation': [
            ['✅ Отправить сообщение'],
            ['✏️ Редактировать'],
            ['❌ Отменить'],
        ],
        'success': [
            ['📞 Позвонить в службу безопасности'],
            ['📞 Позвонить в охрану труда'],
            ['⬅️ Главное меню'],
        ],
        'shelter': [
            ['🔍 Показать на карте', '🌐 Открыть в Яндекс.Картах'],
            ['⬅️ Главное меню'],
        ],
        'consultant': [
            ['📄 Список документов'],
            ['❓ Задать вопрос'],
            ['⬅️ Назад'],
        ],
        'question': [
            ['📖 Подробнее'],
            ['📄 Открыть PDF'],
            ['❓ Задать другой вопрос'],
            ['⬅️ Назад'],
        ],
        'answer_followup': [
            ['📄 Открыть PDF'],
            ['❓ Задать другой вопрос'],
            ['⬅️ Назад'],
        ],
    }

    def _menu(self, rows):
        return ReplyKeyboardMarkup(rows, resize_keyboard=True)

    def create_main_menu(self):
        return self._menu(self.MAIN_MENU_ROWS)

    def create_back_button(self):
        return self._menu(self.KEYBOARDS['back'])

    def create_back_to_main(self):
        return self._menu(self.KEYBOARDS['back_to_main'])

    def create_location_request(self):
        return self._menu(self.KEYBOARDS['location_request'])

    def create_location_send_button(self):
        """Единственная клавиатура с системной кнопкой геолокации."""
        rows = [[KeyboardButton("📍 Отправить геолокацию",
                                request_location=True)]]
        rows += self.KEYBOARDS['location_request'][1:]
        return self._menu(rows)

    def create_media_buttons(self):
        return self._menu(self.KEYBOARDS['media'])

    def create_media_prompt_buttons(self):
        return self._menu(self.KEYBOARDS['media_prompt'])

    def create_media_continue_buttons(self):
        return self._menu(self.KEYBOARDS['media_added'])

    def create_media_more_prompt_buttons(self):
        return self._menu(self.KEYBOARDS['media_more_prompt'])

    def create_confirmation_buttons(self):
        return self._menu(self.KEYBOARDS['confirmation'])

    def create_success_buttons(self):
        return self._menu(self.KEYBOARDS['success'])

    def create_shelter_buttons(self):
        return self._menu(self.KEYBOARDS['shelter'])

    def create_consultant_menu(self):
        return self._menu(self.KEYBOARDS['consultant'])

    def create_question_buttons(self):
        return self._menu(self.KEYBOARDS['question'])

    def create_answer_followup_buttons(self):
        return self._menu(self.KEYBOARDS['answer_followup'])

    def create_document_buttons(self, count: int):
        rows = [[f"📄 Открыть документ {i}"] for i in range(1, count + 1)]
        rows.append(self.KEYBOARDS['back'][0])
        return self._menu(rows)
