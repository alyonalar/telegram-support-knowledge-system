from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def candidate_keyboard(candidate_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Сохранить", callback_data=f"candidate:approve:{candidate_id}"
                ),
                InlineKeyboardButton(
                    text="Редактировать", callback_data=f"candidate:edit:{candidate_id}"
                ),
                InlineKeyboardButton(
                    text="Не сохранять", callback_data=f"candidate:reject:{candidate_id}"
                ),
            ]
        ]
    )
