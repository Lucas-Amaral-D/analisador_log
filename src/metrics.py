"""Utilitarios de metricas de tempo, CPU e memoria."""

from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

import psutil


@dataclass(frozen=True)
class ResourceSnapshot:
    """Snapshot leve de recursos do processo."""

    timestamp: float
    cpu_time_seconds: float
    memory_mb: float


def snapshot() -> ResourceSnapshot:
    """Captura tempo atual, CPU acumulada e memoria maxima residente."""

    process = psutil.Process()
    cpu_times = process.cpu_times()
    memory_mb = process.memory_info().rss / (1024 * 1024)
    return ResourceSnapshot(
        timestamp=time.perf_counter(),
        cpu_time_seconds=cpu_times.user + cpu_times.system,
        memory_mb=memory_mb,
    )


def elapsed_seconds(start: float) -> float:
    """Retorna segundos desde ``start``."""

    return time.perf_counter() - start


@contextmanager
def timed() -> Iterator[dict[str, float]]:
    """Context manager que preenche duracao e consumo aproximado."""

    start = snapshot()
    result: dict[str, float] = {}
    try:
        yield result
    finally:
        end = snapshot()
        result["elapsed_seconds"] = end.timestamp - start.timestamp
        result["cpu_seconds"] = end.cpu_time_seconds - start.cpu_time_seconds
        result["memory_mb"] = end.memory_mb


def compute_speedup(sequential_time: float, parallel_time: float) -> float:
    return sequential_time / parallel_time if parallel_time > 0 else 0.0


def compute_efficiency(speedup: float, workers: int) -> float:
    return speedup / workers if workers > 0 else 0.0


def compute_throughput(lines: int, elapsed: float) -> float:
    return lines / elapsed if elapsed > 0 else 0.0
