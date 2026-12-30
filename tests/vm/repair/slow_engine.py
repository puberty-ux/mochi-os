#!/usr/bin/env python3
"""A pretend AI engine that answers slowly, a few words at a time: python3 slow_engine.py PORT"""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ANSWER = ("The sky is blue because the air scatters short waves of light more than long ones. " * 10).split()


class Engine(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def answer(self, body, kind="application/json"):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        model = {"name": "pretend:1b", "size": 7 * 10 ** 8, "details": {"parameter_size": "1B", "quantization_level": "Q4"}}
        self.answer({"/api/version": {"version": "0"}, "/api/tags": {"models": [model]}, "/api/ps": {"models": []}}.get(self.path, {}))

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(200)
        self.end_headers()
        try:
            for word in ANSWER:
                self.wfile.write((json.dumps({"message": {"content": word + " "}, "done": False}) + "\n").encode())
                self.wfile.flush()
                time.sleep(.09)
            self.wfile.write((json.dumps({"message": {"content": ""}, "done": True}) + "\n").encode())
        except OSError:
            pass                      # somebody pressed Stop


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Engine).serve_forever()
