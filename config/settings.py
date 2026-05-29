"""Configuracoes centralizadas da aplicacao."""

from __future__ import annotations

import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
SAMPLE_LOG_DIR = DATA_DIR / "sample_logs"
REPORTS_DIR = DATA_DIR / "reports"
FINAL_REPORT_PATH = REPORTS_DIR / "final_report.json"

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASSWORD = os.getenv("RABBITMQ_PASSWORD", "guest")

LOG_TASKS_QUEUE = os.getenv("LOG_TASKS_QUEUE", "log_tasks")
LOG_RESULTS_QUEUE = os.getenv("LOG_RESULTS_QUEUE", "log_results")
LOG_TASKS_DLQ = os.getenv("LOG_TASKS_DLQ", "log_tasks_dlq")
LOG_TASKS_EXCHANGE = os.getenv("LOG_TASKS_EXCHANGE", "log_tasks_exchange")
LOG_TASKS_DLX = os.getenv("LOG_TASKS_DLX", "log_tasks_dlx")

CHUNK_SIZE_LINES = int(os.getenv("CHUNK_SIZE_LINES", "1000"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RABBITMQ_PREFETCH = int(os.getenv("RABBITMQ_PREFETCH", "1"))
RABBITMQ_CONNECT_RETRIES = int(os.getenv("RABBITMQ_CONNECT_RETRIES", "30"))
RABBITMQ_RETRY_DELAY_SECONDS = float(os.getenv("RABBITMQ_RETRY_DELAY_SECONDS", "2"))

LOG_INPUT_PATH = os.getenv("LOG_INPUT_PATH", str(SAMPLE_LOG_DIR))
RUN_ID = os.getenv("RUN_ID", "local-run")
WORKER_ID = os.getenv("WORKER_ID", "worker")

