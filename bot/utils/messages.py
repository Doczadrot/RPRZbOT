"""
Отправка длинных сообщений частями (Telegram-лимит ~4096, у нас 4000).

why: алгоритм чанковования был продублирован в bot/main.py и
bot/main_refactored.py (dryer score=1.00) — сведён в одну функцию.
"""


async def send_long_message(update, text: str, reply_markup, max_len: int = 4000) -> None:
    """Отправить text целиком или частями по \n\n, не превышая max_len."""
    if len(text) <= max_len:
        await _send(update, text, reply_markup)
        return
    current = ""
    for part in text.split('\n\n'):
        if len(current + part) > max_len:
            await _send(update, current, reply_markup)
            current = part + "\n\n"
        else:
            current += part + "\n\n"
    if current.strip():
        await _send(update, current, reply_markup)


async def _send(update, text: str, reply_markup) -> None:
    await update.message.reply_text(
        text, reply_markup=reply_markup, parse_mode='Markdown')
