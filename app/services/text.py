import re


def normalize_question(text: str, bot_username: str | None = None) -> str:
    text = text.strip().lower()
    if bot_username:
        text = re.sub(rf"@{re.escape(bot_username.lower())}\b", " ", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[^\w\sа-яё-]", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text)
    return text.strip()
