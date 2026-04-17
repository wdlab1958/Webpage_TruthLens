"""Celery application configuration for TruthLens async task processing."""

import os
from celery import Celery
from celery.schedules import crontab

broker_url = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
result_backend = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")

app = Celery(
    "truthlens",
    broker=broker_url,
    backend=result_backend,
    include=[
        "api.celery_tasks",
    ],
)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Seoul",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=100,
    task_soft_time_limit=300,
    task_time_limit=600,
    result_expires=86400,
    task_default_queue="default",
    task_queues={
        "default": {"exchange": "default", "routing_key": "default"},
        "analysis": {"exchange": "analysis", "routing_key": "analysis"},
        "reports": {"exchange": "reports", "routing_key": "reports"},
        "notifications": {"exchange": "notifications", "routing_key": "notifications"},
    },
    task_routes={
        "api.celery_tasks.analyze_media_task": {"queue": "analysis"},
        "api.celery_tasks.generate_report_task": {"queue": "reports"},
        "api.celery_tasks.notify_completion_task": {"queue": "notifications"},
    },
    beat_schedule={
        "adag-auto-loop": {
            "task": "api.celery_tasks.adag_auto_loop_task",
            "schedule": crontab(hour=2, minute=0),
            "kwargs": {},
        },
        "db-backup-daily": {
            "task": "api.celery_tasks.db_backup_task",
            "schedule": crontab(hour=3, minute=0),
        },
        "cleanup-expired-files": {
            "task": "api.celery_tasks.cleanup_expired_files_task",
            "schedule": crontab(hour=4, minute=0),
        },
        "threat-intel-crawl-daily": {
            "task": "api.celery_tasks.threat_intel_crawl_task",
            "schedule": crontab(hour=5, minute=0),
        },
        "reset-monthly-quotas": {
            "task": "api.celery_tasks.reset_monthly_quotas_task",
            "schedule": crontab(day_of_month=1, hour=0, minute=0),
        },
    },
)
