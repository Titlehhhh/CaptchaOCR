# Development

Python 3.13+ is required. `requirements.txt` installs the Python dependencies; on Windows it is
normally installed into `.venv-gpu` for CUDA work or `.venv` for the demo. Scripts that use only
the standard library can run with the system Python. All paths below are relative to the
repository root.

## Repository layout

| Path | Contents |
|---|---|
| `assets/` | README illustrations |
| `dataset/generator/`, `dataset/generator_ru/` | Java generators (JDK 21) |
| `dataset/out`, `dataset/out_ru` | local renders, not in git |
| `dataset/full/` | output of the fetcher, not in git |
| `dataset/dataset_inventory.json` | machine-readable inventory of the published snapshot |
| `train/` | CRNN+CTC training, PP-OCRv6 fine-tune, Hugging Face export |
| `tools/` | dataset fetch, parquet export, checkers, site builder |
| `webapp/` | offline demo and OpenAI-compatible server |
| `docs/` | GitHub Pages root: generated site plus these markdown pages |
| `build.ps1` | rebuild both render trees from the generators |
| `facts.json` | single source of truth for published numbers on the site |
| `README.md`, `README.ru.md` | entry points, English and Russian |
| `NOTICE`, `LICENSE`, `CITATION.cff` | licence notices and citation metadata |

## Generated files

| Command | Writes |
|---|---|
| `.\build.ps1` | `dataset/out/`, `dataset/out_ru/` (PNG and `labels.jsonl`) |
| `python tools/fetch_dataset.py` | `dataset/full/data/` shards and `dataset/full/out*/...` renders |
| `python tools/export_parquet.py` | `build/parquet/data/` shards and `build/parquet/README.md` |
| `python tools/build_site.py` | `docs/index.html`, `docs/thumbs/`, `docs/og.png` |
| `python train/export_ppocr_hf.py` | a Hugging Face model folder near the checkpoint |
| `python tools/export_demo_onnx.py` | fp16 ONNX for the browser demo, in `build/` |

`docs/index.html`, `docs/thumbs/` and `docs/og.png` are never edited by hand. The site builder
takes its numbers from `facts.json` and its type list from `dataset/dataset_inventory.json`;
thumbs come from the local renders. `docs/.nojekyll` tells GitHub Pages to serve the folder as
it is. `docs/*.md` are hand-written pages served alongside the site.

## Checks

```powershell
python tools/check_consistency.py
python tools/check_consistency.py --strict
python tools/check_consistency.py --quiet
```

`check_consistency.py` uses the standard library only. It compares `facts.json` with the
inventory, README files, `CITATION.cff` and the generated site, and it looks for numbers that
belong to an older snapshot. `--strict` also fails on warnings.

Other checkers read local renders and need the dependencies from `requirements.txt`:

| Script | What it checks |
|---|---|
| `tools/check_labels_and_roi.py` | labels re-derived from a render tree; answer bands inside the canvas |
| `tools/check_bands.py` | whether the band carries the answer, its ink, or the caption ink |
| `tools/check_composite_scale.py` | scale of the composite GalleryCaptcha canvas |
| `tools/measure_glyphs.py` | glyph height of a type in pixels |
| `tools/summarise_roi.py` | per-type band sizes |
| `tools/audit_sources.py` | upstream `source` values in `labels.jsonl` |
| `tools/check_openai_server.py` | smoke test of the running OpenAI-compatible server |

Example commands:

```powershell
python tools/check_labels_and_roi.py dataset/out_ru
python tools/check_bands.py --mode summary dataset/out_ru
python tools/check_openai_server.py --image <image>
```

`tools/check_openai_server.py` needs a running server started with
`webapp/openai_server.py`; `--background` exercises the async job path.

## Where facts live

Counts of the published snapshot come from `dataset/dataset_inventory.json` and `facts.json`.
[Dataset](DATASET.md) owns the row fields, inventory and licences. [Recogniser](MODEL.md) owns
the model facts and measured results. [Training](TRAINING.md) owns the recipes and their limits.
Keep one fact in one place and link to it from the others. The gallery and metrics page is
published from `docs/` at
[https://titlehhhh.github.io/CaptchaOCR/](https://titlehhhh.github.io/CaptchaOCR/); the code is
at [https://github.com/Titlehhhh/CaptchaOCR](https://github.com/Titlehhhh/CaptchaOCR).
