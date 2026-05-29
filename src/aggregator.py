"""Aggregator/Reducer: consolida resultados parciais em relatorio final."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import pika

from config import settings
from src.log_parser import merge_stats_dicts
from src.logger import get_logger
from src.producer import connect, declare_topology


logger = get_logger("AGGREGATOR")


def write_report(report: dict[str, Any], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")


class AggregatorState:
    def __init__(self, run_id: str, output: Path) -> None:
        self.run_id = run_id
        self.output = output
        self.summary: dict[str, Any] | None = None
        self.results: dict[int, dict[str, Any]] = {}
        self.started = time.perf_counter()
        self.finished = False

    def add_message(self, message: dict[str, Any]) -> None:
        if message.get("run_id") != self.run_id:
            logger.info("Mensagem ignorada de outro run", extra={"message_run_id": message.get("run_id")})
            return
        if message.get("type") == "summary":
            self.summary = message
            logger.info("Resumo recebido", extra={"total_tasks": message.get("total_tasks"), "run_id": self.run_id})
        elif message.get("type") == "result":
            self.results[int(message["chunk_id"])] = message
            logger.info(
                "Resultado parcial recebido",
                extra={"chunk_id": message.get("chunk_id"), "received": len(self.results), "run_id": self.run_id},
            )

    def complete(self) -> bool:
        if not self.summary:
            return False
        return len(self.results) >= int(self.summary.get("total_tasks", 0))

    def build_report(self) -> dict[str, Any]:
        partial_stats = [item["stats"] for item in self.results.values()]
        total_elapsed = time.perf_counter() - self.started
        stats = merge_stats_dicts(partial_stats)
        throughput = stats["total_lines"] / total_elapsed if total_elapsed > 0 else 0.0
        return {
            "run_id": self.run_id,
            "generated_at_epoch": time.time(),
            "summary": self.summary,
            "chunks_processed": len(self.results),
            "total_elapsed_seconds": total_elapsed,
            "throughput_lines_per_second": throughput,
            "stats": stats,
            "workers": sorted({item["worker_id"] for item in self.results.values()}),
            "partial_results": sorted(self.results.values(), key=lambda item: item["chunk_id"]),
        }


def run(run_id: str, output: Path) -> dict[str, Any]:
    connection = connect()
    channel = connection.channel()
    declare_topology(channel)
    state = AggregatorState(run_id, output)
    logger.info("Aggregator iniciado", extra={"run_id": run_id})

    def callback(channel: pika.adapters.blocking_connection.BlockingChannel, method: pika.spec.Basic.Deliver, _props: Any, body: bytes) -> None:
        message = json.loads(body.decode("utf-8"))
        state.add_message(message)
        channel.basic_ack(delivery_tag=method.delivery_tag)
        if state.complete():
            report = state.build_report()
            write_report(report, output)
            logger.info("Relatorio final gerado", extra={"path": str(output), "chunks": state.chunks_processed if hasattr(state, "chunks_processed") else len(state.results)})
            state.finished = True
            channel.stop_consuming()

    channel.basic_consume(queue=settings.LOG_RESULTS_QUEUE, on_message_callback=callback)
    try:
        channel.start_consuming()
        return state.build_report() if state.summary else {}
    finally:
        connection.close()


def aggregate_results(summary: dict[str, Any], results: list[dict[str, Any]], output: Path) -> dict[str, Any]:
    """Funcao pura usada por testes e benchmark sem RabbitMQ."""

    stats = merge_stats_dicts([item["stats"] for item in results])
    report = {
        "run_id": summary["run_id"],
        "summary": summary,
        "chunks_processed": len(results),
        "stats": stats,
        "workers": sorted({item.get("worker_id", "local") for item in results}),
    }
    write_report(report, output)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregator/Reducer de resultados")
    parser.add_argument("--run-id", default=settings.RUN_ID)
    parser.add_argument("--output", default=str(settings.FINAL_REPORT_PATH))
    args = parser.parse_args()
    run(args.run_id, Path(args.output))


if __name__ == "__main__":
    main()
