"""
Фабрика клавиатур для устранения дублирования кода.

why: dryer находил 15 дубль-пар score=1.00 (каждый create_* был копией
"список + ReplyKeyboardMarkup"); плюс подписи кнопок расходились с текстами,
которые реально показывал bot/main.py (двойные эмодзи '🚨❗…').
what: один конструктор _menu собирает ReplyKeyboardMarkup; методы дают только
данные кнопок; подписи приведены к поведению main.py 1-в-1 (одинарные эмодзи),
хендлеры при этом принимают и старые двойные варианты.
how proved: tests/test_keyboard_factory.py (по 1 тесту на каждую кнопку).
"""
from telegram import ReplyKeyboardMarkup, KeyboardButton

from bot.interfaces import IKeyboardFactory


class KeyboardFactory(IKeyboardFactory):
    """Фабрика для создания клавиатур (сборка в одном месте)."""

    # Подписи кнопок — внешний контракт бота, совпадают с bot/main.py.
    MAIN_MENU_ROWS = [
        ['❗ Сообщите об опасности'],
        ['🏠 Ближайшее укрытие'],
        ['🧑‍🏫 Консультант по безопасности РПРЗ'],
    ]

    def _menu(self, rows):
        return ReplyKeyboardMarkup(rows, resize_keyboard=True)

    def create_main_menu(self):
        """Создать главное меню."""
        return self._menu(self.MAIN_MENU_ROWS)

    def create_back_button(self):
        """Создать кнопку 'Назад'."""
        return self._menu([['⬅️ Назад']])

    def create_back_to_main(self):
        """Создать кнопку 'Главное меню'."""
        return self._menu([['⬅️ Главное меню']])

    def create_location_request(self):
        """Клавиатура шага 'отправьте геолокацию или пропустите'."""
        return self._menu([
            ['📍 Отправить геолокацию'],
            ['⏭️ Пропустить'],
            ['⬅️ Назад'],
        ])

    def create_location_send_button(self):
        """Клавиатура с настоящей кнопкой отправки геолокации."""
        return ReplyKeyboardMarkup([
            [KeyboardButton("📍 Отправить геолокацию", request_location=True)],
            ['⏭️ Пропустить'],
            ['⬅️ Назад'],
        ], resize_keyboard=True)

    def create_media_buttons(self):
        """Кнопки шага медиа после указания местоположения."""
        return self._menu([
            ['📷 Прикрепить фото/видео'],
            ['⏭️ Пропустить'],
            ['⬅️ Назад'],
        ])

    def create_media_prompt_buttons(self):
        """Подсказка после 'Прикрепить фото/видео' (без самой кнопки)."""
        return self._menu([
            ['⏭️ Пропустить'],
            ['⬅️ Назад'],
        ])

    def create_media_continue_buttons(self):
        """Кнопки после добавления файла (имя сохранено для совместимости)."""
        return self._menu([
            ['📷 Прикрепить еще'],
            ['⏭️ Продолжить'],
            ['⬅️ Назад'],
        ])

    def create_media_more_prompt_buttons(self):
        """Подсказка после 'Прикрепить еще' (без кнопки прикрепления)."""
        return self._menu([
            ['⏭️ Продолжить'],
            ['⬅️ Назад'],
        ])

    def create_confirmation_buttons(self):
        """Кнопки подтверждения пакета."""
        return self._menu([
            ['✅ Отправить сообщение'],
            ['✏️ Редактировать'],
            ['❌ Отменить'],
        ])

    def create_success_buttons(self):
        """Кнопки после успешной отправки сообщения об опасности."""
        return self._menu([
            ['📞 Позвонить в службу безопасности'],
            ['📞 Позвонить в охрану труда'],
            ['⬅️ Главное меню'],
        ])

    def create_shelter_buttons(self):
        """Кнопки под карточкой убежища."""
        return self._menu([
            ['🔍 Показать на карте', '🌐 Открыть в Яндекс.Картах'],
            ['⬅️ Главное меню'],
        ])

    def create_consultant_menu(self):
        """Меню консультанта."""
        return self._menu([
            ['📄 Список документов'],
            ['❓ Задать вопрос'],
            ['⬅️ Назад'],
        ])

    def create_question_buttons(self):
        """Кнопки под ответом на вопрос."""
        return self._menu([
            ['📖 Подробнее'],
            ['📄 Открыть PDF'],
            ['❓ Задать другой вопрос'],
            ['⬅️ Назад'],
        ])

    def create_answer_followup_buttons(self):
        """Кнопки под подробным ответом ('Подробнее' уже исчерпан)."""
        return self._menu([
            ['📄 Открыть PDF'],
            ['❓ Задать другой вопрос'],
            ['⬅️ Назад'],
        ])

    def create_document_buttons(self, count: int):
        """Кнопки 'Открыть документ N' + Назад."""
        rows = [[f"📄 Открыть документ {i}"] for i in range(1, count + 1)]
        rows.append(['⬅️ Назад'])
        return self._menu(rows)
