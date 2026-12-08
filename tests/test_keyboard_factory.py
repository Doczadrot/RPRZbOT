"""
KeyboardFactory: по одному тесту на каждую кнопку (внешний контракт —
точные подписи, какие бот показывал на HEAD).
"""
import pytest

from bot.utils.keyboard_factory import KeyboardFactory

pytestmark = pytest.mark.asyncio


def labels(markup):
    return [b.text for row in markup.keyboard for b in row]


def rows_of(markup):
    return [[b.text for b in row] for row in markup.keyboard]


@pytest.fixture()
def kb():
    return KeyboardFactory()


def test_main_menu(kb):
    m = kb.create_main_menu()
    assert labels(m) == ["❗ Сообщите об опасности", "🏠 Ближайшее укрытие",
                         "🧑‍🏫 Консультант по безопасности РПРЗ"]
    assert m.resize_keyboard is True


def test_back_button(kb):
    assert labels(kb.create_back_button()) == ["⬅️ Назад"]


def test_back_to_main(kb):
    assert labels(kb.create_back_to_main()) == ["⬅️ Главное меню"]


def test_location_request(kb):
    assert rows_of(kb.create_location_request()) == [
        ["📍 Отправить геолокацию"], ["⏭️ Пропустить"], ["⬅️ Назад"]]


def test_location_send_button(kb):
    m = kb.create_location_send_button()
    assert m.keyboard[0][0].request_location is True
    assert rows_of(m)[1:] == [["⏭️ Пропустить"], ["⬅️ Назад"]]


def test_media_buttons(kb):
    assert labels(kb.create_media_buttons()) == [
        "📷 Прикрепить фото/видео", "⏭️ Пропустить", "⬅️ Назад"]


def test_media_prompt_buttons(kb):
    assert labels(kb.create_media_prompt_buttons()) == [
        "⏭️ Пропустить", "⬅️ Назад"]


def test_media_more_prompt_buttons(kb):
    assert labels(kb.create_media_more_prompt_buttons()) == [
        "⏭️ Продолжить", "⬅️ Назад"]


def test_media_continue_buttons(kb):
    assert labels(kb.create_media_continue_buttons()) == [
        "📷 Прикрепить еще", "⏭️ Продолжить", "⬅️ Назад"]


def test_confirmation_buttons(kb):
    assert labels(kb.create_confirmation_buttons()) == [
        "✅ Отправить сообщение", "✏️ Редактировать", "❌ Отменить"]


def test_success_buttons(kb):
    assert labels(kb.create_success_buttons()) == [
        "📞 Позвонить в службу безопасности",
        "📞 Позвонить в охрану труда", "⬅️ Главное меню"]


def test_shelter_buttons(kb):
    assert rows_of(kb.create_shelter_buttons()) == [
        ["🔍 Показать на карте", "🌐 Открыть в Яндекс.Картах"],
        ["⬅️ Главное меню"]]


def test_consultant_menu(kb):
    assert labels(kb.create_consultant_menu()) == [
        "📄 Список документов", "❓ Задать вопрос", "⬅️ Назад"]


def test_question_buttons(kb):
    assert labels(kb.create_question_buttons()) == [
        "📖 Подробнее", "📄 Открыть PDF", "❓ Задать другой вопрос", "⬅️ Назад"]


def test_answer_followup_buttons(kb):
    assert labels(kb.create_answer_followup_buttons()) == [
        "📄 Открыть PDF", "❓ Задать другой вопрос", "⬅️ Назад"]


@pytest.mark.parametrize("count,expected", [
    (1, ["📄 Открыть документ 1", "⬅️ Назад"]),
    (3, ["📄 Открыть документ 1", "📄 Открыть документ 2",
         "📄 Открыть документ 3", "⬅️ Назад"]),
])
def test_document_buttons(kb, count, expected):
    assert labels(kb.create_document_buttons(count)) == expected
