# OpenAI-compatible captcha server

`webapp/openai_server.py` exposes the project's existing PP-OCRv6 captcha recogniser over the
OpenAI Chat Completions API. It is local, offline, and uses the checkpoint already on disk:

```
train/runs/ppocrv6/universal_v1/best.pt
```

The server does not download models. It reuses `webapp/pipeline.App` (the same model, preprocessing,
cropper and vote as the web browser demo), so the answer is the project's real current prediction,
not a separate toy model.

## Start

From the repository root:

```powershell
$env:PYTHONIOENCODING="utf-8"
.venv-gpu\Scripts\python.exe webapp\openai_server.py --port 8000
```

Default address: **http://127.0.0.1:8000/v1**.

Use `.venv-gpu\Scripts\python.exe`: the system Python has no torch. With `--device auto` (the default)
the model uses CUDA when it is available and falls back to CPU otherwise. The model loads in a
background thread; the first request waits until loading finishes (about 13 s on this machine with
CUDA, about 42 s on CPU). Requests before then get a normal response once loading completes.

Useful flags:

| flag | default | meaning |
|---|---|---|
| `--host` | `127.0.0.1` | bind address; keep it local unless you really need remote access |
| `--port` | `8000` | HTTP port |
| `--device` | `auto` | `auto`, `cuda`, or `cpu` |
| `--checkpoint` | `train/runs/ppocrv6/universal_v1/best.pt` | serve another checkpoint |
| `--model-id` | `captchaocr-ppocrv6` | model id returned by `/v1/models` |
| `--crop-limit` | `32` | how many candidate bands the cropper may try |
| `--crop-conf` | `0.99` | confidence below which extra horizontal strips are tried |
| `--background-retention` | `600` | seconds a background job stays pollable after creation |
| `--background-jobs` | `256` | maximum stored background jobs; the oldest are evicted first |

## Endpoints

| method | route | what |
|---|---|---|
| `GET` | `/v1/models` | the served model |
| `GET` | `/v1/models/<id>` | one model |
| `POST` | `/v1/chat/completions` | the prediction (sync, or a job when `background: true`) |
| `GET` | `/v1/chat/completions/<id>` | poll one background job |
| `GET` | `/health` | readiness, checkpoint, device |

`POST /v1/chat/completions` accepts the standard OpenAI message shape. The image may be a data URL
in `messages[].content[].image_url.url`, or a plain string `content`. A text-only request returns
HTTP 200 with an empty code, because there is no image to solve.

The answer is in `choices[0].message.content`: the code only, as one string. `usage` is present with
zero token counts (OCR does not have meaningful LLM token counts). Streaming is not implemented.

## curl example

```powershell
curl.exe -s http://127.0.0.1:8000/v1/models
```

Build a request with a base64 data URL:

```powershell
$b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes("dataset\out_ru\BotFilter\map\001.png"))
$body = @{
  model = "captchaocr-ppocrv6"
  temperature = 0
  messages = @(@{
    role = "user"
    content = @(@{
      type = "image_url"
      image_url = @{ url = "data:image/png;base64,$b64" }
    })
  })
} | ConvertTo-Json -Depth 10
Set-Content -Encoding utf8 request.json $body
curl.exe -s -X POST http://127.0.0.1:8000/v1/chat/completions `
  -H "Content-Type: application/json" --data-binary "@request.json"
```

Example response:

```json
{
  "id": "chatcmpl-...",
  "object": "chat.completion",
  "created": 1760000000,
  "model": "captchaocr-ppocrv6",
  "choices": [{
    "index": 0,
    "message": {"role": "assistant", "content": "6300"},
    "finish_reason": "stop"
  }],
  "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
}
```

## Background mode

Add `"background": true` to the request body to get the OpenAI async semantics on the Chat
Completions route: the POST returns immediately with a job object, and the client polls the job
until its `status` is terminal.

```json
POST /v1/chat/completions
{
  "model": "captchaocr-ppocrv6",
  "background": true,
  "messages": [{"role": "user", "content": [
    {"type": "image_url", "image_url": {"url": "data:image/png;base64,..."}}
  ]}]
}
```

Immediate response — HTTP 200, measured 4 ms and 53 ms on this machine while the prediction itself
takes about 130–190 ms, so the POST does not wait for the model:

```json
{
  "id": "chatcmpl-0493777c36474f9b9df2f973c5b5681d",
  "object": "chat.completion",
  "created": 1794594359,
  "status": "queued",
  "model": "captchaocr-ppocrv6",
  "choices": [],
  "usage": null,
  "poll_url": "/v1/chat/completions/chatcmpl-0493777c36474f9b9df2f973c5b5681d"
}
```

`GET <poll_url>` while the worker thread runs (`in_progress`; a very fast poll may still see
`queued`):

```json
{"id": "chatcmpl-0493777c36474f9b9df2f973c5b5681d", "object": "chat.completion",
 "created": 1794594359, "status": "in_progress", "model": "captchaocr-ppocrv6",
 "choices": [], "usage": null, "poll_url": "/v1/chat/completions/chatcmpl-0493777c..."}
```

When done, the object is the usual completion plus `status: "completed"`:

```json
{"id": "chatcmpl-0493777c36474f9b9df2f973c5b5681d", "object": "chat.completion",
 "created": 1794594359, "status": "completed", "model": "captchaocr-ppocrv6",
 "choices": [{"index": 0, "message": {"role": "assistant", "content": "23254"},
              "finish_reason": "stop"}],
 "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
 "poll_url": "/v1/chat/completions/chatcmpl-0493777c..."}
```

A failure ends in `status: "failed"`, empty `choices`, `usage: null`, and an `error` object:

```json
{"id": "chatcmpl-45210be9dff449ec9ec5d790d4cff917", "status": "failed", "choices": [],
 "usage": null, "error": {"message": "cannot read the image: UnidentifiedImageError: ...",
 "type": "invalid_request_error", "code": "image_unreadable"}}
```

Poll loop (PowerShell) on a dataset image:

```powershell
$b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes("dataset\out_ru\BotFilter\map\001.png"))
$body = @{ model = "captchaocr-ppocrv6"; background = $true
  messages = @(@{ role = "user"; content = @(@{ type = "image_url"
    image_url = @{ url = "data:image/png;base64,$b64" } }) }) } | ConvertTo-Json -Depth 10
Set-Content -Encoding utf8 request.json $body
$job = curl.exe -s -X POST http://127.0.0.1:8000/v1/chat/completions `
  -H "Content-Type: application/json" --data-binary "@request.json" | ConvertFrom-Json
do {
  Start-Sleep -Milliseconds 200
  $state = curl.exe -s "http://127.0.0.1:8000$($job.poll_url)" | ConvertFrom-Json
} while ($state.status -in @("queued", "in_progress"))
$state.choices[0].message.content
```

Statuses are `queued`, `in_progress`, `completed` and `failed`; `cancelled` is never produced because
there is no cancel endpoint. An unknown id, or a job older than the retention window, returns HTTP
404 with the usual error object (`"type": "not_found_error"`). Jobs live in memory only: a server
restart drops them, and they are evicted after `--background-retention` seconds (default **600**,
OpenAI's ~10 minutes) or when the store passes `--background-jobs` (default **256**, oldest first).
The prediction runs in a daemon worker thread and takes `app.lock` exactly like the synchronous path,
so two background requests are solved one after another. The "model is still loading" wait happens
inside the worker, which is why the POST stays fast even during startup.

## Smoke test

```powershell
.venv-gpu\Scripts\python.exe tools\check_openai_server.py `
  --base-url http://127.0.0.1:8000 `
  --image dataset\out_ru\BotFilter\map\001.png `
  --image dataset\out_ru\BotFilter\map\002.png
```

Add `--background` to submit every image with `"background": true`, poll `poll_url` and assert that
the polled content equals the synchronous answer for the same image; it also checks the 404 for an
unknown id and the clean `failed` end state for an undecodable image:

```powershell
.venv-gpu\Scripts\python.exe tools\check_openai_server.py `
  --base-url http://127.0.0.1:8000 `
  --image dataset\out_ru\BotFilter\map\001.png `
  --image dataset\out_ru\BotFilter\map\002.png --background
```

The script checks `GET /v1/models`, a text-only request, and every supplied image. It exits non-zero
if a request fails or an image returns an empty code.

## Checked on the real HolyWorld captcha

The two files produced by the HolyWorld map-wall capture were sent as `data:image/png;base64,...`:

| image | size | returned `choices[0].message.content` |
|---|---|---|
| `captcha_x2.png` (clean black digits) | 1024x768 | `6300` |
| `captcha_color_x2.png` (colour map wall) | 1024x768 | `6300` |

Both requests succeeded on CUDA in about 2.1 s and 1.8 s; the same code was returned for the clean
and the colour version. The source images were the owner's capture under
`C:\Users\Title\Projects\MinecraftBot\captcha-output\maps\`; they are **no longer on disk on this
machine**, so the smoke-test examples above use `dataset/out_ru/BotFilter/map/*.png` instead. The
server does not copy or modify images.

## Limitations

- **Background mode is Chat-Completions-shaped, not the Responses API.** There is no `/v1/responses`
  route, so `background` is accepted only on `/v1/chat/completions`; the async object is a
  `chat.completion` with `status` and `poll_url` added, not an OpenAI Responses object.
- **One image per request.** If several are supplied, the first one is solved.
- **No streaming** (`stream: true` is ignored and a normal JSON response is returned).
- **No arithmetic or word-to-number step.** The server reads what is drawn. Types where the player
  types something other than the drawn text need the project's solver layer, which is not part of
  this endpoint.
- **No Cyrillic guarantee.** The published PP-OCRv6 dictionary has no Cyrillic letters, as documented
  in the archived `CONTINUE.md`.
- **The cropper is heuristic.** Heavy colour noise usually still works because the colour bank
  isolates the code, but a previously unseen style can be cropped wrongly. The endpoint returns the
  current real prediction; it does not claim 100 % accuracy.
- **Local use only.** There is no authentication and URL images are fetched by the server; do not
  expose it to the public internet.
- **One checkpoint, loaded at startup.** Replacing `best.pt` on disk does not affect a running server;
  restart it.
