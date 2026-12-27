"""Stands in for the customer's mail gateway: prints each message once, however often it arrives."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

seen: set[str] = set()


class Gateway(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        key = self.headers["Idempotency-Key"]
        if key not in seen:
            seen.add(key)
            print(f"[{key}] to {message['to']}: {message['subject']}", flush=True)
        self.send_response(202)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args) -> None:
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9000), Gateway).serve_forever()
