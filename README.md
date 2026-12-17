# CaptchaOCR: Minecraft Captcha OCR

![Minecraft captchas rendered by the project's Java generators: digits, words and maps in the style of plugin anti-bots](assets/hero.png)

![BotFilter/map](assets/sample-01.png)![CaptchaVerifyZ/map](assets/sample-02.png)![LimboFilter/map](assets/sample-03.png)![haq/mapcha/map](assets/sample-04.png)![GalleryCaptcha/ru-web](assets/sample-05.png)![sonar/complex](assets/sample-06.png)

*Renders of the project's generators, not game screenshots. Russian version: [README.ru.md](README.ru.md).*

[![dataset](https://img.shields.io/badge/dataset-270k_PNG-blue)](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset)
[![types](https://img.shields.io/badge/types-27-informational)](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset)
[![model](https://img.shields.io/badge/model-PP--OCRv6_medium-orange)](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium)
![end-to-end exact](https://img.shields.io/badge/end-to-end_exact-62%25-brightgreen)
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

The end-to-end run measures the whole chain on 840 frames of 21 styles, not just the model on a pre-cut line.

| band from ground truth (ceiling) | band found automatically | whole frame |
|---:|---:|---:|
| 66.79% | **62.26%** | 43.57% |

On cropped answer bands of the closed evaluation split (18 styles: 12 trained styles with held-out rows and 6 unseen types from 4 plugins), the medium model scores median exact 0.8875, micro exact 0.7797 and CER 0.0344. These are numbers on the old 18-style split, not a 27-type benchmark; the published medium checkpoint was trained on only 12 styles. In a separate one-stage evaluation on 22 held-out styles, the published medium checkpoint (`universal_v1`, best epoch 4, step 2440) reaches median exact 0.8575 and the published PP-OCRv6 small checkpoint (`small_kd_all_v2`, best epoch 1, step 1788, its own run on 22 train types including the sonar styles) reaches 0.6925; that split is not the same as the 0.8875 one. Small is about 3.6x smaller and 16.5 points worse there, so it is not a drop-in replacement. What the model handles well and where it fails is in [`docs/MODEL.md`](docs/MODEL.md#what-works-and-what-does-not).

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
