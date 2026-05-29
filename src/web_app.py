"""Interface web simples para upload e analise real de arquivos de log."""

from __future__ import annotations

import io
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable

from flask import Flask, render_template_string, request
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from src.log_parser import parse_line
from src.metrics import snapshot


ALLOWED_EXTENSIONS = {".log", ".txt", ".out", ".access", ".error"}
MAX_UPLOAD_MB = 512

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024


@dataclass
class DetailedStats:
    total_lines: int = 0
    parsed_lines: int = 0
    malformed_lines: int = 0
    total_requests: int = 0
    application_events: int = 0
    total_size: int = 0
    status_counts: Counter[str] = field(default_factory=Counter)
    level_counts: Counter[str] = field(default_factory=Counter)
    method_counts: Counter[str] = field(default_factory=Counter)
    route_counts: Counter[str] = field(default_factory=Counter)
    ip_counts: Counter[str] = field(default_factory=Counter)
    error_samples: list[str] = field(default_factory=list)

    def add_line(self, line: str) -> None:
        self.total_lines += 1
        parsed = parse_line(line)
        if not parsed:
            self.malformed_lines += 1
            if len(self.error_samples) < 8 and line.strip():
                self.error_samples.append(line.strip()[:180])
            return

        self.parsed_lines += 1
        if parsed["type"] == "web":
            self.total_requests += 1
            self.status_counts[parsed["status"]] += 1
            self.method_counts[parsed["method"]] += 1
            self.route_counts[parsed["route"]] += 1
            self.ip_counts[parsed["ip"]] += 1
            self.total_size += int(parsed["size"])
            return

        self.application_events += 1
        self.level_counts[parsed["level"]] += 1

    def to_report(self, elapsed: float, cpu_seconds: float, memory_mb: float, filename: str) -> dict[str, Any]:
        parsed_ratio = percentage(self.parsed_lines, self.total_lines)
        malformed_ratio = percentage(self.malformed_lines, self.total_lines)
        error_http = sum(count for status, count in self.status_counts.items() if status.startswith("5"))
        client_errors = sum(count for status, count in self.status_counts.items() if status.startswith("4"))
        app_errors = self.level_counts.get("ERROR", 0) + self.level_counts.get("CRITICAL", 0)
        total_errors = error_http + client_errors + app_errors

        return {
            "filename": filename,
            "elapsed_seconds": elapsed,
            "cpu_seconds": cpu_seconds,
            "memory_mb": memory_mb,
            "throughput_lines_per_second": self.total_lines / elapsed if elapsed > 0 else 0,
            "avg_response_size": self.total_size / self.total_requests if self.total_requests else 0,
            "total_size": self.total_size,
            "total_size_mb": self.total_size / (1024 * 1024),
            "total_lines": self.total_lines,
            "parsed_lines": self.parsed_lines,
            "malformed_lines": self.malformed_lines,
            "parsed_ratio": parsed_ratio,
            "malformed_ratio": malformed_ratio,
            "total_requests": self.total_requests,
            "application_events": self.application_events,
            "total_errors": total_errors,
            "http_4xx": client_errors,
            "http_5xx": error_http,
            "app_errors": app_errors,
            "status_counts": dict(sorted(self.status_counts.items())),
            "level_counts": dict(sorted(self.level_counts.items())),
            "method_counts": dict(sorted(self.method_counts.items())),
            "top_routes": self.route_counts.most_common(10),
            "top_ips": self.ip_counts.most_common(10),
            "error_samples": self.error_samples,
        }


def percentage(part: int | float, total: int | float) -> float:
    return (float(part) / float(total) * 100) if total else 0.0


def allowed_file(filename: str) -> bool:
    if not filename:
        return False
    lowered = filename.lower()
    return any(lowered.endswith(extension) for extension in ALLOWED_EXTENSIONS)


def read_uploaded_lines(file: FileStorage) -> Iterable[str]:
    wrapper = io.TextIOWrapper(file.stream, encoding="utf-8", errors="replace", newline="")
    for line in wrapper:
        yield line.rstrip("\n")


def analyze_file(file: FileStorage) -> dict[str, Any]:
    filename = secure_filename(file.filename or "arquivo.log")
    stats = DetailedStats()
    start_resources = snapshot()
    started = time.perf_counter()
    for line in read_uploaded_lines(file):
        stats.add_line(line)
    elapsed = time.perf_counter() - started
    end_resources = snapshot()
    return stats.to_report(
        elapsed=elapsed,
        cpu_seconds=end_resources.cpu_time_seconds - start_resources.cpu_time_seconds,
        memory_mb=end_resources.memory_mb,
        filename=filename,
    )


def bars(items: dict[str, int], palette: list[str]) -> list[dict[str, Any]]:
    if not items:
        return []
    max_value = max(items.values()) or 1
    return [
        {
            "label": key,
            "value": value,
            "width": max(4, percentage(value, max_value)),
            "color": palette[index % len(palette)],
        }
        for index, (key, value) in enumerate(items.items())
    ]


def list_bars(items: list[tuple[str, int]], palette: list[str]) -> list[dict[str, Any]]:
    return bars(dict(items), palette)


def pie_segments(items: dict[str, int]) -> list[dict[str, Any]]:
    colors = ["#2563eb", "#16a34a", "#f59e0b", "#dc2626", "#7c3aed", "#0f766e"]
    total = sum(items.values())
    if total <= 0:
        return []
    offset = 25.0
    segments = []
    for index, (label, value) in enumerate(items.items()):
        fraction = value / total
        dash = fraction * 100
        segments.append(
            {
                "label": label,
                "value": value,
                "dash": dash,
                "gap": 100 - dash,
                "offset": offset,
                "color": colors[index % len(colors)],
            }
        )
        offset -= dash
    return segments


def prepare_view(report: dict[str, Any] | None) -> dict[str, Any]:
    if not report:
        return {}
    palette = ["#2563eb", "#16a34a", "#f59e0b", "#dc2626", "#7c3aed", "#0f766e"]
    return {
        "status_bars": bars(report["status_counts"], palette),
        "level_bars": bars(report["level_counts"], palette),
        "method_bars": bars(report["method_counts"], palette),
        "route_bars": list_bars(report["top_routes"], palette),
        "ip_bars": list_bars(report["top_ips"], palette),
        "status_pie": pie_segments(report["status_counts"]),
        "error_samples": report["error_samples"],
    }


PAGE = """
<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Analisador de Logs</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f6f7f9;
      --panel: #ffffff;
      --text: #1f2937;
      --muted: #667085;
      --line: #d9dee7;
      --accent: #2563eb;
      --danger: #dc2626;
      --ok: #16a34a;
      --warn: #f59e0b;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Arial, Helvetica, sans-serif;
      background: var(--bg);
      color: var(--text);
    }
    header {
      padding: 24px clamp(16px, 4vw, 48px);
      background: #182230;
      color: #fff;
    }
    h1, h2, h3 { margin: 0; letter-spacing: 0; }
    h1 { font-size: clamp(24px, 3vw, 36px); }
    header p { margin: 8px 0 0; color: #cbd5e1; max-width: 860px; }
    main { padding: 24px clamp(16px, 4vw, 48px) 48px; }
    .upload {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 12px;
      align-items: end;
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 18px;
      margin-bottom: 22px;
    }
    label { display: block; font-weight: 700; margin-bottom: 8px; }
    input[type=file] {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 10px;
      background: #fff;
    }
    button {
      border: 0;
      border-radius: 6px;
      background: var(--accent);
      color: #fff;
      font-weight: 700;
      padding: 12px 18px;
      cursor: pointer;
      min-width: 120px;
    }
    button:hover { filter: brightness(0.94); }
    .error {
      border: 1px solid #fecaca;
      background: #fff1f2;
      color: #991b1b;
      padding: 12px 14px;
      border-radius: 8px;
      margin-bottom: 18px;
    }
    .grid {
      display: grid;
      gap: 16px;
    }
    .metrics {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
    .charts {
      grid-template-columns: repeat(2, minmax(0, 1fr));
      margin-top: 16px;
    }
    .card {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 16px;
      min-width: 0;
    }
    .metric span {
      display: block;
      color: var(--muted);
      font-size: 13px;
      margin-bottom: 6px;
    }
    .metric strong {
      display: block;
      font-size: clamp(22px, 3vw, 34px);
      line-height: 1.1;
    }
    .metric small { color: var(--muted); }
    .bar-row {
      display: grid;
      grid-template-columns: minmax(80px, 160px) 1fr 72px;
      gap: 10px;
      align-items: center;
      margin: 12px 0;
    }
    .bar-label {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      color: #344054;
    }
    .track {
      height: 12px;
      background: #eef2f7;
      border-radius: 999px;
      overflow: hidden;
    }
    .fill {
      height: 100%;
      border-radius: 999px;
    }
    .value {
      text-align: right;
      font-variant-numeric: tabular-nums;
      color: #475467;
    }
    .summary {
      display: grid;
      grid-template-columns: 180px 1fr;
      gap: 20px;
      align-items: center;
    }
    .pie {
      width: 160px;
      height: 160px;
      transform: rotate(-90deg);
    }
    .pie-bg { fill: none; stroke: #eef2f7; stroke-width: 18; }
    .pie-segment {
      fill: none;
      stroke-width: 18;
      stroke-linecap: butt;
    }
    .legend {
      display: flex;
      flex-wrap: wrap;
      gap: 8px 14px;
    }
    .legend-item {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      color: #475467;
    }
    .dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
    }
    pre {
      overflow: auto;
      background: #101828;
      color: #e5e7eb;
      padding: 12px;
      border-radius: 6px;
      max-height: 220px;
      white-space: pre-wrap;
    }
    .empty {
      color: var(--muted);
      padding: 24px 0;
    }
    @media (max-width: 900px) {
      .metrics, .charts, .upload, .summary {
        grid-template-columns: 1fr;
      }
      button { width: 100%; }
    }
  </style>
</head>
<body>
  <header>
    <h1>Analisador de Logs</h1>
    <p>Envie um arquivo de log local e veja estatisticas reais de requisicoes HTTP, eventos de aplicacao, erros, throughput e qualidade do parsing.</p>
  </header>
  <main>
    <form class="upload" method="post" enctype="multipart/form-data">
      <div>
        <label for="log_file">Arquivo de log</label>
        <input id="log_file" name="log_file" type="file" accept=".log,.txt,.out,.access,.error" required>
      </div>
      <button type="submit">Analisar</button>
    </form>

    {% if error %}
      <div class="error">{{ error }}</div>
    {% endif %}

    {% if report %}
      <section class="grid metrics">
        <div class="card metric"><span>Linhas totais</span><strong>{{ "{:,}".format(report.total_lines).replace(",", ".") }}</strong><small>{{ report.filename }}</small></div>
        <div class="card metric"><span>Linhas interpretadas</span><strong>{{ "%.1f"|format(report.parsed_ratio) }}%</strong><small>{{ report.parsed_lines }} parseadas</small></div>
        <div class="card metric"><span>Erros encontrados</span><strong>{{ report.total_errors }}</strong><small>4xx, 5xx e ERROR/CRITICAL</small></div>
        <div class="card metric"><span>Throughput</span><strong>{{ "%.0f"|format(report.throughput_lines_per_second) }}</strong><small>linhas por segundo</small></div>
        <div class="card metric"><span>Requisicoes web</span><strong>{{ report.total_requests }}</strong><small>{{ "%.2f"|format(report.total_size_mb) }} MB transferidos</small></div>
        <div class="card metric"><span>Eventos de app</span><strong>{{ report.application_events }}</strong><small>INFO, WARN, ERROR...</small></div>
        <div class="card metric"><span>Tempo total</span><strong>{{ "%.4f"|format(report.elapsed_seconds) }}s</strong><small>CPU {{ "%.4f"|format(report.cpu_seconds) }}s</small></div>
        <div class="card metric"><span>Memoria do processo</span><strong>{{ "%.1f"|format(report.memory_mb) }} MB</strong><small>RSS durante analise</small></div>
      </section>

      <section class="grid charts">
        <div class="card">
          <h2>Status HTTP</h2>
          {% if view.status_pie %}
            <div class="summary">
              <svg class="pie" viewBox="0 0 42 42" aria-label="Grafico de status HTTP">
                <circle class="pie-bg" cx="21" cy="21" r="15.9155"></circle>
                {% for item in view.status_pie %}
                  <circle class="pie-segment" cx="21" cy="21" r="15.9155"
                    stroke="{{ item.color }}"
                    stroke-dasharray="{{ item.dash }} {{ item.gap }}"
                    stroke-dashoffset="{{ item.offset }}"></circle>
                {% endfor %}
              </svg>
              <div class="legend">
                {% for item in view.status_pie %}
                  <span class="legend-item"><span class="dot" style="background: {{ item.color }}"></span>{{ item.label }}: {{ item.value }}</span>
                {% endfor %}
              </div>
            </div>
          {% else %}
            <p class="empty">Nenhuma requisicao HTTP encontrada.</p>
          {% endif %}
        </div>

        <div class="card">
          <h2>Metodos HTTP</h2>
          {% for item in view.method_bars %}
            <div class="bar-row"><span class="bar-label" title="{{ item.label }}">{{ item.label }}</span><span class="track"><span class="fill" style="width: {{ item.width }}%; background: {{ item.color }}"></span></span><span class="value">{{ item.value }}</span></div>
          {% else %}
            <p class="empty">Nenhum metodo HTTP encontrado.</p>
          {% endfor %}
        </div>

        <div class="card">
          <h2>Niveis da aplicacao</h2>
          {% for item in view.level_bars %}
            <div class="bar-row"><span class="bar-label" title="{{ item.label }}">{{ item.label }}</span><span class="track"><span class="fill" style="width: {{ item.width }}%; background: {{ item.color }}"></span></span><span class="value">{{ item.value }}</span></div>
          {% else %}
            <p class="empty">Nenhum log de aplicacao encontrado.</p>
          {% endfor %}
        </div>

        <div class="card">
          <h2>Qualidade do arquivo</h2>
          <div class="bar-row"><span class="bar-label">Parseadas</span><span class="track"><span class="fill" style="width: {{ report.parsed_ratio }}%; background: var(--ok)"></span></span><span class="value">{{ "%.1f"|format(report.parsed_ratio) }}%</span></div>
          <div class="bar-row"><span class="bar-label">Invalidas</span><span class="track"><span class="fill" style="width: {{ report.malformed_ratio }}%; background: var(--danger)"></span></span><span class="value">{{ "%.1f"|format(report.malformed_ratio) }}%</span></div>
          <div class="bar-row"><span class="bar-label">Tamanho medio</span><span class="track"><span class="fill" style="width: 100%; background: var(--warn)"></span></span><span class="value">{{ "%.0f"|format(report.avg_response_size) }} B</span></div>
        </div>

        <div class="card">
          <h2>Rotas mais acessadas</h2>
          {% for item in view.route_bars %}
            <div class="bar-row"><span class="bar-label" title="{{ item.label }}">{{ item.label }}</span><span class="track"><span class="fill" style="width: {{ item.width }}%; background: {{ item.color }}"></span></span><span class="value">{{ item.value }}</span></div>
          {% else %}
            <p class="empty">Nenhuma rota encontrada.</p>
          {% endfor %}
        </div>

        <div class="card">
          <h2>IPs mais frequentes</h2>
          {% for item in view.ip_bars %}
            <div class="bar-row"><span class="bar-label" title="{{ item.label }}">{{ item.label }}</span><span class="track"><span class="fill" style="width: {{ item.width }}%; background: {{ item.color }}"></span></span><span class="value">{{ item.value }}</span></div>
          {% else %}
            <p class="empty">Nenhum IP encontrado.</p>
          {% endfor %}
        </div>
      </section>

      {% if view.error_samples %}
        <section class="card" style="margin-top: 16px;">
          <h2>Amostras de linhas nao interpretadas</h2>
          <pre>{% for sample in view.error_samples %}{{ sample }}
{% endfor %}</pre>
        </section>
      {% endif %}
    {% else %}
      <section class="card">
        <h2>Pronto para analisar</h2>
        <p class="empty">Selecione um arquivo `.log` ou `.txt` do computador e clique em Analisar.</p>
      </section>
    {% endif %}
  </main>
</body>
</html>
"""


@app.route("/", methods=["GET", "POST"])
def index() -> str:
    error = ""
    report: dict[str, Any] | None = None
    if request.method == "POST":
        uploaded = request.files.get("log_file")
        if not uploaded or not uploaded.filename:
            error = "Selecione um arquivo de log para analisar."
        elif not allowed_file(uploaded.filename):
            error = "Formato nao aceito. Use .log, .txt, .out, .access ou .error."
        else:
            report = analyze_file(uploaded)
            if report["total_lines"] == 0:
                error = "O arquivo enviado esta vazio."
                report = None
    return render_template_string(PAGE, error=error, report=report, view=prepare_view(report))


def main() -> None:
    app.run(host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
