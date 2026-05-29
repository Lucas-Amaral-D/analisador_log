"""Worker paralelo: consome chunks, processa e publica estatisticas parciais."""

from __future__ import annotations

import argparse
import json
import os
import time
import traceback
from typing import Any

import pika

from config import settings
from src.log_parser import process_lines
from src.logger import get_logger
from src.producer import connect, declare_topology


def publish_result(channel: pika.adapters.blocking_connection.BlockingChannel, payload: dict[str, Any]) -> None:
    channel.basic_publish(
        exchange="",
        routing_key=settings.LOG_RESULTS_QUEUE,
        body=json.dumps(payload).encode("utf-8"),
        properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
    )


def publish_retry(
    channel: pika.adapters.blocking_connection.BlockingChannel,
    payload: dict[str, Any],
) -> None:
    payload["attempt"] = int(payload.get("attempt", 0)) + 1
    channel.basic_publish(
        exchange=settings.LOG_TASKS_EXCHANGE,
        routing_key=settings.LOG_TASKS_QUEUE,
        body=json.dumps(payload).encode("utf-8"),
        properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
    )


def publish_dlq(
    channel: pika.adapters.blocking_connection.BlockingChannel,
    payload: dict[str, Any],
    error: str,
) -> None:
    payload["error"] = error
    channel.basic_publish(
        exchange=settings.LOG_TASKS_DLX,
        routing_key=settings.LOG_TASKS_DLQ,
        body=json.dumps(payload).encode("utf-8"),
        properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
    )


def handle_task(
    channel: pika.adapters.blocking_connection.BlockingChannel,
    method: pika.spec.Basic.Deliver,
    body: bytes,
    worker_id: str,
    fail_on_chunk: int | None = None,
) -> None:
    logger = get_logger(worker_id.upper())
    started = time.perf_counter()
    payload = json.loads(body.decode("utf-8"))
    try:
        chunk_id = int(payload["chunk_id"])
        if fail_on_chunk is not None and chunk_id == fail_on_chunk:
            raise RuntimeError("Falha simulada para demonstrar retry/DLQ")

        lines = payload["lines"]
        stats = process_lines(lines).to_dict()
        elapsed = time.perf_counter() - started
        result = {
            "type": "result",
            "run_id": payload["run_id"],
            "chunk_id": chunk_id,
            "worker_id": worker_id,
            "elapsed_seconds": elapsed,
            "stats": stats,
        }
        publish_result(channel, result)
        channel.basic_ack(delivery_tag=method.delivery_tag)
        logger.info(
            f"[{worker_id}] Chunk {chunk_id} processado em {elapsed:.4f}s",
            extra={"chunk_id": chunk_id, "elapsed_seconds": elapsed, "run_id": payload["run_id"]},
        )
    except Exception as exc:
        attempt = int(payload.get("attempt", 0))
        error = f"{exc}\n{traceback.format_exc(limit=3)}"
        if attempt + 1 >= settings.MAX_RETRIES:
            publish_dlq(channel, payload, error)
            logger.error("Mensagem enviada para DLQ", extra={"attempt": attempt + 1, "error": str(exc)})
        else:
            publish_retry(channel, payload)
            logger.warning("Mensagem reenfileirada para retry", extra={"attempt": attempt + 1, "error": str(exc)})
        channel.basic_ack(delivery_tag=method.delivery_tag)


def run(worker_id: str, fail_on_chunk: int | None = None) -> None:
    connection = connect()
    channel = connection.channel()
    declare_topology(channel)
    channel.basic_qos(prefetch_count=settings.RABBITMQ_PREFETCH)
    logger = get_logger(worker_id.upper())
    logger.info("Worker iniciado", extra={"worker_id": worker_id})

    def callback(channel: pika.adapters.blocking_connection.BlockingChannel, method: pika.spec.Basic.Deliver, _props: Any, body: bytes) -> None:
        handle_task(channel, method, body, worker_id, fail_on_chunk)

    channel.basic_consume(queue=settings.LOG_TASKS_QUEUE, on_message_callback=callback)
    try:
        channel.start_consuming()
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Worker de processamento paralelo")
    parser.add_argument("--worker-id", default=os.getenv("HOSTNAME", settings.WORKER_ID))
    parser.add_argument("--fail-on-chunk", type=int, default=None)
    args = parser.parse_args()
    run(args.worker_id, args.fail_on_chunk)


if __name__ == "__main__":
    main()
