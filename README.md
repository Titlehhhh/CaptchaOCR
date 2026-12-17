# CaptchaOCR: Minecraft Captcha OCR

![Minecraft captchas rendered by the project's Java generators: digits, words and maps in the style of plugin anti-bots](assets/hero.png)

![BotFilter/map](assets/sample-01.png)![CaptchaVerifyZ/map](assets/sample-02.png)![LimboFilter/map](assets/sample-03.png)![haq/mapcha/map](assets/sample-04.png)![GalleryCaptcha/ru-web](assets/sample-05.png)![sonar/complex](assets/sample-06.png)

*Renders of the project's generators, not game screenshots. Russian version: [README.ru.md](README.ru.md).*

[![dataset](https://img.shields.io/badge/dataset-270k_PNG-blue)](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset)
[![types](https://img.shields.io/badge/types-27-informational)](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset)
[![model](https://img.shields.io/badge/model-PP--OCRv6_medium-orange)](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium)
![micro exact](https://img.shields.io/badge/micro_exact-79.83%25-brightgreen)
![license](https://img.shields.io/badge/license-MIT_%2B_upstream-blue)

A neural network that reads Minecraft captchas, trained on a dataset that reproduces the captchas of real anti-bot plugins. The Java generators in `dataset/generator` and `dataset/generator_ru` reproduce the captchas drawn by 13 real plugins and produce 27 types — 270,000 PNG images, each with labels: what the player types and where the answer line is. Four published `limbo-photo-3digit` types were rendered by a Python generator that is not in this repository, so the generators in the tree cannot rebuild those; see [Local renders](docs/DATASET.md#local-renders). Try the model in your browser at [titlehhhh.github.io/CaptchaOCR/demo/](https://titlehhhh.github.io/CaptchaOCR/demo/); the [gallery and metrics page](https://titlehhhh.github.io/CaptchaOCR/) shows every published type and how accuracy was measured.

[Installation](#installation) · [Usage](#usage) · [What to download](#what-to-download) · [Results](#results) · [Repository map](#repository-map) · [Where to read more](#where-to-read-more)

## Installation

```powershell
git clone https://github.com/Titlehhhh/CaptchaOCR
cd CaptchaOCR
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Requires Python 3.13 and the packages from `requirements.txt` (`transformers`, `torch`); a GPU is not required. `requirements.txt` includes `--extra-index-url https://download.pytorch.org/whl/cu126`, so the pinned CUDA PyTorch wheel resolves in one command and still runs on CPU. For a CPU-only environment install the CPU wheel of the same PyTorch version from <https://download.pytorch.org/whl/cpu> instead. Model weights are a 77 MB checkpoint. The generators need JDK 21. On Linux and macOS use `.venv/bin/python` in place of `.venv\Scripts\python`.

## Usage

```python
import torch
from PIL import Image
from transformers import PPOCRV6SmallRecForTextRecognition
from transformers import PPOCRV6SmallRecImageProcessor

REPO = "Titlehhhh/captchaocr-ppocrv6-medium"
model = PPOCRV6SmallRecForTextRecognition.from_pretrained(REPO).eval()
proc = PPOCRV6SmallRecImageProcessor.from_pretrained(REPO)
inputs = proc(images=[Image.open("band.png").convert("RGB")], return_tensors="pt")
with torch.no_grad():
    logits = model(**inputs)
print(proc.post_process_text_recognition(logits))
```

`band.png` is a crop of the answer band. The model reads one line of text, not the whole picture.

```python
from huggingface_hub import snapshot_download
snapshot_download("Titlehhhh/captchaocr-dataset", repo_type="dataset", local_dir="data")
```

Each dataset row has the columns `image` (PNG bytes), `answer` (the code the player types), `text` (what is drawn), and `roi` (the answer-band box); types without `roi` are read as whole frames. Details are in [`docs/DATASET.md`](docs/DATASET.md).

## What to download

- **Dataset** — [Titlehhhh/captchaocr-dataset](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset): the published snapshot (revision `16f05b6f65889a9aee179c4e62e92fafa2fc99f7`) has 27 types, 270,000 rows, 13 plugins, 14 parquet shards. Each row is an image, the code the player types, the drawn text and the answer-band box where one exists.
- **Model** — [Titlehhhh/captchaocr-ppocrv6-medium](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium): PP-OCRv6 medium fine-tuned on those renders, 19.1M parameters, 77 MB checkpoint, 18,762 output classes. Weights are Apache-2.0.
- **Browser demo** — [titlehhhh.github.io/CaptchaOCR/demo/](https://titlehhhh.github.io/CaptchaOCR/demo/): the medium model and a smaller variant run in the tab through ONNX Runtime Web. Press Load model; weights are fetched from Hugging Face and cached in the browser.
- **Gallery and metrics** — [titlehhhh.github.io/CaptchaOCR/](https://titlehhhh.github.io/CaptchaOCR/): every published type with its answer, region and licence.
- **Local demo** — `.venv\Scripts\python webapp\app.py`, then <http://127.0.0.1:8765/>. Downloads the checkpoint on first run.
- **OpenAI-compatible server** — `.venv\Scripts\python webapp\openai_server.py --port 8000`, then `POST /v1/chat/completions` with an image; `"background": true` returns a job id. See [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

## Results

![picture → answer band → text](assets/pipeline.png)

The published medium checkpoint (`all24_v1`) is trained on the 24 OCR-able types of the dataset (the 3 word-to-number types are excluded). Numbers below were measured on local renders from `dataset/out` and `dataset/out_ru`: the ground-truth answer band where a type has one, the whole frame otherwise. They do not use the automatic cropper, and the generators are not seeded, so a rebuild renders a different image set.

On the grouped holdout of the training split (24 OCR-able types, 4,802 rows, greedy decoding, best epoch 4), the model scores median exact 0.9475, micro exact 0.8873, median CER 0.0153 and micro CER 0.0318.

On an independent seed-42 sample of 200 rows per type over all 27 types (5,400 rows; the 3 word-to-number types are excluded from training and score 0 on OCR), type-aware decoding scores:

| Decoding | Median exact | Micro exact | CER |
|---|---:|---:|---:|
| Baseline greedy | 0.9300 | 0.7872 | 0.1391 |
| Masked greedy | 0.9300 | 0.7876 | 0.1381 |
| Masked beam | 0.9400 | 0.7893 | 0.1373 |
| TTA + masked beam | 0.9450 | 0.7983 | 0.1350 |

TTA averages logits over the views `id`, `vshift-1` and `vshift+1`; beam width is 5. PP-OCRv6 small is a separate run (`small_kd_all_v2`, epoch 1, step 1788) trained on 22 train types including the sonar styles; on its own one-stage evaluation over 22 held-out styles it scores median exact 0.6925, micro exact 0.5300 and CER 0.0754. That split differs from the tables above, so the scores are not directly comparable. Small is about 3.6x smaller, fails on Cyrillic and stylised fonts, and is not a drop-in replacement for medium. What the model handles well and where it fails is in [`docs/MODEL.md`](docs/MODEL.md#what-works-and-what-does-not).

## Repository map

| path | what is inside |
|---|---|
| `dataset/generator/`, `dataset/generator_ru/` | Java captcha generators |
| `dataset/out/`, `dataset/out_ru/` | local renders and labels; not in git |
| `train/` | training code and Hugging Face export |
| `webapp/` | local demo, line cropper and OpenAI-compatible server |
| `tools/` | dataset fetcher, site builder, consistency checks |
| `docs/` | published site, browser demo and docs pages |

## Where to read more

- [Gallery and metrics page](https://titlehhhh.github.io/CaptchaOCR/)
- [Browser demo](https://titlehhhh.github.io/CaptchaOCR/demo/)
- [Model, metrics and limits](docs/MODEL.md)
- [Dataset format and licences](docs/DATASET.md)
- [Training and publishing](docs/TRAINING.md)
- [Development](docs/DEVELOPMENT.md)

## Licence

Code and documentation are MIT ([`LICENSE`](LICENSE)); model weights are Apache-2.0. Dataset images keep the licence of the plugin each one reproduces, so the set is mixed and some plugins forbid commercial use. See [`NOTICE`](NOTICE) and [licence and provenance](docs/DATASET.md#licence-and-provenance). Citation metadata is in [`CITATION.cff`](CITATION.cff).
