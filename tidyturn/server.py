"""Local web server for TidyTurn. Standard library only.

Serves the page and a small JSON interface to one computer only (127.0.0.1).
"""
import argparse
import json
import mimetypes
import os
import posixpath
import sys
import threading
import urllib.parse
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .engine import CatalogError
from .storage import Store

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "web")
MAX_BODY = 1_000_000


def apply_action(store, action, data):
    if action == "settings":
        store.update_settings(data.get("members"), data.get("budget"), data.get("profiles"))
        result = store.settings()
    elif action == "catalog":
        store.update_catalog(data.get("catalog"))
        result = store.settings()
    elif action == "reset_catalog":
        store.reset_catalog()
        result = store.settings()
    elif action == "open":
        result = store.weekend(_date(data) if data.get("date") else date.today())
    elif action == "tick":
        store.toggle(_date(data), data.get("taskId"), data.get("done"))
        result = store.weekend(_date(data))
    elif action == "let_go":
        store.dismiss(_date(data), data.get("taskId"))
        result = store.weekend(_date(data))
    else:
        raise CatalogError("Unknown action.")
    return result


def make_handler(store, host, port):
    class Handler(BaseHTTPRequestHandler):
        server_version = "TidyTurn"

        # --- plumbing -------------------------------------------------------
        def log_message(self, *args):
            pass

        def _send(self, code, payload, content_type="application/json; charset=utf-8"):
            body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _error(self, code, message):
            self._send(code, {"error": message})

        def _body(self):
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                raise CatalogError("Request must be JSON.")
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise CatalogError("Bad request length.")
            if length <= 0 or length > MAX_BODY:
                raise CatalogError("Request is empty or too large.")
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except ValueError:
                raise CatalogError("Request is not valid JSON.")
            if not isinstance(data, dict):
                raise CatalogError("Request must be a JSON object.")
            return data

        def _same_origin(self):
            """Refuse requests that another website could send from the browser."""
            allowed = {"%s:%d" % (host, port), "127.0.0.1:%d" % port, "localhost:%d" % port}
            if (self.headers.get("Host") or "") not in allowed:
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urllib.parse.urlparse(origin)
                if "%s:%s" % (parsed.hostname, parsed.port) not in allowed:
                    return False
            return True

        def _handle(self, action):
            if not self._same_origin():
                return self._error(403, "This server answers only its own page.")
            try:
                if action is not None:
                    data = self._body()
                    result = apply_action(store, action, data)
                elif self.path.split("?")[0] == "/api/state":
                    result = store.settings()
                else:
                    return self._serve_file()
                self._send(200, {"ok": True, "result": result})
            except CatalogError as error:
                self._error(400, str(error))
            except Exception as error:  # damaged save file or disk problem
                self._error(500, "TidyTurn could not save or read its data: %s" % error)

        def _serve_file(self):
            path = urllib.parse.urlparse(self.path).path
            if path in ("/", ""):
                path = "/index.html"
            clean = posixpath.normpath(urllib.parse.unquote(path))
            parts = [p for p in clean.split("/") if p and p not in (".", "..")]
            target = os.path.join(WEB, *parts) if parts else ""
            if not parts or clean.startswith("..") or not os.path.isfile(target):
                return self._send(404, b"Not found", "text/plain; charset=utf-8")
            with open(target, "rb") as handle:
                content = handle.read()
            self._send(200, content, mimetypes.guess_type(target)[0] or "application/octet-stream")

        def do_GET(self):
            self._handle(None)

        def do_POST(self):
            routes = {"/api/settings": "settings", "/api/catalog": "catalog",
                      "/api/catalog/reset": "reset_catalog", "/api/open": "open",
                      "/api/tick": "tick", "/api/let_go": "let_go"}
            action = routes.get(self.path.split("?")[0])
            if action is None:
                return self._error(404, "Unknown action.")
            self._handle(action)

    return Handler


def _date(data):
    value = data.get("date")
    if not isinstance(value, str):
        raise CatalogError("A weekend date (YYYY-MM-DD) is required.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise CatalogError("A weekend date (YYYY-MM-DD) is required.")


def serve(data_dir, port=8792, host="127.0.0.1", open_browser=False):
    with open(os.path.join(HERE, "default_catalog.json"), encoding="utf-8") as handle:
        default_catalog = json.load(handle)
    store = Store(os.path.join(data_dir, "tidyturn-state.json"), default_catalog)
    server = ThreadingHTTPServer((host, port), make_handler(store, host, port))
    server.daemon_threads = True
    url = "http://%s:%d/" % (host, server.server_address[1])
    print("TidyTurn is running at %s" % url, flush=True)
    if open_browser:
        import webbrowser
        threading.Timer(0.6, webbrowser.open, [url]).start()
    return server, url


def main():
    parser = argparse.ArgumentParser(description="Run TidyTurn on this computer.")
    parser.add_argument("--port", type=int, default=8792)
    parser.add_argument("--data-dir", default=os.path.join(os.path.dirname(HERE), "data"))
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        server, url = serve(args.data_dir, args.port, open_browser=not args.no_browser)
    except OSError as error:
        print("TidyTurn could not start: %s" % error, file=sys.stderr)
        sys.exit(1)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    print("TidyTurn stopped.", flush=True)


if __name__ == "__main__":
    main()
