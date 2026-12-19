"""Optional hosted entry point. The Mac app still uses tidyturn.server."""
import hmac
import json
import os
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from tidyturn.engine import CatalogError
from tidyturn.server import MAX_BODY, apply_action
from tidyturn.storage import Store, _empty

ROOT = Path(__file__).parent
STARTER = json.loads((ROOT / "tidyturn/default_catalog.json").read_text())
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = MAX_BODY


@app.before_request
def require_household():
    password = os.environ.get("TIDYTURN_PASSWORD", "")
    if len(password) < 20:
        return "Household login is not configured.", 503
    auth = request.authorization
    if not (auth and auth.type == "basic" and auth.username == "home" and
            hmac.compare_digest((auth.password or "").encode(), password.encode())):
        return "Sign in to TidyTurn.", 401, {"WWW-Authenticate": 'Basic realm="TidyTurn"'}
    if request.method == "POST" and request.headers.get("Origin") != "https://" + request.host:
        return jsonify(error="Open TidyTurn over HTTPS and try again."), 403


@app.after_request
def headers(response):
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/")
@app.get("/<path:asset>")
def assets(asset="index.html"):
    return send_from_directory(ROOT / "web", asset)


class DatabaseStore(Store):
    """Keep the local state format. Lock one household row per transaction."""
    def __init__(self, conn):
        self.conn = conn
        super().__init__("database", STARTER)

    def _load(self):
        from psycopg.types.json import Jsonb
        self.conn.execute("CREATE TABLE IF NOT EXISTS tidyturn (id integer PRIMARY KEY, state jsonb NOT NULL)")
        self.conn.execute("INSERT INTO tidyturn VALUES (1,%s) ON CONFLICT DO NOTHING",
                          (Jsonb(dict(_empty(), catalog=STARTER)),))
        return self.conn.execute("SELECT state FROM tidyturn WHERE id=1 FOR UPDATE").fetchone()[0]

    def _save(self, state):
        from psycopg.types.json import Jsonb
        self.conn.execute("UPDATE tidyturn SET state=%s WHERE id=1", (Jsonb(state),))


@app.route("/api/<path:action>", methods=["POST", "GET"])
def api(action):
    if action == "state" and request.method == "GET":
        data = {}
    elif request.method == "POST" and action in {"catalog/reset", "catalog", "settings", "open", "tick", "let_go"}:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Expected a JSON object."), 400
    else:
        return jsonify(error="Unknown action."), 404

    def execute(store):
        if action == "state":
            return store.settings()
        return apply_action(store, "reset_catalog" if action == "catalog/reset" else action, data)

    try:
        if os.getenv("DATABASE_URL"):
            import psycopg
            with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=12) as conn:
                result = execute(DatabaseStore(conn))
        elif os.getenv("TIDYTURN_DATA_DIR") and not os.getenv("VERCEL"):
            import fcntl
            folder = Path(os.environ["TIDYTURN_DATA_DIR"])
            folder.mkdir(parents=True, exist_ok=True)
            with (folder / ".lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                result = execute(Store(str(folder / "tidyturn-state.json"), STARTER))
        else:
            return jsonify(error="Persistent storage is not configured."), 503
        return jsonify(ok=True, result=result)
    except CatalogError as error:
        return jsonify(error=str(error)), 400
    except Exception:
        return jsonify(error="Could not access household data. Please retry."), 503
