from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def review_keyboard(flag_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Оставить", callback_data=f"review:keep:{flag_id}"),
                InlineKeyboardButton(text="Исправить", callback_data=f"review:edit:{flag_id}"),
                InlineKeyboardButton(
                    text="Архивировать", callback_data=f"review:archive:{flag_id}"
                ),
            ]
        ]
    )
