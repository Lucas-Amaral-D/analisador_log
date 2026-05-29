# Analisador Paralelo e Distribuido de Logs de Servidor

Sistema completo em Python 3.12 para processar grandes volumes de logs usando arquitetura distribuida Producer-Consumer + Master-Worker com RabbitMQ, Docker Compose e workers escalaveis.

## Arquitetura

```text
                +------------------+
                | Producer/Master  |
                +---------+--------+
                          |
                          v
                +------------------+
                | RabbitMQ Queue   |
                |   log_tasks      |
                +------------------+
                    /    |     \
                   /     |      \
                  v      v       v
            +---------+ +---------+ +---------+
            | Worker1 | | Worker2 | | Worker3 |
            +---------+ +---------+ +---------+
                   \      |       /
                    \     |      /
                     v    v     v
                +------------------+
                | log_results      |
                +------------------+
                          |
                          v
                +------------------+
                | Aggregator       |
                +------------------+
                          |
                          v
                +------------------+
                | Final Report     |
                +------------------+
```

O `producer` le os arquivos, divide as linhas em chunks configuraveis e publica tarefas na fila `log_tasks`. Varios `workers` consomem em paralelo, extraem metricas com regex e publicam resultados parciais em `log_results`. O `aggregator` consome os parciais, consolida tudo e grava `data/reports/final_report.json`.

## Execucao rapida

Gere uma massa pequena ou grande de logs:

```bash
python data/generate_logs.py --lines 100000 --output data/sample_logs/synthetic.log
```

Suba o ambiente completo:

```bash
docker compose up --build
```

## Interface web para upload

Tambem existe uma interface simples para testar arquivos do seu computador. Suba o servico web:

```bash
docker compose up --build web
```

Abra:

```text
http://localhost:8000
```

Selecione um arquivo `.log`, `.txt`, `.out`, `.access` ou `.error` e clique em **Analisar**. A tela mostra metricas reais do arquivo enviado:

- total de linhas, linhas interpretadas e linhas invalidas;
- requisicoes HTTP, eventos de aplicacao e erros;
- status HTTP, metodos, niveis de log, rotas e IPs mais frequentes;
- throughput, tempo de analise, CPU e memoria;
- graficos de barras e grafico circular de status HTTP.

Escalone workers horizontalmente:

```bash
docker compose up --build --scale worker=4
```

RabbitMQ Management fica em `http://localhost:15672`, usuario `guest`, senha `guest`. Ali voce ve `log_tasks`, `log_results` e `log_tasks_dlq`.

## Comandos uteis

Processamento sequencial:

```bash
python -m src.sequential_processor --input data/sample_logs
```

Benchmark local com multiprocessing:

```bash
python -m src.benchmark --input data/sample_logs --workers 1,2,4,8 --chunk-sizes 500,1000,5000
```

Producer manual:

```bash
python -m src.producer --input data/sample_logs --chunk-size 1000 --run-id demo-run
```

Aggregator manual:

```bash
python -m src.aggregator --run-id demo-run --output data/reports/final_report.json
```

Worker manual:

```bash
python -m src.worker --worker-id worker-1
```

## Formato das mensagens

Tarefa enviada para `log_tasks`:

```json
{
  "type": "task",
  "run_id": "demo-run",
  "chunk_id": 1,
  "lines": ["linha 1", "linha 2"],
  "attempt": 0
}
```

Resultado parcial enviado para `log_results`:

```json
{
  "type": "result",
  "run_id": "demo-run",
  "chunk_id": 1,
  "worker_id": "worker-1",
  "elapsed_seconds": 0.45,
  "stats": {
    "total_requests": 1000,
    "status_counts": {"200": 800, "404": 150, "500": 50},
    "level_counts": {"INFO": 700, "WARN": 200, "ERROR": 100},
    "method_counts": {"GET": 900, "POST": 100},
    "total_size": 1024000
  }
}
```

## Parser

O parser suporta logs Apache/Nginx:

```text
127.0.0.1 - - [22/May/2026:10:00:00] "GET /api HTTP/1.1" 200 512
```

E logs de aplicacao:

```text
2026-05-22 10:00:00 ERROR Database connection failed
```

Linhas invalidas sao contadas em `malformed_lines`, preservando tolerancia a dados sujos.

## Chunk size

O padrao e `CHUNK_SIZE_LINES=1000`. Chunks pequenos melhoram balanceamento de carga, mas aumentam overhead de mensagens no RabbitMQ. Chunks grandes reduzem overhead, mas podem deixar workers ociosos se poucos blocos forem gerados. Para medir o impacto:

```bash
python -m src.benchmark --input data/sample_logs --chunk-sizes 250,1000,10000
```

## Benchmark e metricas

O benchmark compara:

- versao sequencial;
- paralelismo local com `ProcessPoolExecutor`;
- 1, 2, 4 e 8 workers;
- diferentes tamanhos de chunk.

Metricas geradas:

- tempo total;
- speedup = `TempoSequencial / TempoParalelo`;
- eficiencia = `Speedup / NumeroDeWorkers`;
- throughput = `LinhasProcessadas / TempoTotal`;
- CPU do processo;
- memoria residente.

Relatorios sao gravados em `data/reports/benchmark_report.json`.

## Tolerancia a falhas

Cada tarefa carrega o campo `attempt`. Se um worker falha ao processar um chunk, ele republica a tarefa ate `MAX_RETRIES`. Depois disso, a mensagem vai para `log_tasks_dlq`.

Para simular falha:

```bash
python -m src.worker --worker-id worker-failure-demo --fail-on-chunk 3
```

## Observabilidade

Todos os servicos escrevem logs estruturados em JSON. Exemplo de evento esperado:

```json
{"level":"INFO","service":"WORKER-1","message":"[WORKER-1] Chunk 45 processado em 0.45s","chunk_id":45}
```

Na demonstracao, mostre:

- containers com `docker compose ps`;
- RabbitMQ Management aberto;
- workers processando simultaneamente nos logs;
- filas `log_tasks`, `log_results` e `log_tasks_dlq`;
- arquivo `data/reports/final_report.json`;
- `data/reports/benchmark_report.json`.

## Testes

```bash
pytest
```

A suite cobre parser, worker, aggregator e formulas de benchmark.

## Estrutura

```text
analisador_logs/
├── src/
├── config/
├── data/
├── tests/
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── README.md
└── .gitignore
```

## Melhorias futuras

- Kafka para maior throughput e retencao historica;
- Kubernetes para deploy real e autoscaling;
- Prometheus para coleta de metricas;
- Grafana para dashboards;
- Elasticsearch/OpenSearch para indexacao e busca;
- processamento streaming continuo;
- autoscaling baseado em tamanho de fila;
- IA para deteccao de anomalias em logs.
