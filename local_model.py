"""Optional CPU-only, loopback-only inference server."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

from llama_cpp import Llama

from planproof.runtime import model_id, weights

path = weights()
name = model_id(path)
inference = Lock()
model = Llama(
    model_path=str(path),
    n_ctx=4096,
    n_threads=4,
    verbose=False,
    chat_format=os.getenv("PLANPROOF_CHAT_FORMAT")
    or ("chatml" if name.startswith("Qwen2.5") else None),
)


class Handler(BaseHTTPRequestHandler):
    def reply(self, data):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        if self.path != "/v1/models":
            return self.send_error(404)
        self.reply({"data": [{"id": name}]})

    def do_POST(self):
        if (
            self.path != "/v1/chat/completions"
            or self.headers.get("Origin")
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.send_error(400)
        if not 0 < size < 65536:
            return self.send_error(400)
        try:
            body = json.loads(self.rfile.read(size))
            if body.get("model") != name:
                return self.send_error(400, "Model unavailable")
            if not inference.acquire(timeout=20):
                return self.send_error(503, "Model busy")
            try:
                self.complete(body)
            finally:
                inference.release()
        except (KeyError, ValueError, IndexError, TypeError, AttributeError):
            self.send_error(400, "Invalid request or context too long")

    def complete(self, body):
        schema = body["response_format"]["json_schema"]["schema"]
        messages = body["messages"]
        messages[0]["content"] += " Schema " + json.dumps(schema)
        self.reply(
            model.create_chat_completion(
                messages=messages,
                temperature=0,
                max_tokens=220,
                response_format={"type": "json_object", "schema": schema},
            )
        )


ThreadingHTTPServer(
    ("127.0.0.1", int(os.getenv("PLANPROOF_PORT", "8081"))), Handler
).serve_forever()
