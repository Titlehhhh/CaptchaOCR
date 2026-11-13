#!/usr/bin/env python
import argparse
import base64
import json
import sys
import time
import urllib.error
import urllib.request


def post_json(base_url, route, payload):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(base_url + route, data=data, method="POST")
    request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"raw": body}
        return exc.code, parsed


def get_json(base_url, route):
    with urllib.request.urlopen(base_url + route, timeout=30) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def get_json_or_error(base_url, route):
    try:
        return get_json(base_url, route)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"raw": body}
        return exc.code, parsed


def poll_job(base_url, route, timeout=120.0, interval=0.2):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        status, job = get_json(base_url, route)
        state = job.get("status")
        if state != last:
            print(f"GET {route} -> {status} status={state!r}")
            last = state
        if state in ("completed", "failed", "cancelled"):
            return status, job
        time.sleep(interval)
    raise TimeoutError(f"job {route} did not finish within {timeout:.0f} s")


def chat_payload(model, image_path=None, text="solve the captcha"):
    content = [{"type": "text", "text": text}]
    if image_path:
        with open(image_path, "rb") as handle:
            encoded = base64.b64encode(handle.read()).decode("ascii")
        content.append({
            "type": "image_url",
            "image_url": {"url": "data:image/png;base64," + encoded},
        })
    return {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0,
    }


def main():
    parser = argparse.ArgumentParser(description="Smoke-test the local OpenAI-compatible captcha server")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--model", default="captchaocr-ppocrv6")
    parser.add_argument("--image", action="append", default=[])
    parser.add_argument("--background", action="store_true",
                        help="submit each image with background=true and poll the job to completion")
    args = parser.parse_args()
    base_url = args.base_url.rstrip("/")
    failures = []

    try:
        status, models = get_json(base_url, "/v1/models")
        ids = [item.get("id") for item in models.get("data", [])]
        print(f"GET /v1/models -> {status} {ids}")
        if status != 200 or args.model not in ids:
            failures.append("GET /v1/models did not list the requested model")
    except Exception as exc:
        print(f"GET /v1/models -> FAILED {type(exc).__name__}: {exc}")
        failures.append("GET /v1/models failed")

    try:
        status, answer = post_json(base_url, "/v1/chat/completions",
                                   chat_payload(args.model, None, "hello"))
        content = answer.get("choices", [{}])[0].get("message", {}).get("content")
        print(f"POST /v1/chat/completions (text only) -> {status} content={content!r}")
        if status != 200 or "usage" not in answer:
            failures.append("text-only chat completion failed")
    except Exception as exc:
        print(f"POST /v1/chat/completions (text only) -> FAILED {type(exc).__name__}: {exc}")
        failures.append("text-only chat completion failed")

    for path in args.image:
        sync_content = None
        try:
            status, answer = post_json(base_url, "/v1/chat/completions", chat_payload(args.model, path))
            sync_content = answer.get("choices", [{}])[0].get("message", {}).get("content")
            usage = answer.get("usage")
            print(f"POST {path} -> {status} content={sync_content!r} usage={usage}")
            if status != 200 or not sync_content:
                failures.append(f"no code returned for {path}")
        except Exception as exc:
            print(f"POST {path} -> FAILED {type(exc).__name__}: {exc}")
            failures.append(f"request failed for {path}")

        if not args.background:
            continue
        try:
            payload = chat_payload(args.model, path)
            payload["background"] = True
            started = time.perf_counter()
            status, job = post_json(base_url, "/v1/chat/completions", payload)
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            job_id = job.get("id")
            print(f"POST {path} (background) -> {status} id={job_id} "
                  f"status={job.get('status')!r} in {elapsed_ms:.0f} ms")
            if status != 200 or job.get("status") not in ("queued", "in_progress"):
                failures.append(f"background submit for {path} did not queue")
                continue
            route = job.get("poll_url") or f"/v1/chat/completions/{job_id}"
            final_status, final = poll_job(base_url, route)
            content = final.get("choices", [{}])[0].get("message", {}).get("content")
            if final.get("status") != "completed":
                failures.append(f"background job for {path} ended as {final.get('status')!r}")
            elif content != sync_content:
                failures.append(f"background content {content!r} != sync content "
                                f"{sync_content!r} for {path}")
            else:
                print(f"background {job_id} completed content={content!r} matches sync")
        except Exception as exc:
            print(f"POST {path} (background) -> FAILED {type(exc).__name__}: {exc}")
            failures.append(f"background request failed for {path}")

    if args.background:
        bogus = "/v1/chat/completions/chatcmpl-does-not-exist"
        status, body = get_json_or_error(base_url, bogus)
        error = body.get("error") or {}
        print(f"GET {bogus} -> {status} error_type={error.get('type')!r}")
        if status != 404 or error.get("type") != "not_found_error":
            failures.append("unknown background job did not return 404 not_found_error")

        broken = chat_payload(args.model, None)
        broken["background"] = True
        broken["messages"] = [{"role": "user", "content": [{
            "type": "image_url",
            "image_url": {"url": "data:image/png;base64,bm90LWFuLWltYWdl"},
        }]}]
        try:
            status, job = post_json(base_url, "/v1/chat/completions", broken)
            print(f"POST undecodable image (background) -> {status} status={job.get('status')!r}")
            if status != 200:
                failures.append("background submit with an undecodable image did not return 200")
            else:
                route = job.get("poll_url") or f"/v1/chat/completions/{job.get('id')}"
                final_status, final = poll_job(base_url, route)
                error = final.get("error") or {}
                print(f"background undecodable image -> status={final.get('status')!r} "
                      f"error={error.get('code')!r}")
                if final.get("status") != "failed" or not error.get("message"):
                    failures.append("background job with an undecodable image did not fail cleanly")
        except Exception as exc:
            print(f"POST undecodable image (background) -> FAILED {type(exc).__name__}: {exc}")
            failures.append("background request with an undecodable image failed")

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
