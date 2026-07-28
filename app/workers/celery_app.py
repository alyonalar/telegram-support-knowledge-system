from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "support_worker",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.task_routes = {"app.workers.tasks.*": {"queue": "support"}}
celery_app.conf.timezone = "Asia/Qyzylorda"
celery_app.conf.beat_schedule = {
    "daily-postgres-backup": {
        "task": "app.workers.tasks.create_database_backup",
        "schedule": crontab(hour=6, minute=0),
        "args": ("scheduled", None),
    }
}
