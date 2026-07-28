from app.services.text import normalize_question


def test_normalize_question_removes_bot_mention() -> None:
    assert (
        normalize_question("@support_bot Когда откроется доступ?!", "support_bot")
        == "когда откроется доступ"
    )
