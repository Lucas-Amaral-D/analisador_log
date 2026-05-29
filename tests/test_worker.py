import json
from types import SimpleNamespace

from src.worker import handle_task


class FakeChannel:
    def __init__(self) -> None:
        self.published: list[dict] = []
        self.acked: list[int] = []

    def basic_publish(self, exchange: str, routing_key: str, body: bytes, properties: object) -> None:
        self.published.append(
            {
                "exchange": exchange,
                "routing_key": routing_key,
                "body": json.loads(body.decode("utf-8")),
                "properties": properties,
            }
        )

    def basic_ack(self, delivery_tag: int) -> None:
        self.acked.append(delivery_tag)


def test_worker_processes_task_and_publishes_result() -> None:
    channel = FakeChannel()
    method = SimpleNamespace(delivery_tag=123)
    payload = {
        "run_id": "test",
        "chunk_id": 1,
        "attempt": 0,
        "lines": ['127.0.0.1 - - [22/May/2026:10:00:00] "GET /api HTTP/1.1" 200 512'],
    }

    handle_task(channel, method, json.dumps(payload).encode("utf-8"), "worker-test")

    assert channel.acked == [123]
    assert channel.published[0]["routing_key"] == "log_results"
    assert channel.published[0]["body"]["stats"]["total_requests"] == 1
