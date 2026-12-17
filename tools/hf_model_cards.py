#!/usr/bin/env python3
"""Model cards for the four Hugging Face model repositories.

The cards live in the repository so the published pages have a source of truth:

    python tools/hf_model_cards.py                 # list repositories and cards
    python tools/hf_model_cards.py --upload        # upload README.md to each repo
    python tools/hf_model_cards.py --print REPO    # print one rendered card

`tools/export_demo_onnx.py --upload` imports the ONNX cards from here as well.
"""
import argparse
import io
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

DATASET = "https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset"
GITHUB = "https://github.com/Titlehhhh/CaptchaOCR"
SITE = "https://titlehhhh.github.io/CaptchaOCR/"
DEMO = "https://titlehhhh.github.io/CaptchaOCR/demo/"
MEDIUM = "Titlehhhh/captchaocr-ppocrv6-medium"
SMALL = "Titlehhhh/captchaocr-ppocrv6-small"
MEDIUM_ONNX = "Titlehhhh/captchaocr-ppocrv6-medium_onnx"
SMALL_ONNX = "Titlehhhh/captchaocr-ppocrv6-small_onnx"

MEDIUM_CARD = """---
license: apache-2.0
language:
  - en
  - ru
library_name: transformers
pipeline_tag: image-to-text
tags:
  - captcha
  - ocr
  - minecraft
  - pp-ocrv6
  - text-recognition
  - cyrillic
datasets:
  - Titlehhhh/captchaocr-dataset
base_model:
  - PaddlePaddle/PP-OCRv6_medium_rec_safetensors
---

# CaptchaOCR PP-OCRv6 medium — captcha text recogniser

A fine-tuned PP-OCRv6 medium recogniser that reads a cropped answer band (or a whole frame for
styles without a band) from Minecraft anti-bot captchas. 19.1M parameters, 77 MB checkpoint,
18,762 output classes. Latin letters, digits and the Cyrillic letters present in the dataset.

The published checkpoint is `all24_v1`. It is trained on the 24 OCR-able types of the local render
tree (27 types minus the 3 word-to-number types); 3 word-to-number types are excluded.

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

`band.png` is a tight crop of the answer band, not a screenshot. The processor resizes it to
48 × 320, normalises it and decodes CTC with the 18,762-entry dictionary from
`preprocessor_config.json`.

<details>
<summary>Manual CTC decoding</summary>

```python
with open("character_list.txt", encoding="utf-8") as f:
    dictionary = [line.rstrip("\\r\\n") for line in f]   # rstrip, not strip: " " is a class
ids = logits.last_hidden_state.argmax(-1)[0].tolist()
text, prev = [], -1
for i in ids:
    if i != prev and i != 0:        # collapse repeats, drop the blank
        text.append(dictionary[i])
    prev = i
print("".join(text))
```

</details>

## Results

All numbers below were measured on local renders from `dataset/out` and `dataset/out_ru`: the
ground-truth answer band where the type has a `roi`, the whole frame otherwise. They are not from
the automatic cropper pipeline. The generators are not seeded, so a fresh rebuild renders a
different image set.

Grouped holdout of the training split (24 OCR-able types, 200 rows per type, 4,802 rows, greedy
decoding, best epoch 4):

| Metric | Score |
|---|---:|
| Median exact | 0.9475 |
| Micro exact | 0.8873 |
| Median CER | 0.0153 |
| Micro CER | 0.0318 |

Independent sample over all 27 dataset types (seed 42, 200 rows per type, 5,400 rows). The 3
word-to-number types are excluded from training and score 0 on OCR; the other 24 types use the
type-aware masks of `webapp/type_policy.py`. TTA averages logits over the views `id`, `vshift-1`
and `vshift+1`; beam width is 5.

| Decoding | Median exact | Micro exact | CER |
|---|---:|---:|---:|
| Baseline greedy | 0.9300 | 0.7872 | 0.1391 |
| Masked greedy | 0.9300 | 0.7876 | 0.1381 |
| Masked beam | 0.9400 | 0.7893 | 0.1373 |
| TTA + masked beam | 0.9450 | 0.7983 | 0.1350 |

With TTA + masked beam, `Krypton/map`, `ReproductionCAPTCHA`, `AnBot/captcha` and
`CaptchaVerifyZ/map` reach 1.000; the weakest OCR-able types are `InstantlyMoist/Captcha` 0.550,
`XProtect/map` 0.630, `XProtect/code` 0.660 and `sonar/complex` 0.790.

## What it supports and what it does not

| Supports | Does not support |
|---|---|
| Cropped answer bands, noisy bands with lines and shifts, coloured backgrounds | 3 word-to-number styles where the answer is digits but the image shows a word: they need a solver step, not OCR |
| Latin letters, digits, uppercase Cyrillic and the 14 lowercase Cyrillic letters in the dataset dictionary | Characters outside the 18,762-class dictionary, and captcha styles absent from training (the model was trained on 24 types) |
| Whole frames for the trained types without an answer band | A whole game screenshot without a cropper: the cropper ships with the code, not the weights |
| One line of text per image | A guarantee on a style absent from training |

## Limitations

* The 3 word-to-number types score 0% OCR because they are excluded from training; OCR reads the
  visible Russian number word, so `webapp/numberword.py` is needed to turn it into digits. The
  solver maps 100% of local label rows on those types, but it needs the OCR text and does not
  replace adding the types to training.
* `InstantlyMoist/Captcha/textcaptcha` is the weakest trained type; `XProtect/code` and
  `XProtect/map` are read as whole frames and also remain lowest. `haq/mapcha/map` scores 0.925
  with TTA + masked beam, below the strongest types.
* The local render generators are not seeded, so the exact training and evaluation images cannot
  be rebuilt byte for byte; the evaluation uses ground-truth bands and full frames, not the
  automatic cropper.
* PP-OCRv6 small is a separate run (`small_kd_all_v2`, epoch 1, step 1788) trained on 22 train
  types including the sonar styles. Its own one-stage evaluation on 22 held-out styles scores
  median exact 0.6925, micro exact 0.5300, CER 0.0754; that is a different split and protocol from
  the numbers above, so it is not directly comparable. Small is not a drop-in replacement for
  medium and fails on Cyrillic and stylised fonts.
* On 6 confirmed real server screenshots the production cropper reads 6 of 6; those screenshots
  are not published and are not part of the dataset.

## Dataset

[`Titlehhhh/captchaocr-dataset`](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset) is
synthetic: images are rendered by this project's generators to reproduce captchas drawn by
Minecraft anti-bot plugins (four `limbo-photo-3digit` types came from a Python generator not in
the repository; see [docs/DATASET.md](https://github.com/Titlehhhh/CaptchaOCR/blob/main/docs/DATASET.md)).
The published snapshot (revision `16f05b6f65889a9aee179c4e62e92fafa2fc99f7`) holds 27 types from
13 plugins, 270,000 rows in 14 parquet shards; 19 types carry an answer-band `roi`.

Dataset discrepancies pending re-check: local `InstantlyMoist/Captcha/textcaptcha` labels have
`answer` equal to the reverse of `text` on 2,567 of 10,000 rows because the generator's
`reverseCfg` option reverses the answer, while the published inventory reports 0 such rows; local
`haq/mapcha/map` labels carry `roi` on all 10,000 rows while the published inventory reports 9,984
with `roi` and 16 without. Training and evaluation target `text` and the published inventory
snapshot respectively.

## Training

* Base: `PaddlePaddle/PP-OCRv6_medium_rec_safetensors` (Apache-2.0).
* CTC head extended from 18,710 to 18,762 classes with `--expand-charset`, including 14
  lowercase Cyrillic letters.
* Continued from a local `universal_v1` checkpoint, which is not in the repository.
* 24 OCR-able types (the 3 word-to-number types are excluded), 3,000 rows per type with 200 rows
  per type held out grouped by answer, whole-frame examples for types without a `roi`, 6 epochs,
  batch 32, learning rate 5e-6, head learning rate 1e-5, 3 frozen stages, strong augmentation,
  seed 42; best checkpoint at epoch 4, step 10,500.
* Reproducibility limits are in [docs/TRAINING.md](https://github.com/Titlehhhh/CaptchaOCR/blob/main/docs/TRAINING.md).

## Browser ONNX build

The fp16 ONNX export for the browser demo is
[`Titlehhhh/captchaocr-ppocrv6-medium_onnx`](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium_onnx).
Try it at [titlehhhh.github.io/CaptchaOCR/demo/](https://titlehhhh.github.io/CaptchaOCR/demo/).

## License and citation

Weights are **Apache-2.0**. The dataset images follow the licence of the upstream plugin each one
reproduces, so the dataset is mixed; see the dataset card and [`NOTICE`](https://github.com/Titlehhhh/CaptchaOCR/blob/main/NOTICE).
Citation metadata is in [`CITATION.cff`](https://github.com/Titlehhhh/CaptchaOCR/blob/main/CITATION.cff).
"""

SMALL_CARD = """---
license: apache-2.0
language:
  - en
  - ru
library_name: transformers
pipeline_tag: image-to-text
tags:
  - captcha
  - ocr
  - minecraft
  - pp-ocrv6
  - text-recognition
  - cyrillic
datasets:
  - Titlehhhh/captchaocr-dataset
base_model:
  - PaddlePaddle/PP-OCRv6_small_rec_safetensors
---

# CaptchaOCR PP-OCRv6 small

PP-OCRv6 small fine-tuned on the CaptchaOCR dataset. This checkpoint is epoch 1, step 1788
(`small_kd_all_v2`), a separate run from the published medium (`all24_v1`). Small was trained on
22 train types including the sonar styles. It is **not a drop-in replacement** for medium and it
fails on Cyrillic and stylised fonts.

- 5.3M parameters, 18,762 output classes, safetensors
- Base model: `PaddlePaddle/PP-OCRv6_small_rec_safetensors`
- License: Apache-2.0

## Usage

```python
import torch
from PIL import Image
from transformers import PPOCRV6SmallRecForTextRecognition
from transformers import PPOCRV6SmallRecImageProcessor

REPO = "Titlehhhh/captchaocr-ppocrv6-small"
model = PPOCRV6SmallRecForTextRecognition.from_pretrained(REPO).eval()
proc = PPOCRV6SmallRecImageProcessor.from_pretrained(REPO)
inputs = proc(images=[Image.open("band.png").convert("RGB")], return_tensors="pt")
with torch.no_grad():
    logits = model(**inputs)
print(proc.post_process_text_recognition(logits))
```

## Evaluation

On its own one-stage evaluation over 22 held-out styles, a separate split from the 27-type
local-render evaluation of medium, `small_kd_all_v2` scores:

| One-stage recipe, 22 styles | Median exact | Micro exact | CER |
|---|---:|---:|---:|
| PP-OCRv6 small fine-tuned | 0.6925 | 0.5300 | 0.0754 |

The published medium checkpoint (`all24_v1`) is not evaluated on this split, so the two cards are
not directly comparable. Medium: [Titlehhhh/captchaocr-ppocrv6-medium](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium).

## Browser ONNX build

The fp16 ONNX export for the browser demo is
[`Titlehhhh/captchaocr-ppocrv6-small_onnx`](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-small_onnx).
Try it at [titlehhhh.github.io/CaptchaOCR/demo/](https://titlehhhh.github.io/CaptchaOCR/demo/).

## License and citation

Weights are **Apache-2.0**. The dataset images follow the licence of the upstream plugin each one
reproduces, so the dataset is mixed; see the dataset card and [`NOTICE`](https://github.com/Titlehhhh/CaptchaOCR/blob/main/NOTICE).
"""

MEDIUM_ONNX_CARD = """---
license: apache-2.0
tags: [onnx, captcha, ocr, minecraft, pp-ocrv6]
pretty_name: CaptchaOCR PP-OCRv6 medium (ONNX, browser demo)
---

# CaptchaOCR PP-OCRv6 medium - ONNX

ONNX build of the fine-tuned medium recogniser (`all24_v1`, trained on the 24 OCR-able types) for
the [browser demo](https://titlehhhh.github.io/CaptchaOCR/demo/) and ONNX Runtime Web.
The Transformers checkpoint it comes from is
[Titlehhhh/captchaocr-ppocrv6-medium](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium).

- `model_fp16.onnx` - fp16 weights
- `character_list.txt` - the 18,762 output classes, one character per line (index 0 is blank)

Input `pixel_values`: float32 `[batch, 3, 48, 320]`, RGB normalised to [-1, 1], BGR channel order
as in the original processor.
Output `logits`: float32 `[batch, 40, 18762]` (raw logits, before softmax).

## Results

Measured on local renders (`dataset/out`, `dataset/out_ru`), ground-truth answer band where the
type has one and whole frame otherwise, not the automatic cropper. The generators are not seeded.

Grouped holdout of the training split (24 OCR-able types, 4,802 rows, greedy): median exact
0.9475, micro exact 0.8873, median CER 0.0153, micro CER 0.0318.

Independent seed-42 sample over all 27 types (200 rows per type, 5,400 rows; the 3 word-to-number
types are excluded from training and score 0 on OCR):

| Decoding | Median exact | Micro exact | CER |
|---|---:|---:|---:|
| Baseline greedy | 0.9300 | 0.7872 | 0.1391 |
| Masked greedy | 0.9300 | 0.7876 | 0.1381 |
| Masked beam | 0.9400 | 0.7893 | 0.1373 |
| TTA + masked beam | 0.9450 | 0.7983 | 0.1350 |

Limitations: the 3 word-to-number types need the solver in `webapp/numberword.py` and score 0%
OCR; `XProtect/map`, `InstantlyMoist/Captcha`, `XProtect/code` and `sonar/complex` are the weakest
OCR-able types; `haq/mapcha/map` scores 0.925 with TTA + masked beam. See the Transformers card
for the full protocol, training recipe and dataset notes.

Run it in the browser at [titlehhhh.github.io/CaptchaOCR/demo/](https://titlehhhh.github.io/CaptchaOCR/demo/).
The weights can be regenerated from the Transformers checkpoint with
`python tools/export_demo_onnx.py --repo-id Titlehhhh/captchaocr-ppocrv6-medium --out build/model_fp16.onnx`.
Weights are Apache-2.0.
"""

SMALL_ONNX_CARD = """---
license: apache-2.0
tags: [onnx, captcha, ocr, minecraft, pp-ocrv6]
pretty_name: CaptchaOCR PP-OCRv6 small (ONNX, browser demo)
---

# CaptchaOCR PP-OCRv6 small - ONNX

ONNX build of PP-OCRv6 small fine-tuned on the CaptchaOCR dataset, for the
[browser demo](https://titlehhhh.github.io/CaptchaOCR/demo/) and ONNX Runtime Web.
This checkpoint is epoch 1, step 1788 (`small_kd_all_v2`), a separate run from the published medium
(`all24_v1`); small was trained in its own runs on 22 train types including the sonar styles.
It is not a drop-in replacement for medium and fails on Cyrillic and stylised fonts. Its own
one-stage evaluation on 22 held-out styles scores median exact 0.6925, micro exact 0.5300 and
CER 0.0754; medium is evaluated on a different split and protocol, so the figures are not
directly comparable. Medium:
[Titlehhhh/captchaocr-ppocrv6-medium](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium).
Safetensors checkpoint:
[Titlehhhh/captchaocr-ppocrv6-small](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-small).

- `model_fp16.onnx` - fp16 weights
- `character_list.txt` - the 18,762 output classes, one character per line (index 0 is blank)

Input `pixel_values`: float32 `[batch, 3, 48, 320]`, RGB normalised to [-1, 1], BGR channel order
as in the original processor.
Output `logits`: float32 `[batch, 40, 18762]` (raw logits, before softmax).

Run it in the browser at [titlehhhh.github.io/CaptchaOCR/demo/](https://titlehhhh.github.io/CaptchaOCR/demo/).
The weights can be regenerated from the Transformers checkpoint with
`python tools/export_demo_onnx.py --repo-id Titlehhhh/captchaocr-ppocrv6-small --out build/model_fp16.onnx`.
Weights are Apache-2.0.
"""

CARDS = {
    MEDIUM: MEDIUM_CARD,
    SMALL: SMALL_CARD,
    MEDIUM_ONNX: MEDIUM_ONNX_CARD,
    SMALL_ONNX: SMALL_ONNX_CARD,
}


def default_token():
    token = os.environ.get("HF_TOKEN")
    if token:
        return token.strip()
    stored = REPO / ".hf-cache" / "token"
    if stored.is_file():
        return stored.read_text(encoding="utf-8").strip()
    return None


def upload(token=None, message="sync model card from the repository"):
    from huggingface_hub import HfApi

    api = HfApi(token=token if token is not None else default_token())
    for repo_id, text in CARDS.items():
        api.upload_file(path_or_fileobj=io.BytesIO(text.encode("utf-8")),
                        path_in_repo="README.md", repo_id=repo_id, repo_type="model",
                        commit_message=message)
        info = api.model_info(repo_id)
        print("%s %s" % (repo_id, info.sha))
        yield repo_id, info


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--upload", action="store_true", help="upload README.md to each repo")
    parser.add_argument("--print", dest="show", metavar="REPO", help="print one card")
    parser.add_argument("--token", default=None, help="Hugging Face token")
    args = parser.parse_args(argv)
    if args.show:
        if args.show not in CARDS:
            raise SystemExit("unknown repo %r; known: %s"
                             % (args.show, ", ".join(CARDS)))
        sys.stdout.write(CARDS[args.show])
        return 0
    if args.upload:
        for _repo, _info in upload(args.token):
            pass
        return 0
    for repo_id in CARDS:
        print(repo_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
