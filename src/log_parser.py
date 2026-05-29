"""Parser e agregacao de estatisticas de logs."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any


WEB_LOG_RE = re.compile(
    r'^(?P<ip>\S+)\s+\S+\s+\S+\s+\[(?P<timestamp>[^\]]+)\]\s+'
    r'"(?P<method>[A-Z]+)\s+(?P<route>\S+)\s+HTTP/(?P<http_version>[^"]+)"\s+'
    r'(?P<status>\d{3})\s+(?P<size>\d+|-)$'
)
APP_LOG_RE = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s+"
    r"(?P<level>INFO|WARN|WARNING|ERROR|DEBUG|CRITICAL)\s+"
    r"(?P<message>.*)$"
)


@dataclass
class LogStats:
    """Estatisticas acumulaveis de um conjunto de linhas."""

    total_requests: int = 0
    status_counts: Counter[str] = field(default_factory=Counter)
    level_counts: Counter[str] = field(default_factory=Counter)
    method_counts: Counter[str] = field(default_factory=Counter)
    total_size: int = 0
    total_lines: int = 0
    parsed_lines: int = 0
    malformed_lines: int = 0

    def merge(self, other: "LogStats") -> None:
        self.total_requests += other.total_requests
        self.status_counts.update(other.status_counts)
        self.level_counts.update(other.level_counts)
        self.method_counts.update(other.method_counts)
        self.total_size += other.total_size
        self.total_lines += other.total_lines
        self.parsed_lines += other.parsed_lines
        self.malformed_lines += other.malformed_lines

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_requests": self.total_requests,
            "status_counts": dict(sorted(self.status_counts.items())),
            "level_counts": dict(sorted(self.level_counts.items())),
            "method_counts": dict(sorted(self.method_counts.items())),
            "total_size": self.total_size,
            "total_lines": self.total_lines,
            "parsed_lines": self.parsed_lines,
            "malformed_lines": self.malformed_lines,
        }


def parse_line(line: str) -> dict[str, Any] | None:
    """Extrai campos de logs web Apache/Nginx ou logs de aplicacao."""

    clean = line.strip()
    if not clean:
        return None

    web_match = WEB_LOG_RE.match(clean)
    if web_match:
        data = web_match.groupdict()
        size = 0 if data["size"] == "-" else int(data["size"])
        return {
            "type": "web",
            "ip": data["ip"],
            "timestamp": data["timestamp"],
            "method": data["method"],
            "route": data["route"],
            "status": data["status"],
            "size": size,
        }

    app_match = APP_LOG_RE.match(clean)
    if app_match:
        data = app_match.groupdict()
        level = "WARN" if data["level"] == "WARNING" else data["level"]
        return {
            "type": "application",
            "timestamp": data["timestamp"],
            "level": level,
            "message": data["message"],
        }

    return None


def process_lines(lines: list[str]) -> LogStats:
    """Processa linhas e retorna estatisticas acumuladas."""

    stats = LogStats(total_lines=len(lines))
    for line in lines:
        parsed = parse_line(line)
        if not parsed:
            stats.malformed_lines += 1
            continue
        stats.parsed_lines += 1
        if parsed["type"] == "web":
            stats.total_requests += 1
            stats.status_counts[parsed["status"]] += 1
            stats.method_counts[parsed["method"]] += 1
            stats.total_size += int(parsed["size"])
        else:
            stats.level_counts[parsed["level"]] += 1
    return stats


def merge_stats_dicts(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Consolida estatisticas serializadas."""

    merged = LogStats()
    for item in items:
        part = LogStats(
            total_requests=int(item.get("total_requests", 0)),
            status_counts=Counter(item.get("status_counts", {})),
            level_counts=Counter(item.get("level_counts", {})),
            method_counts=Counter(item.get("method_counts", {})),
            total_size=int(item.get("total_size", 0)),
            total_lines=int(item.get("total_lines", 0)),
            parsed_lines=int(item.get("parsed_lines", 0)),
            malformed_lines=int(item.get("malformed_lines", 0)),
        )
        merged.merge(part)
    return merged.to_dict()

