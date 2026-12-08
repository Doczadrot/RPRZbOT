"""
Границы StateManager.check_spam_protection (мутационный гейт mutator:
на HEAD выживало 4/5 мутантов — >=/>, True/False, < 60).
Тестируем поведение как пользователь API, на замороженных часах.
"""
import datetime as real_datetime

import pytest

from bot.utils.state_manager import StateManager

import bot.utils.state_manager as sm_mod


def freeze_clock(monkeypatch, start=None):
    clock = {'t': start or real_datetime.datetime(2026, 1, 1, 12, 0, 0)}

    class FrozenDT(real_datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return clock['t']

    monkeypatch.setattr(sm_mod, 'datetime', FrozenDT)
    return clock


def test_spam_allows_exactly_ten_and_blocks_eleventh(monkeypatch):
    freeze_clock(monkeypatch)
    sm = StateManager()
    results = [sm.check_spam_protection(1) for _ in range(11)]
    assert results == [True] * 10 + [False]  # порог включительно: 10-е ок, 11-е нет


def test_spam_custom_limit_boundary(monkeypatch):
    freeze_clock(monkeypatch)
    sm = StateManager()
    assert sm.check_spam_protection(2, max_messages=2) is True
    assert sm.check_spam_protection(2, max_messages=2) is True
    assert sm.check_spam_protection(2, max_messages=2) is False  # 3-е при лимите 2


def test_spam_message_expires_at_exactly_60_seconds(monkeypatch):
    base = real_datetime.datetime(2026, 1, 1, 12, 0, 0)
    clock = freeze_clock(monkeypatch, base)
    sm = StateManager()
    for _ in range(10):
        sm.check_spam_protection(3)
    clock['t'] = base + real_datetime.timedelta(seconds=60)
    # разница == 60 не попадает в окно (< 60), счётчик обнуляется
    assert sm.check_spam_protection(3) is True


def test_spam_message_still_counts_at_59_seconds(monkeypatch):
    base = real_datetime.datetime(2026, 1, 1, 12, 0, 0)
    clock = freeze_clock(monkeypatch, base)
    sm = StateManager()
    for _ in range(10):
        sm.check_spam_protection(4)
    clock['t'] = base + real_datetime.timedelta(seconds=59)
    assert sm.check_spam_protection(4) is False


def test_users_have_independent_counters(monkeypatch):
    freeze_clock(monkeypatch)
    sm = StateManager()
    for _ in range(10):
        sm.check_spam_protection(5)
    assert sm.check_spam_protection(5) is False
    assert sm.check_spam_protection(6) is True


def test_clear_user_state_resets_spam_counter(monkeypatch):
    freeze_clock(monkeypatch)
    sm = StateManager()
    for _ in range(10):
        sm.check_spam_protection(7)
    assert sm.check_spam_protection(7) is False
    sm.clear_user_state(7)
    assert sm.check_spam_protection(7) is True


# --- базовый контракт состояний (мутанты if в clear/get) ---

def test_get_unknown_user_returns_none():
    assert StateManager().get_user_state(42) is None


def test_set_get_roundtrip():
    sm = StateManager()
    sm.set_user_state(1, {'state': 's', 'data': {}})
    assert sm.get_user_state(1) == {'state': 's', 'data': {}}
    assert sm.get_user_state(2) is None


def test_clear_removes_state_and_tolerates_missing():
    sm = StateManager()
    sm.set_user_state(1, {'state': 's', 'data': {}})
    sm.clear_user_state(1)
    assert sm.get_user_state(1) is None
    sm.clear_user_state(1)  # повторный clear не должен падать
