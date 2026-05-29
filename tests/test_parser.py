from src.log_parser import parse_line, process_lines


def test_parse_web_log_line() -> None:
    parsed = parse_line('127.0.0.1 - - [22/May/2026:10:00:00] "GET /api HTTP/1.1" 200 512')

    assert parsed is not None
    assert parsed["type"] == "web"
    assert parsed["ip"] == "127.0.0.1"
    assert parsed["method"] == "GET"
    assert parsed["route"] == "/api"
    assert parsed["status"] == "200"
    assert parsed["size"] == 512


def test_parse_application_log_line() -> None:
    parsed = parse_line("2026-05-22 10:00:00 ERROR Database connection failed")

    assert parsed is not None
    assert parsed["type"] == "application"
    assert parsed["level"] == "ERROR"
    assert parsed["message"] == "Database connection failed"


def test_process_lines_counts_stats() -> None:
    stats = process_lines(
        [
            '127.0.0.1 - - [22/May/2026:10:00:00] "GET /api HTTP/1.1" 200 512',
            '127.0.0.1 - - [22/May/2026:10:00:01] "POST /api HTTP/1.1" 500 100',
            "2026-05-22 10:00:02 WARN Slow request",
            "broken",
        ]
    ).to_dict()

    assert stats["total_requests"] == 2
    assert stats["status_counts"] == {"200": 1, "500": 1}
    assert stats["method_counts"] == {"GET": 1, "POST": 1}
    assert stats["level_counts"] == {"WARN": 1}
    assert stats["total_size"] == 612
    assert stats["malformed_lines"] == 1

