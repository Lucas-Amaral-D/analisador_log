"""Processador sequencial usado como baseline de benchmark."""

from __future__ import annotations

import argparse
import time
from pathlib import Path
from typing import Any

from config import settings
from src.log_parser import LogStats, process_lines
from src.metrics import compute_throughput, snapshot
from src.producer import iter_log_files


def run(input_path: Path) -> dict[str, Any]:
    files = iter_log_files(input_path)
    stats = LogStats()
    start_resources = snapshot()
    started = time.perf_counter()
    for file_path in files:
        with file_path.open("r", encoding="utf-8", errors="replace") as handle:
            stats.merge(process_lines([line.rstrip("\n") for line in handle]))
    elapsed = time.perf_counter() - started
    end_resources = snapshot()
    total_lines = stats.total_lines
    return {
        "mode": "sequential",
        "files": [str(path) for path in files],
        "elapsed_seconds": elapsed,
        "cpu_seconds": end_resources.cpu_time_seconds - start_resources.cpu_time_seconds,
        "memory_mb": end_resources.memory_mb,
        "throughput_lines_per_second": compute_throughput(total_lines, elapsed),
        "stats": stats.to_dict(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Processamento sequencial de logs")
    parser.add_argument("--input", default=settings.LOG_INPUT_PATH)
    args = parser.parse_args()
    print(run(Path(args.input)))


if __name__ == "__main__":
    main()

