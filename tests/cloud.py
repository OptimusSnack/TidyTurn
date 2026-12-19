"""Run separately with Flask and, for PostgreSQL tests, pgserver and psycopg."""
import os
import secrets
import tempfile
from pathlib import Path
from unittest.mock import patch
from app import app

def verify():
    client = app.test_client()
    password = secrets.token_hex(24)
    args = dict(base_url="https://example.org", auth=("home", password))
    headers = {"Origin": "https://example.org"}
    assert client.get("/").status_code == 503
    os.environ["TIDYTURN_PASSWORD"] = password
    assert client.get("/api/state").status_code == 401
    assert client.get("/", **args).status_code == 200
    assert client.get("/../app.py", **args).status_code == 404
    assert client.post("/api/open", json={}, **args).status_code == 403
    args["headers"] = headers
    def post(action, **data):
        r = client.post("/api/" + action, json=data, **args)
        assert r.status_code == 200, r.data
        return r.json["result"]
    post("settings", members=["A", "B"])
    assert client.get("/api/state", **args).json["result"]["members"] == ["A","B"]
    day = "2026-12-19"
    task = post("open", date=day)["people"][0]["must"][0]
    post("tick", date=day, taskId=task["id"], done=True)
    assert post("open", date=day)["people"][0]["must"][0]["done"]

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, TIDYTURN_DATA_DIR=folder):
        for key in ("TIDYTURN_PASSWORD", "DATABASE_URL", "VERCEL"):
            os.environ.pop(key, None)
        verify()
        print("Hosted file storage passed")
        if os.getenv("TEST_PG"):
            import pgserver
            os.environ.pop("TIDYTURN_PASSWORD")
            with pgserver.get_server(Path(folder)/"postgres") as pg:
                os.environ["DATABASE_URL"] = pg.get_uri()
                verify()
                print("Hosted PostgreSQL passed")
