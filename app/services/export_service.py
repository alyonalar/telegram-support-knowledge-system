import csv
import io
import json

from sqlalchemy.orm import Session

from app.repositories.knowledge import KnowledgeRepository


class ExportService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def rows(self, chat_id: int) -> list[dict]:
        repo = KnowledgeRepository(self.db)
        rows: list[dict] = []
        for item in repo.list(chat_id=chat_id, limit=100_000):
            rows.append(
                {
                    "id": item.id,
                    "status": item.status,
                    "question": item.question,
                    "answer": item.answer,
                    "phrases": [phrase.text for phrase in repo.list_phrases(item.id)],
                    "source_type": item.source_type,
                    "usage_count": item.usage_count,
                    "review_status": item.review_status,
                }
            )
        return rows

    def json_bytes(self, chat_id: int) -> bytes:
        return json.dumps(self.rows(chat_id), ensure_ascii=False, indent=2).encode("utf-8")

    def csv_bytes(self, chat_id: int) -> bytes:
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(
            stream,
            fieldnames=(
                "id",
                "status",
                "question",
                "answer",
                "phrases",
                "source_type",
                "usage_count",
                "review_status",
            ),
        )
        writer.writeheader()
        for row in self.rows(chat_id):
            row["phrases"] = " | ".join(row["phrases"])
            writer.writerow(row)
        return ("\ufeff" + stream.getvalue()).encode("utf-8")
