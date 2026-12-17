#!/usr/bin/env python
import argparse
import base64
import copy
import io
import json
import os
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from app import start_loader  # noqa: E402
from filepaths import ROOT  # noqa: E402
from pipeline import App  # noqa: E402

MAX_IMAGE_BYTES = 20 * 1024 * 1024
MODEL_READY_TIMEOUT_S = 300
BACKGROUND_RETENTION_S = 600
BACKGROUND_MAX_JOBS = 256
ZERO_USAGE = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


def error_object(message, error_type="invalid_request_error", code=None):
    return {"error": {"message": message, "type": error_type, "code": code}}


class BackgroundFailure(Exception):
    def __init__(self, message, error_type="server_error", code="background_failed"):
        super().__init__(message)
        self.message = message
        self.error_type = error_type
        self.code = code


class JobStore:
    def __init__(self, retention_s, max_jobs):
        self.retention_s = float(retention_s)
        self.max_jobs = max(1, int(max_jobs))
        self.lock = threading.Lock()
        self.entries = {}

    def _prune_locked(self):
        cutoff = time.time() - self.retention_s
        expired = [job_id for job_id, entry in self.entries.items() if entry["created_at"] < cutoff]
        for job_id in expired:
            self.entries.pop(job_id, None)
        while len(self.entries) > self.max_jobs:
            self.entries.pop(next(iter(self.entries)))

    def add(self, obj):
        with self.lock:
            self.entries[obj["id"]] = {"object": obj, "created_at": time.time()}
            self._prune_locked()

    def update(self, job_id, **fields):
        with self.lock:
            entry = self.entries.get(job_id)
            if entry is not None:
                entry["object"].update(fields)

    def complete(self, job_id, code):
        self.update(
            job_id,
            status="completed",
            choices=[{
                "index": 0,
                "message": {"role": "assistant", "content": code},
                "finish_reason": "stop",
            }],
            usage=dict(ZERO_USAGE),
        )

    def fail(self, job_id, message, error_type, code):
        self.update(job_id, status="failed", choices=[], usage=None,
                    error=error_object(message, error_type, code)["error"])

    def snapshot(self, job_id):
        with self.lock:
            self._prune_locked()
            entry = self.entries.get(job_id)
            return None if entry is None else copy.deepcopy(entry["object"])


def content_parts(content):
    if isinstance(content, str):
        return content, []
    texts = []
    images = []
    for part in content or []:
        if isinstance(part, str):
            texts.append(part)
            continue
        if not isinstance(part, dict):
            continue
        kind = part.get("type")
        if kind in ("text", "input_text"):
            texts.append(str(part.get("text") or ""))
        elif kind in ("image_url", "input_image"):
            value = part.get("image_url")
            if value is None:
                value = part.get("image")
            if isinstance(value, dict):
                value = value.get("url")
            if value:
                images.append(str(value))
    return "\n".join(texts), images


def request_parts(payload):
    texts = []
    images = []
    for message in payload.get("messages") or []:
        if not isinstance(message, dict):
            continue
        text, message_images = content_parts(message.get("content"))
        if text:
            texts.append(text)
        images.extend(message_images)
        value = message.get("image_url")
        if value:
            images.append(value.get("url") if isinstance(value, dict) else value)
    return "\n".join(texts), images


def decode_image_url(url):
    url = url.strip()
    if url.startswith("data:"):
        header, _, payload = url.partition(",")
        if ";base64" in header:
            if len(payload) > (MAX_IMAGE_BYTES * 4 // 3 + 16):
                raise ValueError("image is larger than 20 MiB")
            raw = base64.b64decode(payload, validate=False)
        else:
            if len(payload) > MAX_IMAGE_BYTES * 3:
                raise ValueError("image is larger than 20 MiB")
            raw = urllib.parse.unquote_to_bytes(payload)
    elif url.startswith("http://") or url.startswith("https://"):
        parsed = urllib.parse.urlparse(url)
        if parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("remote image URLs are only allowed for localhost")
        with urllib.request.urlopen(url, timeout=30) as response:
            raw = response.read(MAX_IMAGE_BYTES + 1)
    else:
        if len(url) > (MAX_IMAGE_BYTES * 4 // 3 + 16):
            raise ValueError("image is larger than 20 MiB")
        raw = base64.b64decode(url, validate=False)
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("image is larger than 20 MiB")
    return raw


def load_rgb_image(raw):
    from PIL import Image

    img = Image.open(io.BytesIO(raw))
    img.load()
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(background, rgba)
    return img.convert("RGB")


def model_entry(model_id):
    return {
        "id": model_id,
        "object": "model",
        "created": 0,
        "owned_by": "local",
        "permission": [],
        "root": model_id,
        "parent": None,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "CaptchaOCROpenAI/1.0"
    protocol_version = "HTTP/1.1"

    def _send(self, code, body, content_type="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(code, body)

    def _error(self, code, message, error_type="invalid_request_error", error_code=None):
        self._json(error_object(message, error_type, error_code), code)

    def log_message(self, fmt, *args):
        sys.stderr.write("[openai] %s - %s\n" % (self.address_string(), fmt % args))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        route = urllib.parse.urlparse(self.path).path.rstrip("/") or "/"
        app = self.server.app
        if route in ("/v1/models", "/models"):
            return self._json({"object": "list", "data": [model_entry(app.model_id)]})
        if route.startswith("/v1/models/"):
            requested = route[len("/v1/models/"):]
            if requested != app.model_id:
                return self._error(404, f"unknown model {requested!r}", "not_found_error", "model_not_found")
            return self._json(model_entry(app.model_id))
        if route in ("/health", "/v1/health"):
            return self._json({
                "status": "ok" if app.backend is not None else "loading",
                "ready": app.backend is not None,
                "model": app.model_id,
                "checkpoint": (os.path.relpath(app.checkpoint, ROOT).replace("\\", "/")
                               if app.checkpoint else None),
                "device": app.backend.device if app.backend else None,
                "error": app.error,
            })
        for prefix in ("/v1/chat/completions/", "/chat/completions/"):
            if route.startswith(prefix):
                job_id = route[len(prefix):]
                job = self.server.jobs.snapshot(job_id)
                if job is None:
                    return self._error(404, f"no such background job {job_id!r}",
                                       "not_found_error", "not_found")
                return self._json(job)
        return self._error(404, f"no such route: {route}", "not_found_error", "route_not_found")

    def do_POST(self):
        route = urllib.parse.urlparse(self.path).path.rstrip("/")
        if route not in ("/v1/chat/completions", "/chat/completions"):
            return self._error(404, f"no such route: {route}", "not_found_error", "route_not_found")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return self._error(400, "empty request body")
        if length > MAX_IMAGE_BYTES * 2:
            return self._error(413, "request body is too large")
        body = self.rfile.read(length)
        try:
            payload = json.loads(body.decode("utf-8-sig"))
        except Exception as exc:
            return self._error(400, f"bad JSON: {exc}")
        if not isinstance(payload, dict):
            return self._error(400, "request body must be a JSON object")

        _text, images = request_parts(payload)
        app = self.server.app
        if payload.get("background"):
            return self._submit_background(app, images)
        if not images:
            return self._completion(app, "", "no image was supplied")

        try:
            image = load_rgb_image(decode_image_url(images[0]))
        except Exception as exc:
            return self._error(400, f"cannot read the image: {type(exc).__name__}: {exc}")

        if not app.ready.wait(timeout=MODEL_READY_TIMEOUT_S):
            return self._error(503, "the model is still loading", "server_error", "model_loading")
        if app.backend is None:
            return self._error(500, app.error or "no model loaded", "server_error", "model_unavailable")

        started = time.perf_counter()
        try:
            with app.lock:
                result, _meta = app.predict_frame(image)
        except Exception as exc:
            return self._error(500, f"prediction failed: {type(exc).__name__}: {exc}",
                               "server_error", "prediction_failed")
        code = (result.get("text") or "").strip()
        self.log_message("solved in %.0f ms: %r", (time.perf_counter() - started) * 1000.0, code)
        return self._completion(app, code, None)

    def _submit_background(self, app, images):
        job_id = "chatcmpl-" + uuid.uuid4().hex
        job = {
            "id": job_id,
            "object": "chat.completion",
            "created": int(time.time()),
            "status": "queued",
            "model": app.model_id,
            "choices": [],
            "usage": None,
            "poll_url": f"/v1/chat/completions/{job_id}",
        }
        self.server.jobs.add(job)
        body = json.dumps(job, ensure_ascii=False).encode("utf-8")
        threading.Thread(target=self._run_background, args=(job_id, images, app),
                         daemon=True).start()
        return self._send(200, body)

    def _run_background(self, job_id, images, app):
        jobs = self.server.jobs
        jobs.update(job_id, status="in_progress")
        try:
            if not images:
                jobs.complete(job_id, "")
                return
            try:
                image = load_rgb_image(decode_image_url(images[0]))
            except Exception as exc:
                raise BackgroundFailure(f"cannot read the image: {type(exc).__name__}: {exc}",
                                        "invalid_request_error", "image_unreadable")
            if not app.ready.wait(timeout=MODEL_READY_TIMEOUT_S):
                raise BackgroundFailure("the model is still loading", "server_error", "model_loading")
            if app.backend is None:
                raise BackgroundFailure(app.error or "no model loaded", "server_error",
                                        "model_unavailable")
            started = time.perf_counter()
            try:
                with app.lock:
                    result, _meta = app.predict_frame(image)
            except Exception as exc:
                raise BackgroundFailure(f"prediction failed: {type(exc).__name__}: {exc}",
                                        "server_error", "prediction_failed")
            code = (result.get("text") or "").strip()
            sys.stderr.write("[openai] background %s solved in %.0f ms: %r\n"
                             % (job_id, (time.perf_counter() - started) * 1000.0, code))
            jobs.complete(job_id, code)
        except BackgroundFailure as exc:
            sys.stderr.write("[openai] background %s failed: %s\n" % (job_id, exc.message))
            jobs.fail(job_id, exc.message, exc.error_type, exc.code)
        except Exception as exc:
            sys.stderr.write("[openai] background %s failed: %r\n" % (job_id, exc))
            jobs.fail(job_id, f"background job failed: {type(exc).__name__}: {exc}",
                      "server_error", "background_failed")

    def _completion(self, app, code, note):
        response = {
            "id": "chatcmpl-" + uuid.uuid4().hex,
            "object": "chat.completion",
            "created": int(time.time()),
            "model": app.model_id,
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": code},
                "finish_reason": "stop",
            }],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }
        if note:
            response["system_fingerprint"] = note
        return self._json(response)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, app, background_retention, background_jobs):
        super().__init__(address, handler)
        self.app = app
        self.jobs = JobStore(background_retention, background_jobs)


def main():
    parser = argparse.ArgumentParser(
        description="OpenAI-compatible local captcha OCR server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--device", default="auto", choices=("auto", "cuda", "cpu"))
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--model-id", default="captchaocr-ppocrv6")
    parser.add_argument("--crop-limit", type=int, default=32)
    parser.add_argument("--crop-conf", type=float, default=0.99)
    parser.add_argument("--demo-types", type=int, default=10)
    parser.add_argument("--background-retention", type=float, default=BACKGROUND_RETENTION_S)
    parser.add_argument("--background-jobs", type=int, default=BACKGROUND_MAX_JOBS)
    args = parser.parse_args()

    app = App(args)
    app.model_id = args.model_id
    print(f"[openai] repository root: {ROOT}", flush=True)
    print(f"[openai] checkpoint: {os.path.relpath(app.checkpoint, ROOT) if app.checkpoint else None} "
          f"({app.kind})", flush=True)
    start_loader(app)

    server = Server((args.host, args.port), Handler, app,
                    args.background_retention, args.background_jobs)
    print(f"[openai] serving http://{args.host}:{args.port}/v1  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[openai] stopped", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
