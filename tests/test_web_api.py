"""Проверки REST API веб-версии."""
from fastapi.testclient import TestClient

from prf.web.app import create_app


def test_web_calculate_history_and_delete(tmp_path):
    app = create_app(str(tmp_path / "web-test.db"))
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        functions = client.get("/api/functions").json()
        add = next(item for item in functions if item["name"] == "add")
        response = client.post("/api/calculate", json={
            "function_id": add["id"], "args": [4, 3], "model": "ПРФ"
        })
        assert response.status_code == 200
        assert response.json()["result"] == 7
        history = client.get("/api/history").json()
        assert len(history) == 1
        run_id = history[0]["id"]
        assert client.delete(f"/api/history/{run_id}").status_code == 200
        assert client.get("/api/history").json() == []


def test_web_rejects_negative_arguments(tmp_path):
    app = create_app(str(tmp_path / "web-negative.db"))
    with TestClient(app) as client:
        functions = client.get("/api/functions").json()
        add = next(item for item in functions if item["name"] == "add")
        response = client.post("/api/calculate", json={
            "function_id": add["id"], "args": [-1, 2], "model": "ПРФ"
        })
        assert response.status_code == 422
