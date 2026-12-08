"""
Pin-тесты ВНЕШНЕГО поведения бота (реализация на HEAD: монолит bot/main.py).

Зачем: рефакторинг main.py на диспетчер по small-хендлерам обязан сохранить
поведение 1-в-1. Тесты дёргают публичные хуки bot/main.py ровно так, как их
дёргает telegram-Application, и фиксируют ответы/клавиатуры/состояния.
Проходят и на старой, и на новой реализации — это доказательство неизменности.
"""
import datetime as real_datetime
import os
import sys

import pytest
from unittest.mock import AsyncMock, Mock

sys.path.insert(0, '.')

import bot.main as main

pytestmark = pytest.mark.asyncio


class MockUpdate:
    def __init__(self, user_id=1001, username="test_user", text=None,
                 message_type="text"):
        self.effective_user = Mock()
        self.effective_user.id = user_id
        self.effective_user.username = username

        self.message = Mock()
        self.message.text = text
        self.message.reply_text = AsyncMock()
        self.message.reply_photo = AsyncMock()
        self.message.reply_document = AsyncMock()

        self.message.photo = None
        self.message.video = None
        self.message.location = None
        if message_type == "photo":
            self.message.photo = [Mock(file_id="photo_id", file_size=1024 * 1024)]
        elif message_type == "video":
            self.message.video = Mock(file_id="video_id",
                                      file_size=10 * 1024 * 1024)
        elif message_type == "location":
            self.message.location = Mock(latitude=55.7558, longitude=37.6173)


class MockContext:
    def __init__(self):
        self.bot = Mock()
        self.bot.send_message = AsyncMock()
        self.bot.send_photo = AsyncMock()
        self.bot.send_video = AsyncMock()


def patch_clock(monkeypatch, cls):
    """Ставит замороженный datetime в тот модуль, который хранит часы
    (на HEAD — bot.main, после рефакторинга — bot.utils.state_manager)."""
    import bot.utils.state_manager as sm_mod
    for mod in (main, sm_mod):
        if hasattr(mod, 'datetime'):
            monkeypatch.setattr(mod, 'datetime', cls)


def seed_configs(tmp_path):
    """Кладём реальный configs/ репозитория рядом с tmp-cwd: show_shelters
    читает 'configs/data_placeholders.json' относительно cwd."""
    import shutil
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(main.__file__)))
    shutil.copytree(os.path.join(repo_root, "configs"),
                    str(tmp_path / "configs"))


def reset_user(user_id):
    """Полный сброс состояния пользователя между тестами (общий контракт:
    old bot.main.user_states, new app.state_manager)."""
    states = getattr(main, "user_states", None)
    if isinstance(states, dict) and user_id in states:
        del states[user_id]
    app = getattr(main, "app", None)
    if app is not None:
        app.state_manager.clear_user_state(user_id)


def sent_texts(update):
    return [c.args[0] if c.args else c.kwargs.get("text", "")
            for c in update.message.reply_text.call_args_list]


def last_reply(update):
    assert update.message.reply_text.called, "бот ничего не ответил"
    call = update.message.reply_text.call_args_list[-1]
    return call.args[0] if call.args else call.kwargs.get("text", ""), call.kwargs


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "logs").mkdir(exist_ok=True)
    yield


# ---------- /start и fallback ----------

async def test_start_sends_welcome_with_main_menu():
    update = MockUpdate()
    await main.start(update, MockContext())
    text, kwargs = last_reply(update)
    assert "Добро пожаловать" in text
    labels = [b.text for row in kwargs["reply_markup"].keyboard for b in row]
    assert labels == ["❗ Сообщите об опасности", "🏠 Ближайшее укрытие",
                      "🧑‍🏫 Консультант по безопасности РПРЗ"]


async def test_unknown_text_gets_fallback():
    update = MockUpdate(user_id=2001, text="что-то непонятное")
    await main.handle_message(update, MockContext())
    assert "Пожалуйста, выберите одну из предложенных функций." in last_reply(update)[0]


# ---------- поток "Сообщите об опасности" ----------

async def test_danger_full_flow_to_send():
    uid, context = 3001, MockContext()
    update = MockUpdate(user_id=uid, text="❗ Сообщите об опасности")
    await main.handle_message(update, context)
    assert "Сообщение об опасности" in last_reply(update)[0]
    assert main.user_states[uid]["state"] == "danger_description"

    update = MockUpdate(user_id=uid, text="Пожар в корпусе А")
    await main.handle_message(update, context)
    assert "Местоположение" in last_reply(update)[0]
    assert main.user_states[uid]["state"] == "danger_location"

    update = MockUpdate(user_id=uid, text="2 этаж, кабинет 205")
    await main.handle_message(update, context)
    assert "Медиафайлы" in last_reply(update)[0]
    assert main.user_states[uid]["state"] == "danger_media"

    update = MockUpdate(user_id=uid, text="⏭️ Пропустить")
    await main.handle_message(update, context)
    assert "Предварительный пакет" in last_reply(update)[0]
    assert main.user_states[uid]["state"] == "danger_confirm"

    update = MockUpdate(user_id=uid, text="✅ Отправить сообщение")
    await main.handle_message(update, context)
    assert "Сообщение отправлено!" in last_reply(update)[0]
    assert uid not in main.user_states


async def test_danger_confirm_lists_media_count():
    uid, context = 3004, MockContext()
    for text in ["❗ Сообщите об опасности", "Описание", "Локация"]:
        await main.handle_message(MockUpdate(user_id=uid, text=text), context)
    photo_update = MockUpdate(user_id=uid, message_type="photo")
    await main.handle_media(photo_update, context)
    update = MockUpdate(user_id=uid, text="⏭️ Продолжить")
    await main.handle_message(update, context)
    assert "Медиафайлы:** 1 файлов" in last_reply(update)[0]


async def test_danger_cancel_clears_state():
    uid, context = 3002, MockContext()
    for text in ["❗ Сообщите об опасности", "Описание", "Локация",
                 "⏭️ Пропустить"]:
        await main.handle_message(MockUpdate(user_id=uid, text=text), context)
    update = MockUpdate(user_id=uid, text="❌ Отменить")
    await main.handle_message(update, context)
    assert uid not in main.user_states
    assert "отменено" in last_reply(update)[0]


async def test_danger_edit_returns_to_description():
    uid, context = 3003, MockContext()
    for text in ["❗ Сообщите об опасности", "Описание", "Локация",
                 "⏭️ Пропустить"]:
        await main.handle_message(MockUpdate(user_id=uid, text=text), context)
    await main.handle_message(
        MockUpdate(user_id=uid, text="✏️ Редактировать"), context)
    assert main.user_states[uid]["state"] == "danger_description"


# ---------- медиа в потоке опасности ----------

async def test_danger_media_attach_then_more_then_continue():
    uid, context = 4001, MockContext()
    for text in ["❗ Сообщите об опасности", "Описание", "Локация"]:
        await main.handle_message(MockUpdate(user_id=uid, text=text), context)

    update = MockUpdate(user_id=uid, message_type="photo")
    await main.handle_media(update, context)
    assert "Фото добавлено" in last_reply(update)[0]
    assert len(main.user_states[uid]["data"]["media_files"]) == 1

    update = MockUpdate(user_id=uid, text="📷 Прикрепить еще")
    await main.handle_message(update, context)
    assert "Прикрепите фото или видео к следующему сообщению" in last_reply(update)[0]

    update = MockUpdate(user_id=uid, text="📷 Прикрепить фото/видео")
    await main.handle_message(update, context)
    assert "Прикрепите фото или видео к следующему сообщению" in last_reply(update)[0]


async def test_danger_media_wrong_state_gets_menu_prompt():
    update = MockUpdate(user_id=4002, message_type="photo")
    await main.handle_media(update, MockContext())
    assert "выберите функцию из главного меню" in last_reply(update)[0]


async def test_danger_media_too_large_photo_rejected():
    uid, context = 4003, MockContext()
    for text in ["❗ Сообщите об опасности", "Описание", "Локация"]:
        await main.handle_message(MockUpdate(user_id=uid, text=text), context)
    update = MockUpdate(user_id=uid, message_type="photo")
    update.message.photo = [Mock(file_id="big", file_size=21 * 1024 * 1024)]
    await main.handle_media(update, context)
    assert "слишком большой" in last_reply(update)[0]


async def test_location_wrong_state_gets_menu_prompt():
    update = MockUpdate(user_id=5005, message_type="location")
    await main.handle_location(update, MockContext())
    assert "выберите функцию из главного меню" in last_reply(update)[0]


# ---------- убежища ----------

async def test_shelter_start_sets_location_state():
    update = MockUpdate(user_id=5001, text="🏠 Ближайшее укрытие")
    await main.handle_message(update, MockContext())
    assert "Ближайшее укрытие" in last_reply(update)[0]
    assert main.user_states[5001]["state"] == "shelter_location"


async def test_shelter_skip_lists_shelters(tmp_path):
    # configs/data_placeholders.json есть в репозитории: skip реально
    # показывает первые 3 убежища (текст, т.к. фото в tmp cwd нет).
    seed_configs(tmp_path)
    uid, context = 5002, MockContext()
    await main.handle_message(
        MockUpdate(user_id=uid, text="🏠 Ближайшее укрытие"), context)
    update = MockUpdate(user_id=uid, text="⏭️ Пропустить")
    await main.handle_message(update, context)
    all_text = "\n".join(sent_texts(update))
    # Показываются первые 3 убежища из configs (№1, №2, №3)
    assert "Убежище №1 - Главный корпус" in all_text
    assert "Убежище №3 - Складской комплекс" in all_text
    assert uid not in main.user_states


async def test_shelter_location_arrives_lists_shelters(tmp_path):
    seed_configs(tmp_path)
    uid, context = 5003, MockContext()
    await main.handle_message(
        MockUpdate(user_id=uid, text="🏠 Ближайшее укрытие"), context)
    update = MockUpdate(user_id=uid, message_type="location")
    await main.handle_location(update, context)
    assert "Убежище №" in last_reply(update)[0]
    assert uid not in main.user_states


async def test_shelter_location_button_prompts_attach():
    uid, context = 5006, MockContext()
    await main.handle_message(
        MockUpdate(user_id=uid, text="🏠 Ближайшее укрытие"), context)
    update = MockUpdate(user_id=uid, text="📍 Отправить геолокацию")
    await main.handle_message(update, context)
    assert "Отправьте вашу геолокацию кнопкой ниже" in last_reply(update)[0]


async def test_shelter_action_buttons_reply_stub():
    context = MockContext()
    update = MockUpdate(user_id=5004, text="🔍 Показать на карте")
    await main.handle_message(update, context)
    assert "Местоположение убежища" in last_reply(update)[0]

    update = MockUpdate(user_id=5004, text="🌐 Открыть в Яндекс.Картах")
    await main.handle_message(update, context)
    assert "yandex.ru/maps" in last_reply(update)[0]


# ---------- консультант ----------

async def test_consultant_menu_and_documents_empty():
    uid, context = 6001, MockContext()
    update = MockUpdate(user_id=uid,
                        text="🧑‍🏫 Консультант по безопасности РПРЗ")
    await main.handle_message(update, context)
    assert "Консультант по безопасности" in last_reply(update)[0]
    assert main.user_states[uid]["state"] == "consultant_menu"

    update = MockUpdate(user_id=uid, text="📄 Список документов")
    await main.handle_message(update, context)
    assert "Документы временно недоступны" in last_reply(update)[0]


async def test_consultant_question_flow():
    uid, context = 6002, MockContext()
    await main.handle_message(
        MockUpdate(user_id=uid, text="🧑‍🏫 Консультант по безопасности РПРЗ"),
        context)
    update = MockUpdate(user_id=uid, text="❓ Задать вопрос")
    await main.handle_message(update, context)
    assert main.user_states[uid]["state"] == "waiting_question"

    update = MockUpdate(user_id=uid, text="Как оформить наряд-допуск?")
    await main.handle_message(update, context)
    text = last_reply(update)[0]
    assert "Ваш вопрос" in text and "Ответ" in text
    assert main.user_states[uid]["state"] == "question_answered"

    update = MockUpdate(user_id=uid, text="📖 Подробнее")
    await main.handle_message(update, context)
    assert "Подробная информация" in last_reply(update)[0]

    update = MockUpdate(user_id=uid, text="📄 Открыть PDF")
    await main.handle_message(update, context)
    assert "Документ временно недоступен" in last_reply(update)[0]

    update = MockUpdate(user_id=uid, text="❓ Задать другой вопрос")
    await main.handle_message(update, context)
    assert main.user_states[uid]["state"] == "waiting_question"


async def test_open_document_button_without_state():
    update = MockUpdate(user_id=6003, text="📄 Открыть документ 1")
    await main.handle_message(update, MockContext())
    assert "Документ не найден" in last_reply(update)[0]


async def test_open_document_invalid_number():
    update = MockUpdate(user_id=6004, text="📄 Открыть документ abc")
    await main.handle_message(update, MockContext())
    assert "Неверный номер документа" in last_reply(update)[0]


# ---------- навигация ----------

async def test_back_in_free_flow_clears_state_and_shows_menu():
    uid, context = 7001, MockContext()
    await main.handle_message(
        MockUpdate(user_id=uid, text="🧑‍🏫 Консультант по безопасности РПРЗ"),
        context)
    update = MockUpdate(user_id=uid, text="⬅️ Назад")
    await main.handle_message(update, context)
    assert uid not in main.user_states
    assert last_reply(update)[0] == "Главное меню"


async def test_text_in_description_state_is_recorded_not_navigation():
    # Quirk HEAD-поведения: на шаге danger_description любое сообщение
    # (в т.ч. "⬅️ Назад") записывается как описание и ведёт дальше.
    uid, context = 7004, MockContext()
    await main.handle_message(
        MockUpdate(user_id=uid, text="❗ Сообщите об опасности"), context)
    update = MockUpdate(user_id=uid, text="⬅️ Назад")
    await main.handle_message(update, context)
    assert main.user_states[uid]["state"] == "danger_location"


async def test_main_menu_button_from_media_state_clears_state():
    # В danger_media "⬅️ Главное меню" не входит в кнопки шага и уходит
    # в навигацию: состояние снимается, показывается меню.
    uid, context = 7003, MockContext()
    for text in ["❗ Сообщите об опасности", "Описание", "Локация"]:
        await main.handle_message(MockUpdate(user_id=uid, text=text), context)
    update = MockUpdate(user_id=uid, text="⬅️ Главное меню")
    await main.handle_message(update, context)
    assert uid not in main.user_states
    assert last_reply(update)[0] == "Главное меню"


async def test_post_success_call_buttons():
    context = MockContext()
    update = MockUpdate(user_id=7002, text="📞 Позвонить в службу безопасности")
    await main.handle_message(update, context)
    assert "службу безопасности" in last_reply(update)[0]

    update = MockUpdate(user_id=7002, text="📞 Позвонить в охрану труда")
    await main.handle_message(update, context)
    assert "охрану труда" in last_reply(update)[0]


# ---------- спам-защита: порог именно 10, грани 9/10/11 ----------

async def test_spam_blocks_eleventh_message_at_frozen_clock(monkeypatch):
    frozen = real_datetime.datetime(2026, 1, 1, 12, 0, 0)

    class FrozenDT(real_datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen

    patch_clock(monkeypatch, FrozenDT)
    uid = 8001
    reset_user(uid)
    results = [main.check_spam_protection(uid) for _ in range(11)]
    assert results == [True] * 10 + [False]


async def test_spam_counter_resets_after_minute(monkeypatch):
    base = real_datetime.datetime(2026, 1, 1, 12, 0, 0)
    current = {"t": base}

    class MovingDT(real_datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return current["t"]

    patch_clock(monkeypatch, MovingDT)
    uid = 8002
    reset_user(uid)
    for _ in range(10):
        assert main.check_spam_protection(uid) is True
    assert main.check_spam_protection(uid) is False
    current["t"] = base + real_datetime.timedelta(seconds=61)
    assert main.check_spam_protection(uid) is True


# ---------- /my_history ----------

async def test_my_history_shows_own_requests():
    # На HEAD my_history пишет "history_requested" ДО чтения CSV,
    # поэтому собственный запрос всегда виден в истории.
    update = MockUpdate(user_id=9001)
    await main.my_history(update, MockContext())
    assert "Ваша история активности" in last_reply(update)[0]
    assert "Запрос истории" in last_reply(update)[0]


async def test_my_history_lists_own_actions_only():
    uid, context = 9002, MockContext()
    await main.handle_message(
        MockUpdate(user_id=uid, text="❗ Сообщите об опасности"), context)
    update = MockUpdate(user_id=uid)
    await main.my_history(update, context)
    text = last_reply(update)[0]
    assert "Ваша история активности" in text
    assert "Сообщение об опасности" in text
    assert "Всего действий" in text
