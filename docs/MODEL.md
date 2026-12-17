# Recogniser

The published model is
[Titlehhhh/captchaocr-ppocrv6-medium](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium): PP-OCRv6
medium rec fine-tuned on the generated captchas. It has 19.1M parameters and a 77 MB checkpoint
in safetensors, with 18,762 output classes. The base model is
`PaddlePaddle/PP-OCRv6_medium_rec_safetensors`. Weights are Apache-2.0.

`--expand-charset` extends the CTC dictionary with the Cyrillic characters missing from the
pretrained head. Without that extension the Cyrillic types cannot be trained. The published
training recipe is in [Training](TRAINING.md#published-recipe).

## What works and what does not

What works:

- The dataset reproduces 27 captcha types from 13 plugins: 6 faithful ports, 17 clean-room reimplementations and 4 reconstructed from reference screenshots.
- Picking the answer band automatically is more accurate than reading the whole picture (62.26% against 43.57% end to end).
- The model reads Latin letters, digits and the Cyrillic characters present in the dataset.

What does not:

- The 3 word-to-number styles need a separate solver step; OCR alone does not solve them, and they are excluded from recogniser training.
- Types without an answer band (`roi`) are read as whole frames and score lowest.
- The band cropper is the bottleneck of the end-to-end pipeline. On XProtect styles it is worse than reading the whole frame, so the fallback rule matters.
- PP-OCRv6 small is not a drop-in replacement for medium: it loses 16.5 points of median exact and fails on Cyrillic and stylised fonts.
- The generators are not seeded, so a rebuild gives a different random set of images and answers.

## Numbers

Numbers below come from evaluation runs on a closed split of 18 styles: 11 seen styles with
held-out rows and 6 unseen plugins. The measurement scripts live in git history. No new
evaluation was run for the [metrics page](https://titlehhhh.github.io/CaptchaOCR/#results) or
for this page.

On cropped answer bands:

| Metric | Value |
|---|---|
| Median exact | 0.8875 |
| Micro exact | 0.7797 |
| CER | 0.0344 |

End to end, "frame, find the answer band, read it", on 840 frames of the same split:

| Input to the recogniser | Exact answer |
|---|---|
| Ground-truth band (ceiling) | 66.79% |
| Automatic cropper | 62.26% |
| Whole frame | 43.57% |

The cropper is the bottleneck, not the recogniser.

In a separate one-stage evaluation on 22 held-out styles (not the same split as the 0.8875
band evaluation), PP-OCRv6 medium reaches median exact 0.8575 and PP-OCRv6 small 0.6925. The
published `finetune_meta.json` metadata shows different runs: medium's best checkpoint is epoch
4, step 2440 (`universal_v1`), small's is epoch 1, step 1788 (`small_kd_all_v2`). Small is not a
drop-in replacement for medium.

## Where it fails

Weakest types on the evaluation split: InstantlyMoist 0.240, XProtect/map 0.270,
XProtect/code 0.360, sonar/standard 0.571 exact. Types without an answer band are read as whole
frames and score lowest. On XProtect types the cropper is worse than reading the whole frame, so
the fallback rule matters.

The [gallery page](https://titlehhhh.github.io/CaptchaOCR/#gallery) lists region and licence for
each published type.

## Browser ONNX builds

The browser demo in `docs/demo/` uses fp16 ONNX exports of the recognisers, fetched from Hugging
Face and cached in the browser. No ONNX weights or `character_list.txt` are in the current tree;
four earlier ONNX files and `character_list.txt` were added in commit 0d3aa0f and remain in
earlier git history. The demo has two models:

| Demo model | Hugging Face repository | Source checkpoint |
|---|---|---|
| PP-OCRv6 medium | [Titlehhhh/captchaocr-ppocrv6-medium_onnx](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium_onnx) | [Titlehhhh/captchaocr-ppocrv6-medium](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium) |
| PP-OCRv6 small | [Titlehhhh/captchaocr-ppocrv6-small_onnx](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-small_onnx) | [Titlehhhh/captchaocr-ppocrv6-small](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-small) |

Each `_onnx` repository holds `model_fp16.onnx` and `character_list.txt`; `docs/demo/js/model.js`
pins their resolve URLs to a commit SHA. The medium ONNX was checked against the existing demo
export on a random input: the argmax matches and the logits agree closely.

[`../tools/export_demo_onnx.py`](../tools/export_demo_onnx.py) regenerates the ONNX from a published
safetensors repository, checks it against the transformers model, and with `--upload` writes it to
the matching `_onnx` repository together with the repo-owned model card from
[`../tools/hf_model_cards.py`](../tools/hf_model_cards.py). It exports raw logits (the transformers
head applies softmax, which the demo does itself).

## Inference cost

Measured inference cost for batch 1 and batch 32, and for PP-OCRv6 small, is in the Results
section of the [metrics page](https://titlehhhh.github.io/CaptchaOCR/#results). The page is built
from `facts.json` by [`../tools/build_site.py`](../tools/build_site.py); see
[Development](DEVELOPMENT.md#generated-files).
