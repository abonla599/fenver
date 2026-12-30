"""Disposable loopback-only synthetic embeddings for the real Windows lifecycle test.

This is not a model, does not expose chat, never contacts an upstream, and must
not be used to claim model capability or production readiness. Actual packaged
Fenver code still performs its normal HTTP probes and uses real Chroma storage.
"""
import hashlib
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import sys

MODEL = "fenver-lifecycle-fixture"
PROBES = {"test": "startup", "__dimension_probe__": "dimension"}


def make_handler(sentinel):
    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *_args):
            pass  # no request bodies, headers or arbitrary data in evidence

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if (self.path != "/v1/embeddings" or not 0 < size <= 8192
                        or self.headers.get("Authorization") != f"Bearer {sentinel}"):
                    self.send_error(403)
                    return
                req = json.loads(self.rfile.read(size))
                text = req.get("input")
                if (req.get("model") != MODEL or not isinstance(text, list)
                        or len(text) != 1 or text[0] not in PROBES):
                    self.send_error(400)
                    return
                # Nonzero deterministic values: input is one of two synthetic probes.
                vector = [(x + 1) / 256.0 for x in hashlib.sha256(text[0].encode()).digest()]
                body = json.dumps({
                    "object": "list", "model": MODEL,
                    "data": [{"object": "embedding", "index": 0, "embedding": vector}],
                    "usage": {"prompt_tokens": 1, "total_tokens": 1},
                }).encode("ascii")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                print("EMBEDDING-PROBE " + PROBES[text[0]], flush=True)
            except (ValueError, TypeError, OSError, AttributeError):
                self.send_error(400)

    return Handler


def main():
    if (os.name != "nt"
            or os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or os.environ.get("RUNNER_OS") != "Windows"
            or os.environ.get("ImageOS") != "win22"
            or os.environ.get("GITHUB_EVENT_NAME") != "push"
            or os.environ.get("GITHUB_REPOSITORY") != "abonla599/fenver"
            or os.environ.get("GITHUB_REF") != "refs/heads/dev/v0451-isolated-windows-rehearsal-20261230"):
        raise SystemExit("REFUSED: not the isolated Windows rehearsal job")
    if len(sys.argv) != 3:
        raise SystemExit("REFUSED: expected fixture root and nonce")
    root = Path(sys.argv[1]).resolve(strict=True)
    temp = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    nonce = sys.argv[2]
    if (len(nonce) != 32 or any(c not in "0123456789abcdef" for c in nonce)
            or root.parent != temp or root.name != f"fenver-lifecycle-{nonce}"):
        raise SystemExit("REFUSED: wrong isolated root")
    sentinel = f"fenver-lifecycle-{nonce}"  # synthetic non-credential sentinel

    with HTTPServer(("127.0.0.1", 0), make_handler(sentinel)) as server:
        # File belongs to this ephemeral private root; refuses existing file.
        port_path = root / "fixture-port.txt"
        if port_path.exists():
            raise SystemExit("REFUSED: fixture port file exists")
        temporary_port = root / "fixture-port.tmp"
        with temporary_port.open("x", encoding="ascii") as port_file:
            port_file.write(str(server.server_port))
        temporary_port.rename(port_path)
        print("EMBEDDING-FIXTURE-READY synthetic-only loopback", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
