import io

from src.web_app import app


def test_web_upload_returns_real_metrics() -> None:
    app.config["TESTING"] = True
    client = app.test_client()
    payload = "\n".join(
        [
            '127.0.0.1 - - [22/May/2026:10:00:00] "GET /api HTTP/1.1" 200 512',
            '127.0.0.2 - - [22/May/2026:10:00:01] "POST /login HTTP/1.1" 500 1024',
            "2026-05-22 10:00:02 ERROR Database connection failed",
            "linha quebrada",
        ]
    )

    response = client.post(
        "/",
        data={"log_file": (io.BytesIO(payload.encode("utf-8")), "server.log")},
        content_type="multipart/form-data",
    )

    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "server.log" in body
    assert "Linhas totais" in body
    assert "Erros encontrados" in body
    assert "500" in body
    assert "/api" in body
