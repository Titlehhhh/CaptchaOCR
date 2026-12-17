# Development

Python 3.13 is required. `requirements.txt` installs the Python dependencies in one command
(it includes the PyTorch CUDA index and the wheel also runs on CPU); on Windows it is normally
installed into `.venv-gpu` for CUDA work or `.venv` for the demo. Scripts that use only the
standard library can run with the system Python. All paths below are relative to the repository
root.

## Repository layout

| Path | Contents |
|---|---|
| `assets/` | README illustrations |
| `dataset/generator/`, `dataset/generator_ru/` | Java generators (JDK 21) |
| `dataset/out`, `dataset/out_ru` | local renders, not in git |
| `dataset/full/` | output of the fetcher, not in git |
| `dataset/dataset_inventory.json` | machine-readable inventory of the published snapshot |
| `train/` | CRNN+CTC training, PP-OCRv6 fine-tune, Hugging Face export |
| `tools/` | dataset fetch, parquet export, checkers, site builder, model cards, ONNX export |
| `webapp/` | offline demo and OpenAI-compatible server |
| `docs/` | GitHub Pages root: generated site plus these markdown pages |
| `docs/demo/` | hand-maintained browser demo (HTML/CSS/JS and sample images); weights come from Hugging Face |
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
| `python tools/export_demo_onnx.py --upload` | ONNX weights, `character_list.txt` and the repo-owned model card to the matching `_onnx` repo |
| `python tools/hf_model_cards.py --upload` | the repo-owned `README.md` model cards to all four model repos |

`docs/index.html`, `docs/thumbs/` and `docs/og.png` are never edited by hand. The site builder
takes its numbers from `facts.json` and its type list from `dataset/dataset_inventory.json`;
thumbs come from the local renders. `docs/.nojekyll` tells GitHub Pages to serve the folder as
it is. `docs/*.md` are hand-written pages served alongside the site.

## Publishing the site

GitHub Pages serves `docs/` from `main` (branch source `main`, folder `/docs`). There is no
server-side build: `docs/index.html`, `docs/site.css`, `docs/site.js`, `docs/thumbs/` and
`docs/og.png` are generated locally with `python tools/build_site.py` and committed.
`docs/demo/` is a hand-maintained static page; `docs/*.md` are hand-written. `docs/.nojekyll`
keeps GitHub Pages from running Jekyll over the folder.

```powershell
gh api -X POST repos/Titlehhhh/CaptchaOCR/pages -f "source[branch]=main" -f "source[path]=/docs"
gh api -X PATCH repos/Titlehhhh/CaptchaOCR -f homepage="https://titlehhhh.github.io/CaptchaOCR/"
```

The live pages are <https://titlehhhh.github.io/CaptchaOCR/> and the browser demo at
<https://titlehhhh.github.io/CaptchaOCR/demo/>.

## Browser demo and model hosting

The demo in `docs/demo/` loads no weights on page open. Pressing **Load model** fetches the
character list and ONNX weights from Hugging Face, showing percent and MB in the progress bar.
Choosing another model in the select immediately starts loading it and releases the old ONNX
session. Both the character list and the weights are stored in Cache Storage keyed by their
pinned Hugging Face URL, so a second load comes from the browser cache. Browsers without Cache
Storage fall back to plain network fetches.

`docs/demo/js/model.js` has exactly two entries, medium and small. Their `url` and `charsUrl`
are pinned to a Hugging Face `resolve/<commit sha>/...` URL; no ONNX weights or `character_list`
are in the current tree (`*.onnx` is ignored); four earlier ONNX files and `character_list.txt`
were added in commit 0d3aa0f and remain in earlier git history. The browser cache name is
`CACHE_NAME` in `model.js`; bump it whenever cached entry format, validation, or the pinned ONNX
URLs change, and note the bump here. To update the demo weights:

1. Export from the published safetensors repo with
   `python tools/export_demo_onnx.py --repo-id <repo> --upload` (it verifies ONNX output against
   transformers before uploading `model_fp16.onnx`, `character_list.txt` and the repo-owned
   `README.md` card).
2. Copy the new commit SHA from the `_onnx` repo into the `url` and `charsUrl` in
   `docs/demo/js/model.js`, and update `bytes` if the file size changed. The cached ONNX length is
   validated against `bytes` and the character list against the expected class count; bad cached
   entries are deleted and refetched. Bump `CACHE_NAME` (currently `captchaocr-demo-models-v4`)
   when the cache format, validation, or pinned URLs change.
3. Run `python tools/check_consistency.py`; it checks the pinned URLs and SHAs, model byte sizes,
   ORT version agreement between `model.js` and the CDN script tag, local JS imports, sample
   paths and local script/style references, and fails if any `*.onnx` or `character_list.txt` is
   in the tree.

The four model repositories and their repo-owned cards in `tools/hf_model_cards.py`:

| Repository | Contents |
|---|---|
| `Titlehhhh/captchaocr-ppocrv6-medium` | Transformers safetensors of the medium recogniser |
| `Titlehhhh/captchaocr-ppocrv6-small` | Transformers safetensors of the small recogniser |
| `Titlehhhh/captchaocr-ppocrv6-medium_onnx` | `model_fp16.onnx` and `character_list.txt` for the medium model |
| `Titlehhhh/captchaocr-ppocrv6-small_onnx` | `model_fp16.onnx` and `character_list.txt` for the small model |

Edit card text in `tools/hf_model_cards.py`, then run `python tools/hf_model_cards.py --upload`.
Do not create card files in temporary folders.

## Checks

```powershell
python tools/check_consistency.py
python tools/check_consistency.py --strict
python tools/check_consistency.py --quiet
```

`check_consistency.py` uses the standard library only. It compares `facts.json` with the
inventory, README files, `CITATION.cff` and the generated site, looks for numbers that belong to
an older snapshot, and checks the demo assets (pinned Hugging Face URLs and SHAs, model byte
sizes, ORT version agreement, local JS imports, sample images, local script/style references and
no `*.onnx` or `character_list.txt` in the tree). `--strict` also fails on warnings; `--online`
additionally compares the inventory, dataset revision and pinned demo commits with Hugging Face
(a pinned commit may be an earlier tested commit of the repo as long as that revision still
exists on Hugging Face).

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
