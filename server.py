#!/usr/bin/env python3
"""Local web server and ComfyUI API bridge for Open Video Studio."""

import json
import mimetypes
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 8000
MAX_BODY = 8 * 1024 * 1024
PROMPT_ID = re.compile(r"^[a-fA-F0-9-]{1,80}$")


class StudioHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, format_string, *args):
        print("%s - %s" % (self.log_date_time_string(), format_string % args))

    def _json(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length < 1 or length > MAX_BODY:
            raise ValueError("Request body is missing or too large.")
        return json.loads(self.rfile.read(length))

    @staticmethod
    def _comfy_base(value):
        parsed = urlsplit(value)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in ("localhost", "127.0.0.1", "::1")
            or parsed.username
            or parsed.password
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Use an HTTP ComfyUI URL on localhost or 127.0.0.1.")
        host = "[::1]" if parsed.hostname == "::1" else parsed.hostname
        return "http://%s%s" % (host, (":%d" % parsed.port) if parsed.port else "")

    @staticmethod
    def _comfy_request(base, path, data=None):
        body = json.dumps(data).encode("utf-8") if data is not None else None
        request = Request(
            base + path,
            data=body,
            headers={"Content-Type": "application/json"} if body is not None else {},
        )
        with urlopen(request, timeout=30) as response:
            return response.read()

    def do_GET(self):
        parsed = urlsplit(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/connect":
            try:
                base = self._comfy_base(query.get("serverUrl", [""])[0])
                self._comfy_request(base, "/system_stats")
                self._json(200, {"connected": True})
            except (ValueError, URLError, HTTPError, OSError) as error:
                self._json(400, {"error": "Could not connect to ComfyUI: %s" % error})
            return
        if parsed.path == "/api/status":
            try:
                base = self._comfy_base(query.get("serverUrl", [""])[0])
                prompt_id = query.get("id", [""])[0]
                if not PROMPT_ID.fullmatch(prompt_id):
                    raise ValueError("Invalid generation ID.")
                history = json.loads(
                    self._comfy_request(base, "/history/" + quote(prompt_id, safe=""))
                )
                item = history.get(prompt_id)
                if not item:
                    self._json(200, {"state": "running", "outputs": []})
                    return
                status = item.get("status", {})
                if status.get("status_str") == "error":
                    raise RuntimeError("ComfyUI reported a generation error.")
                outputs = []
                for node in item.get("outputs", {}).values():
                    for kind in ("images", "gifs", "videos"):
                        for media in node.get(kind, []):
                            filename = media.get("filename")
                            if not filename:
                                continue
                            params = urlencode(
                                {
                                    "serverUrl": base,
                                    "filename": filename,
                                    "subfolder": media.get("subfolder", ""),
                                    "type": media.get("type", "output"),
                                }
                            )
                            outputs.append(
                                {
                                    "url": "/api/media?" + params,
                                    "kind": "video" if kind in ("gifs", "videos") else "image",
                                    "filename": filename,
                                }
                            )
                self._json(
                    200,
                    {
                        "state": "completed" if status.get("completed") else "running",
                        "outputs": outputs,
                    },
                )
            except (ValueError, URLError, HTTPError, OSError, RuntimeError) as error:
                self._json(400, {"error": "Could not read generation status: %s" % error})
            return
        if parsed.path == "/api/media":
            try:
                base = self._comfy_base(query.get("serverUrl", [""])[0])
                filename = query.get("filename", [""])[0]
                subfolder = query.get("subfolder", [""])[0]
                media_type = query.get("type", ["output"])[0]
                if (
                    not filename
                    or "/" in filename
                    or "\\" in filename
                    or ".." in filename
                    or ".." in subfolder.split("/")
                    or media_type not in ("output", "temp", "input")
                ):
                    raise ValueError("Invalid media reference.")
                path = "/view?" + urlencode(
                    {"filename": filename, "subfolder": subfolder, "type": media_type}
                )
                data = self._comfy_request(base, path)
                content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            except (ValueError, URLError, HTTPError, OSError) as error:
                self._json(400, {"error": "Could not load output: %s" % error})
            return
        if parsed.path.startswith("/api/"):
            self._json(404, {"error": "Unknown API endpoint."})
            return
        if parsed.path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        if urlsplit(self.path).path != "/api/generate":
            self._json(404, {"error": "Unknown API endpoint."})
            return
        try:
            payload = self._read_json()
            base = self._comfy_base(payload.get("serverUrl", ""))
            workflow = payload.get("workflow")
            if not isinstance(workflow, dict) or not workflow:
                raise ValueError("Import a non-empty ComfyUI API workflow first.")
            if not isinstance(payload.get("prompt"), str) or not payload["prompt"].strip():
                raise ValueError("Enter a prompt before generating.")
            if len(payload["prompt"]) > 8000:
                raise ValueError("Prompt must be 8,000 characters or fewer.")
            if not any(isinstance(node, dict) and "inputs" in node for node in workflow.values()):
                raise ValueError("Workflow must be exported in ComfyUI API format.")

            replacements = {
                "{{PROMPT}}": payload["prompt"],
                "{{NEGATIVE_PROMPT}}": payload.get("negativePrompt", ""),
            }

            def replace_tokens(value):
                if isinstance(value, dict):
                    return {key: replace_tokens(item) for key, item in value.items()}
                if isinstance(value, list):
                    return [replace_tokens(item) for item in value]
                if isinstance(value, str):
                    for token, text in replacements.items():
                        value = value.replace(token, text)
                return value

            response = json.loads(
                self._comfy_request(base, "/prompt", {"prompt": replace_tokens(workflow)})
            )
            prompt_id = response.get("prompt_id")
            if not prompt_id:
                raise RuntimeError(response.get("error", "ComfyUI did not return a generation ID."))
            self._json(200, {"promptId": prompt_id})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError, URLError, HTTPError, OSError, RuntimeError) as error:
            self._json(400, {"error": "Could not start generation: %s" % error})


if __name__ == "__main__":
    print("Open Video Studio: http://%s:%d" % (HOST, PORT))
    ThreadingHTTPServer((HOST, PORT), StudioHandler).serve_forever()
