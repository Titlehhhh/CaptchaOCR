# Dataset

The published snapshot is on Hugging Face:
[Titlehhhh/captchaocr-dataset](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset).
It has 240,000 rows in 24 types from 13 plugins, stored as 13 parquet shards under `data/`.
Every type has 10,000 rows. The two trees, `out` and `out_ru`, hold half the rows each.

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

`text` and `answer` differ in 3 word-to-number types, where a solver step converts one into the
other. Train a recogniser on `text`; evaluate a solver on `answer`.
`roi` is present in 16 types and 159,984 rows. For the other rows there is no answer band, so the
whole frame is the input.

## Inventory

[`../dataset/dataset_inventory.json`](../dataset/dataset_inventory.json) is the machine-readable
inventory of the published snapshot. Counts of the published snapshot come from it.

| Item | Value |
|---|---|
| Types / rows / plugins | 24 / 240,000 / 13 |
| Parquet shards | 13 |
| Types with an answer band | 16 (159,984 rows) |
| Word-to-number types | 3 |
| Provenance modes | 6 faithful, 14 clean-room, 4 reconstructed |

Modes label how each type was reconstructed from the upstream plugin. The per-type values are in
the inventory and on the [gallery page](https://titlehhhh.github.io/CaptchaOCR/#gallery).

## Fetching the parquet shards

[`../tools/fetch_dataset.py`](../tools/fetch_dataset.py) downloads the 13 shards and extracts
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
`dataset/out_ru`. Those trees are not in git. On disk there are 27 local types: the 24 published
ones plus `out_ru/LimboFilter/digits`, `out_ru/LimboFilter/background1` and
`out_ru/LimboFilter/background2`, which are not part of the published snapshot.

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
