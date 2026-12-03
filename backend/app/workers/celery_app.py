"""Celery application: Redis is the broker, the worker runs the agent pipeline.

Start the worker (Docker, AI image):
    docker compose -f docker-compose.yml -f docker-compose.ai.yml up -d worker
Locally on Windows:
    celery -A app.workers.celery_app worker --loglevel=info --pool=solo
"""
from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "ecocert",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    task_acks_late=True,           # a task is removed from Redis only when it is finished
    worker_prefetch_multiplier=1,  # one analysis at a time per worker process
    task_time_limit=60 * 60,       # mistral on CPU takes 5-10 min, stop after 1 h
    task_serializer="json",
    accept_content=["json"],
    result_expires=24 * 3600,
    broker_connection_retry_on_startup=True,  # wait for Redis when both start together
    task_track_started=True,       # the admin page can tell "waiting" from "running"
)
