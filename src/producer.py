"""Producer/Master: le arquivos, divide em chunks e publica tarefas."""

from __future__ import annotations

import argparse
import json
import time
import uuid
from pathlib import Path
from typing import Iterator

import pika

from config import settings
from src.logger import get_logger


logger = get_logger("PRODUCER")


def connect() -> pika.BlockingConnection:
    """Conecta ao RabbitMQ com retry para startup do Docker Compose."""

    credentials = pika.PlainCredentials(settings.RABBITMQ_USER, settings.RABBITMQ_PASSWORD)
    params = pika.ConnectionParameters(
        host=settings.RABBITMQ_HOST,
        port=settings.RABBITMQ_PORT,
        credentials=credentials,
        heartbeat=60,
        blocked_connection_timeout=120,
    )
    last_error: Exception | None = None
    for _ in range(settings.RABBITMQ_CONNECT_RETRIES):
        try:
            return pika.BlockingConnection(params)
        except pika.exceptions.AMQPConnectionError as exc:
            last_error = exc
            time.sleep(settings.RABBITMQ_RETRY_DELAY_SECONDS)
    raise RuntimeError("RabbitMQ indisponivel apos varias tentativas") from last_error


def declare_topology(channel: pika.adapters.blocking_connection.BlockingChannel) -> None:
    """Declara exchanges e filas duraveis, incluindo Dead Letter Queue."""

    channel.exchange_declare(exchange=settings.LOG_TASKS_DLX, exchange_type="direct", durable=True)
    channel.queue_declare(queue=settings.LOG_TASKS_DLQ, durable=True)
    channel.queue_bind(
        queue=settings.LOG_TASKS_DLQ,
        exchange=settings.LOG_TASKS_DLX,
        routing_key=settings.LOG_TASKS_DLQ,
    )
    channel.exchange_declare(exchange=settings.LOG_TASKS_EXCHANGE, exchange_type="direct", durable=True)
    channel.queue_declare(
        queue=settings.LOG_TASKS_QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange": settings.LOG_TASKS_DLX,
            "x-dead-letter-routing-key": settings.LOG_TASKS_DLQ,
        },
    )
    channel.queue_bind(
        queue=settings.LOG_TASKS_QUEUE,
        exchange=settings.LOG_TASKS_EXCHANGE,
        routing_key=settings.LOG_TASKS_QUEUE,
    )
    channel.queue_declare(queue=settings.LOG_RESULTS_QUEUE, durable=True)


def iter_log_files(path: Path) -> list[Path]:
    """Lista arquivos de log a partir de arquivo ou diretorio."""

    if path.is_file():
        return [path]
    return sorted(item for item in path.rglob("*") if item.is_file())


def iter_chunks(files: list[Path], chunk_size: int) -> Iterator[tuple[int, list[str], str]]:
    """Gera chunks por numero de linhas sem quebrar linhas."""

    chunk_id = 1
    for file_path in files:
        buffer: list[str] = []
        with file_path.open("r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                buffer.append(line.rstrip("\n"))
                if len(buffer) >= chunk_size:
                    yield chunk_id, buffer, str(file_path)
                    chunk_id += 1
                    buffer = []
        if buffer:
            yield chunk_id, buffer, str(file_path)
            chunk_id += 1


def publish_json(
    channel: pika.adapters.blocking_connection.BlockingChannel,
    queue: str,
    payload: dict,
    exchange: str = "",
) -> None:
    """Publica JSON persistente."""

    channel.basic_publish(
        exchange=exchange,
        routing_key=queue,
        body=json.dumps(payload).encode("utf-8"),
        properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
    )


def run(input_path: Path, chunk_size: int, run_id: str | None = None) -> dict[str, int | str | float]:
    """Executa o producer e retorna metadados publicados."""

    run_id = run_id or str(uuid.uuid4())
    files = iter_log_files(input_path)
    if not files:
        raise FileNotFoundError(f"Nenhum arquivo encontrado em {input_path}")

    started = time.perf_counter()
    connection = connect()
    channel = connection.channel()
    declare_topology(channel)

    task_count = 0
    total_lines = 0
    try:
        for chunk_id, lines, source_file in iter_chunks(files, chunk_size):
            payload = {
                "type": "task",
                "run_id": run_id,
                "chunk_id": chunk_id,
                "source_file": source_file,
                "lines": lines,
                "attempt": 0,
            }
            publish_json(channel, settings.LOG_TASKS_QUEUE, payload, settings.LOG_TASKS_EXCHANGE)
            task_count += 1
            total_lines += len(lines)
            logger.info(
                "Chunk enviado",
                extra={"chunk_id": chunk_id, "lines": len(lines), "run_id": run_id},
            )

        summary = {
            "type": "summary",
            "run_id": run_id,
            "total_tasks": task_count,
            "total_lines": total_lines,
            "chunk_size": chunk_size,
            "files": [str(path) for path in files],
            "producer_elapsed_seconds": time.perf_counter() - started,
        }
        publish_json(channel, settings.LOG_RESULTS_QUEUE, summary)
        logger.info("Resumo enviado", extra=summary)
        return summary
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Producer/Master de logs")
    parser.add_argument("--input", default=settings.LOG_INPUT_PATH)
    parser.add_argument("--chunk-size", type=int, default=settings.CHUNK_SIZE_LINES)
    parser.add_argument("--run-id", default=settings.RUN_ID)
    args = parser.parse_args()
    run(Path(args.input), args.chunk_size, args.run_id)


if __name__ == "__main__":
    main()
