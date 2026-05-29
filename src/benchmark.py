"""Benchmark automatico para versoes sequencial e paralela local."""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from config import settings
from src.aggregator import aggregate_results
from src.log_parser import process_lines
from src.metrics import compute_efficiency, compute_speedup, compute_throughput, snapshot
from src.producer import iter_chunks, iter_log_files
from src.sequential_processor import run as run_sequential


def _process_chunk(args: tuple[int, list[str]]) -> dict[str, Any]:
    chunk_id, lines = args
    started = time.perf_counter()
    return {
        "type": "result",
        "run_id": "benchmark-local",
        "chunk_id": chunk_id,
        "worker_id": "process-pool",
        "elapsed_seconds": time.perf_counter() - started,
        "stats": process_lines(lines).to_dict(),
    }


def run_parallel_local(input_path: Path, workers: int, chunk_size: int) -> dict[str, Any]:
    files = iter_log_files(input_path)
    chunks = [(chunk_id, lines) for chunk_id, lines, _source in iter_chunks(files, chunk_size)]
    start_resources = snapshot()
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(_process_chunk, chunks))
    elapsed = time.perf_counter() - started
    end_resources = snapshot()
    total_lines = sum(item["stats"]["total_lines"] for item in results)
    summary = {
        "run_id": "benchmark-local",
        "total_tasks": len(results),
        "total_lines": total_lines,
        "chunk_size": chunk_size,
        "files": [str(path) for path in files],
    }
    report = aggregate_results(summary, results, settings.REPORTS_DIR / f"benchmark_workers_{workers}_chunk_{chunk_size}.json")
    return {
        "mode": "parallel-local",
        "workers": workers,
        "chunk_size": chunk_size,
        "elapsed_seconds": elapsed,
        "cpu_seconds": end_resources.cpu_time_seconds - start_resources.cpu_time_seconds,
        "memory_mb": end_resources.memory_mb,
        "throughput_lines_per_second": compute_throughput(total_lines, elapsed),
        "stats": report["stats"],
    }


def run_benchmark(input_path: Path, workers_list: list[int], chunk_sizes: list[int]) -> dict[str, Any]:
    sequential = run_sequential(input_path)
    parallel_runs: list[dict[str, Any]] = []
    for chunk_size in chunk_sizes:
        for workers in workers_list:
            current = run_parallel_local(input_path, workers, chunk_size)
            speedup = compute_speedup(sequential["elapsed_seconds"], current["elapsed_seconds"])
            current["speedup"] = speedup
            current["efficiency"] = compute_efficiency(speedup, workers)
            parallel_runs.append(current)
    result = {
        "sequential": sequential,
        "parallel": parallel_runs,
        "formulas": {
            "speedup": "TempoSequencial / TempoParalelo",
            "efficiency": "Speedup / NumeroDeWorkers",
            "throughput": "LinhasProcessadas / TempoTotal",
        },
    }
    settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    output = settings.REPORTS_DIR / "benchmark_report.json"
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def parse_int_list(value: str) -> list[int]:
    return [int(item.strip()) for item in value.split(",") if item.strip()]


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark do analisador de logs")
    parser.add_argument("--input", default=settings.LOG_INPUT_PATH)
    parser.add_argument("--workers", default="1,2,4,8")
    parser.add_argument("--chunk-sizes", default=str(settings.CHUNK_SIZE_LINES))
    args = parser.parse_args()
    result = run_benchmark(Path(args.input), parse_int_list(args.workers), parse_int_list(args.chunk_sizes))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

