# Dataset

The published snapshot is on Hugging Face:
[Titlehhhh/captchaocr-dataset](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset)
at revision `16f05b6f65889a9aee179c4e62e92fafa2fc99f7`.
It has 270,000 rows in 27 types from 13 plugins, stored as 14 parquet shards under `data/`.
Every type has 10,000 rows. The tree `out` holds 12 types and 120,000 rows; `out_ru` holds 15 types
and 150,000 rows.

```python
from datasets import load_dataset

ds = load_dataset("Titlehhhh/captchaocr-dataset", split="train")
print(ds[0]["type_id"], ds[0]["answer"], ds[0]["roi"])
```

## Row fields

| Field | Meaning |
|---|---|
| `image` | PNG bytes |
| `file` | file name inside the type directory |
| `type_id` | type path, for example `out/Archy-X/Krypton/map` |
| `plugin` | upstream plugin |
| `captcha` | captcha type inside the plugin |
| `answer` | what the player types |
| `text` | what is drawn on the picture |
| `prompt` | task text shown by the plugin |
| `roi` | answer band `[x, y, w, h]` |
| `width`, `height` | PNG size in pixels |
| `source` | upstream class and method the type was re-implemented from |
| `tree` | `out` or `out_ru` |

`text` is the drawn string and `answer` is what the player types. They differ in the 3
word-to-number types, where [`../webapp/numberword.py`](../webapp/numberword.py) converts Russian
number words into digits; on the local label rows it maps every row of those types to `answer`.
Recognisers train on `text`, and a solver is applied to the OCR output afterwards. In local
`InstantlyMoist/Captcha/textcaptcha` labels, 2,567 of 10,000 rows also have `answer` equal to the
reverse of `text`, because the generator's `reverseCfg` option reverses the answer; the published
inventory reports `rows_text_ne_answer = 0` for this type. That is a discrepancy between the
published snapshot and the local renders, pending re-check. The recogniser targets `text`, so
training and recognition are unaffected.

`roi` is present in 19 types and 189,984 rows of the published snapshot. For the other 80,016 rows
there is no answer band, so the whole frame is the input. Local `haq/mapcha/map` labels currently
have `roi` on all 10,000 rows, while the published inventory reports 9,984 rows with `roi` and 16
without; this local drift is also pending re-check and does not change the published inventory
counts above.

## Inventory

[`../dataset/dataset_inventory.json`](../dataset/dataset_inventory.json) is the machine-readable
inventory of the published snapshot. Counts of the published snapshot come from it.

| Item | Value |
|---|---|
| Types / rows / plugins | 27 / 270,000 / 13 |
| Parquet shards | 14 |
| Types with an answer band | 19 (189,984 rows) |
| Word-to-number types | 3 |
| Provenance modes | 6 faithful, 17 clean-room, 4 reconstructed |

Modes label how each type was reconstructed from the upstream plugin. The per-type values are in
the inventory and on the [gallery page](https://titlehhhh.github.io/CaptchaOCR/#gallery).

The published inventory records `rows_text_ne_answer = 0` for `InstantlyMoist/Captcha/textcaptcha`
and 16 rows without `roi` for `haq/mapcha/map`; local labels show 2,567 reversed-answer rows and
10,000 rows with `roi` on those types respectively. Treat the local values as drift pending
re-check and the inventory as the description of the published parquet snapshot.

## Fetching the parquet shards

[`../tools/fetch_dataset.py`](../tools/fetch_dataset.py) downloads the 14 shards and extracts
PNG files with a `labels.jsonl` per type. The destination is `dataset/full`, with shards in
`dataset/full/data/` and renders in `dataset/full/out*/...`.

```powershell
python tools/fetch_dataset.py --dry-run
python tools/fetch_dataset.py
python tools/fetch_dataset.py --types haq/mapcha/map GalleryCaptcha/ru-symbols
```

`--dry-run` prints the plan without network access. `--types` takes substrings of type ids; it
still downloads whole shards and filters rows during extraction. Use `--dest` to change the
destination and `--inventory` to point at another inventory file. The fetcher needs
`huggingface_hub` and `pyarrow`, both in `requirements.txt`.

## Local renders

[`../build.ps1`](../build.ps1) compiles the Java generators and fills `dataset/out` and
`dataset/out_ru`. Those trees are not in git. On disk there are 27 local types, matching the 27
types in the published snapshot, including the three `out_ru/LimboFilter` types `digits`,
`background1` and `background2`.

Four published types under `out_ru/limbo-photo-3digit` were rendered by a Python generator that
is not in this repository. The Java generators cannot rebuild them from this tree. See
[Limits](TRAINING.md#limits) for what that means for training.

The generator sources are described as covering 46 captcha types. That is a historical count, not
one verified by compiling this tree. Use the inventory and the local tree for current counts.

## Licence and provenance

Every image is a render by this project's generators, but it reproduces the rendering of a
third-party plugin. The licence of a row is the licence of that plugin. Licences include MIT,
BSD-2-Clause, GPL-3.0 and AGPL-3.0; several plugins reserve all rights or have no established
licence. The dataset has no single licence. The per-plugin breakdown is on the
[dataset card](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset) and in the `source`
field of `labels.jsonl`. [`../NOTICE`](../NOTICE) states the caveats for the dataset and the
published weights. Citation metadata is in [`../CITATION.cff`](../CITATION.cff).

Real server screenshots are not published. They are not part of the dataset or of this
repository. Code and documentation are MIT ([`../LICENSE`](../LICENSE)); model weights are
Apache-2.0.
