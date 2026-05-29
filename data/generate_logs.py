"""Gerador de logs sinteticos para testes de carga."""

from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta
from pathlib import Path


METHODS = ["GET", "POST", "PUT", "DELETE"]
ROUTES = ["/", "/api", "/api/users", "/api/orders", "/login", "/health", "/assets/app.js"]
STATUSES = [200, 200, 200, 200, 201, 204, 301, 404, 404, 500]
LEVELS = ["INFO", "INFO", "INFO", "WARN", "ERROR"]
MESSAGES = [
    "Request completed",
    "Cache miss",
    "Database connection failed",
    "User authenticated",
    "Timeout calling payment provider",
    "Background job finished",
]


def generate_line(index: int, start: datetime) -> str:
    current = start + timedelta(seconds=index)
    if random.random() < 0.65:
        status = random.choice(STATUSES)
        method = random.choice(METHODS)
        route = random.choice(ROUTES)
        size = random.randint(128, 32768)
        ip = f"192.168.{random.randint(0, 255)}.{random.randint(1, 254)}"
        timestamp = current.strftime("%d/%b/%Y:%H:%M:%S")
        return f'{ip} - - [{timestamp}] "{method} {route} HTTP/1.1" {status} {size}'
    level = random.choice(LEVELS)
    message = random.choice(MESSAGES)
    return f"{current:%Y-%m-%d %H:%M:%S} {level} {message}"


def generate_logs(lines: int, output: Path, seed: int = 42) -> Path:
    random.seed(seed)
    output.parent.mkdir(parents=True, exist_ok=True)
    start = datetime(2026, 5, 22, 10, 0, 0)
    with output.open("w", encoding="utf-8") as handle:
        for index in range(lines):
            handle.write(generate_line(index, start))
            handle.write("\n")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera logs sinteticos")
    parser.add_argument("--lines", type=int, default=100_000, help="Use 100000, 1000000 ou 10000000 para os cenarios")
    parser.add_argument("--output", default="data/sample_logs/synthetic.log")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    output = generate_logs(args.lines, Path(args.output), args.seed)
    print(f"Arquivo gerado: {output} ({args.lines} linhas)")


if __name__ == "__main__":
    main()
