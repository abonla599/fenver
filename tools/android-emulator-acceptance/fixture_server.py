"""Minimal isolated HTTPS UI fixture. No real accounts, models, or network calls."""
import argparse
import json
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

USER = "emulator-fixture-user"
TOKEN = "emulator-fixture-only-not-real"
TITLE = "QA synthetic history"
USER_TEXT = "QA synthetic user message"
ASSISTANT_TEXT = "QA synthetic assistant response"
SID = "qa-history"
NEW_SID = "qa-new"
MODEL = "qa-model"


class FixtureServer(ThreadingHTTPServer):
    def __init__(self, address, log):
        super().__init__(address, FixtureHandler)
        self.log_path = log
        self.created = False
        self.history = [dict(role="user", content=USER_TEXT, message_id="qa-user-id", message_ref="qa-user-ref"),
                        dict(role="assistant", content=ASSISTANT_TEXT, message_id="qa-assistant-id", message_ref="qa-assistant-ref", model=MODEL)]

    def summary(self, sid):
        return dict(session_id=sid, title=TITLE if sid == SID else "新对话", created_at="2026-01-01T00:00:00", model=MODEL)


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass  # No header/body/request token logging.

    def respond(self, code, value):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def route(self):
        p = urlsplit(self.path).path
        authorized = self.headers.get("Authorization") == "Bearer " + TOKEN
        with self.server.log_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(dict(method=self.command, path=p, authorized=authorized)) + "\n")
        if p == "/v1/update/info":
            self.respond(503, {"detail": "fixture does not offer updates"})
            return
        if not authorized:
            self.respond(401, {"detail": "synthetic authentication required"})
            return
        if self.command == "GET":
            if p == "/v1/auth/me":
                self.respond(200, dict(user_id=USER, username="QA fixture", role="user"))
            elif p == "/v1/models":
                self.respond(200, dict(models=[dict(id=MODEL, name="QA fixture model", model=MODEL, default=True)], default=MODEL))
            elif p == "/v1/sessions":
                self.respond(200, dict(sessions=[self.server.summary(SID)] + ([self.server.summary(NEW_SID)] if self.server.created else [])))
            elif p == f"/v1/sessions/{SID}":
                self.respond(200, dict(**self.server.summary(SID), messages=self.server.history))
            elif p == f"/v1/sessions/{NEW_SID}" and self.server.created:
                self.respond(200, dict(**self.server.summary(NEW_SID), messages=[]))
            elif p == "/v1/tasks":
                self.respond(200, {"tasks": []})
            elif p == "/health":
                self.respond(200, {"status": "ok", "build": "synthetic-only"})
            else:
                self.respond(404, {"detail": "unknown fixture route"})
        elif self.command == "POST" and p == "/v1/sessions":
            self.server.created = True
            self.respond(200, dict(**self.server.summary(NEW_SID), messages=[]))
        else:
            # No generation, mutation of history, or externally side-effecting route.
            self.respond(409, {"detail": "unexpected synthetic write"})

    do_GET = do_POST = do_PUT = do_DELETE = route


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--log", type=Path, required=True)
    args = parser.parse_args()
    server = FixtureServer(("127.0.0.1", 8443), args.log)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(args.cert, args.key)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
