import hashlib
import math
import re

from app.integrations.embeddings.base import EmbeddingProvider

STOP_WORDS = {
    "а",
    "делать",
    "в",
    "во",
    "где",
    "для",
    "и",
    "или",
    "как",
    "к",
    "на",
    "о",
    "об",
    "по",
    "поводу",
    "с",
    "сделать",
    "со",
    "что",
    "это",
}

SYNONYMS = {
    "заплатить": "оплата",
    "оплате": "оплата",
    "оплатить": "оплата",
    "оплатой": "оплата",
    "оплаты": "оплата",
    "платеж": "оплата",
    "платежа": "оплата",
    "платить": "оплата",
    "курс": "курс",
    "курса": "курс",
    "курсе": "курс",
    "курсу": "курс",
    "сделать": "делать",
}


def _normalize_token(token: str) -> str:
    if token in SYNONYMS:
        return SYNONYMS[token]
    for ending in (
        "ями",
        "ами",
        "ого",
        "ему",
        "ыми",
        "ими",
        "ой",
        "ей",
        "ах",
        "ях",
        "ам",
        "ям",
        "ом",
        "ем",
        "ов",
        "ев",
        "ия",
        "ие",
        "ый",
        "ий",
        "ая",
        "ое",
        "ые",
        "и",
        "ы",
        "а",
        "я",
        "у",
        "е",
    ):
        if len(token) > len(ending) + 3 and token.endswith(ending):
            token = token[: -len(ending)]
            break
    return SYNONYMS.get(token, token)


def _tokens(text: str) -> list[str]:
    raw_tokens = re.findall(r"[a-zа-яё0-9]+", text.lower())
    normalized = [_normalize_token(token) for token in raw_tokens if token not in STOP_WORDS]
    return [token for token in normalized if token and token not in STOP_WORDS]


class FakeEmbeddingProvider(EmbeddingProvider):
    def __init__(self, dimensions: int = 64) -> None:
        self.dimensions = dimensions

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for token in _tokens(text):
            digest = hashlib.sha256(token.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            vector[index] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]
