from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def feedback_keyboard(event_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👍 Помогло", callback_data=f"feedback:yes:{event_id}"),
                InlineKeyboardButton(text="👎 Не помогло", callback_data=f"feedback:no:{event_id}"),
            ]
        ]
    )
