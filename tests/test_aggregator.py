from pathlib import Path

from src.aggregator import aggregate_results


def test_aggregate_results_writes_report() -> None:
    summary = {"run_id": "test", "total_tasks": 2, "total_lines": 3, "chunk_size": 2}
    results = [
        {
            "chunk_id": 1,
            "worker_id": "w1",
            "stats": {
                "total_requests": 1,
                "status_counts": {"200": 1},
                "level_counts": {},
                "method_counts": {"GET": 1},
                "total_size": 10,
                "total_lines": 1,
                "parsed_lines": 1,
                "malformed_lines": 0,
            },
        },
        {
            "chunk_id": 2,
            "worker_id": "w2",
            "stats": {
                "total_requests": 0,
                "status_counts": {},
                "level_counts": {"ERROR": 1},
                "method_counts": {},
                "total_size": 0,
                "total_lines": 2,
                "parsed_lines": 1,
                "malformed_lines": 1,
            },
        },
    ]

    output = Path("data/reports/test_final_report.json")
    if output.exists():
        output.unlink()
    report = aggregate_results(summary, results, output)

    assert output.exists()
    assert report["stats"]["total_requests"] == 1
    assert report["stats"]["level_counts"] == {"ERROR": 1}
    assert report["chunks_processed"] == 2
