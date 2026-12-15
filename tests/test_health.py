from fastapi.testclient import TestClient


def test_health_check(client: TestClient) -> None:
    response = client.get("/health", headers={"Origin": "https://example.com"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["access-control-allow-origin"] == "*"
