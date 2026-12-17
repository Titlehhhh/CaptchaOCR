# Recogniser

The published model is
[Titlehhhh/captchaocr-ppocrv6-medium](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium): PP-OCRv6
medium rec fine-tuned on the generated captchas. It has 19.1M parameters and a 77 MB checkpoint
in safetensors, with 18,762 output classes. The base model is
`PaddlePaddle/PP-OCRv6_medium_rec_safetensors`. Weights are Apache-2.0.

The published checkpoint is `all24_v1`. It is trained on the 24 OCR-able types of the dataset:
the 3 word-to-number types are excluded. It continues from a local `universal_v1` checkpoint and
uses the recipe in [Training](TRAINING.md#published-recipe).

`--expand-charset` extends the CTC dictionary with the Cyrillic characters missing from the
pretrained head. Without that extension the Cyrillic types cannot be trained.

## What works and what does not

What works:

- The dataset reproduces 27 captcha types from 13 plugins: 6 faithful ports, 17 clean-room reimplementations and 4 reconstructed from reference screenshots.
- The model reads Latin letters, digits and the Cyrillic characters present in the dataset.
- The published metrics use the ground-truth answer band for types that have one and the whole frame for the types without a band.

What does not:

- The 3 word-to-number styles need a separate solver step; OCR alone does not solve them, and they are excluded from recogniser training. [`../webapp/numberword.py`](../webapp/numberword.py) maps Russian number words to digits and solves 100% of local label rows on those types, but the current medium model was not trained on them and scores 0% OCR there, so the solver alone does not fix them yet.
- Types without an answer band (`roi`) are read as whole frames.
- The automatic band cropper is not part of the reported metrics; it is a separate pipeline stage in the code.
- PP-OCRv6 small is a separate run on 22 train types. It is not evaluated on the same protocol as medium, fails on Cyrillic and stylised fonts, and is not a drop-in replacement for medium.
- The generators are not seeded, so a rebuild gives a different random set of images and answers.

## Numbers

Numbers below come from the published `all24_v1` checkpoint on local renders from `dataset/out`
and `dataset/out_ru`: the ground-truth answer band where a type has an `roi`, the whole frame
otherwise. They do not use the automatic cropper. The generators are not seeded, so the evaluation
images cannot be rebuilt byte for byte.

Grouped holdout of the training split (24 OCR-able types, 200 rows per type held out grouped by
answer, 4,802 rows, greedy decoding, best epoch 4):

| Metric | Value |
|---|---:|
| Median exact | 0.9475 |
| Micro exact | 0.8873 |
| Median CER | 0.0153 |
| Micro CER | 0.0318 |

Independent sample over all 27 dataset types (seed 42 and 200 rows per type; 5,400 rows). The 3
word-to-number types are excluded from training and score 0 on OCR. Masked modes apply the
type-aware alphabets and length bounds from [`../webapp/type_policy.py`](../webapp/type_policy.py);
TTA averages logits over the views `id`, `vshift-1` and `vshift+1`; beam width is 5:

| Decoding | Median exact | Micro exact | CER |
|---|---:|---:|---:|
| Baseline greedy | 0.9300 | 0.7872 | 0.1391 |
| Masked greedy | 0.9300 | 0.7876 | 0.1381 |
| Masked beam | 0.9400 | 0.7893 | 0.1373 |
| TTA + masked beam | 0.9450 | 0.7983 | 0.1350 |

TTA + masked beam median CER is 0.0150. With TTA + masked beam, `Krypton/map`,
`ReproductionCAPTCHA`, `AnBot/captcha` and `CaptchaVerifyZ/map` reach 1.000 exact; the weakest
OCR-able types are `InstantlyMoist/Captcha` 0.550, `XProtect/map` 0.630, `XProtect/code` 0.660
and `sonar/complex` 0.790. `haq/mapcha/map` scores 0.925 with TTA + masked beam.

PP-OCRv6 small (`small_kd_all_v2`, best epoch 1, step 1788) is a separate run on 22 train types
including the sonar styles. On its own one-stage evaluation over 22 held-out styles it scores
median exact 0.6925, micro exact 0.5300 and CER 0.0754. That is a different split and protocol
from the numbers above, so the scores are not directly comparable. Small is about 3.6 times
smaller and about 1.4 times faster at batch 32; it fails on Cyrillic and stylised fonts and is
not a drop-in replacement for medium.

Dataset note: local `InstantlyMoist/Captcha/textcaptcha` labels have `answer` equal to the
reverse of `text` on 2,567 of 10,000 rows because the generator's `reverseCfg` reverses the
answer, while the published inventory reports 0 such rows. Training and evaluation target
`text`, so recogniser scores are unaffected. Local `haq/mapcha/map` labels carry `roi` on all
10,000 rows while the published inventory records 16 rows without; see
[Dataset](DATASET.md#row-fields) for both discrepancies.

## Type-aware decoding and word-to-number solver

Where the captcha type is known, [`../webapp/type_policy.py`](../webapp/type_policy.py) provides
per-type alphabets and length constraints derived from the labels and generators. Evaluation and
inference can mask CTC log-probabilities to the type's allowed characters, run prefix beam search
with those constraints, and average logits over mild TTA views; [`../train/eval_per_type.py`](../train/eval_per_type.py)
measures baseline, masked greedy, beam and TTA on the same seeded 200-row/type local sample and
can also evaluate a local `.pt` checkpoint with `--checkpoint`. With an unknown type there is no
mask, so general image upload and the browser demo keep the plain greedy path. For the 3
word-to-number types, [`../webapp/numberword.py`](../webapp/numberword.py) implements the Russian
number-word spell/parse solver and can post-process OCR text when the type is known; it maps 100%
of local label rows on those types to `answer`, but the current medium model scores 0% OCR on
them, so the solver alone does not fix them until those types are added to a fine-tune.

## Where it fails

Weakest OCR-able types with TTA + masked beam on the 27-type sample: `InstantlyMoist/Captcha`
0.550, `XProtect/map` 0.630, `XProtect/code` 0.660, `sonar/complex` 0.790. Types without an
answer band are read as whole frames. `haq/mapcha/map` scores 0.925, below the strongest types.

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
pins their resolve URLs to a commit SHA. The medium ONNX export was checked against the
Transformers model on a random input: argmax matches and the logits agree closely.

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
