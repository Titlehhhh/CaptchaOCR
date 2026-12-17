# Training and publishing

Training needs a GPU environment. `requirements.txt` installs the CUDA build of PyTorch into
`.venv-gpu` on Windows; use the Python of that environment for the commands below. Check
`--help` for the current flags before a run.

## Training code

Two training paths are available:

```powershell
# own CRNN+CTC on local renders; flags --epochs, --batch-size, --trees, --quick
.venv-gpu\Scripts\python.exe train\train.py

# PP-OCRv6 fine-tune
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --help
```

Both read the local renders `dataset/out` and `dataset/out_ru`, described in
[Dataset](DATASET.md#local-renders). The local generators are not seeded: a rebuild produces a
different random set of images and answers.

## Published recipe

The published medium checkpoint is `all24_v1`. It starts from the PP-OCRv6 medium base
(`PaddlePaddle/PP-OCRv6_medium_rec_safetensors`) with `--expand-charset`, continues from a local
`universal_v1` checkpoint (`train/runs/ppocrv6/universal_v1/best.pt`), and trains on the 24
OCR-able types of the local tree. The 3 word-to-number types are excluded. Each type has up to
3,000 rows with 200 rows held out grouped by answer; types without an `roi` are trained on whole
frames (`--no-roi-mode frame`). The run uses 6 epochs, batch 32, learning rate 5e-6, head
learning rate 1e-5, 3 frozen stages, strong augmentation, seed 42 and 4 workers. Best checkpoint:
epoch 4, step 10,500 (from the training report).

```powershell
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py ^
  --out train\runs\ppocrv6\all24_v1 ^
  --model PaddlePaddle/PP-OCRv6_medium_rec_safetensors ^
  --init-from train\runs\ppocrv6\universal_v1\best.pt ^
  --expand-charset ^
  --epochs 6 --batch-size 32 --lr 5e-6 --head-lr 1e-5 ^
  --freeze-stages 3 --augment-strong --train-frames ^
  --limit-per-type 3000 --holdout-per-type 200 --holdout-mode grouped ^
  --eval-every 1 --save-every 400 --seed 42 --workers 4 ^
  --norm paddle --glyph-scale band --no-roi-mode frame ^
  --exclude-types "ru-numberword" "ru-numberword-caption" "LimboFilter/map"
```

Defaults of [`../train/finetune_ppocr.py`](../train/finetune_ppocr.py) are not that recipe. Pass
the flags explicitly for any run meant to follow it.

## Evaluate a checkpoint

`--eval-only` together with `--init-from` evaluates a checkpoint without training. It writes
`result.json` into `--out`.

```powershell
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --eval-only ^
  --init-from <checkpoint> --out train\runs\ppocrv6\eval
```

The published metrics in [Recogniser](MODEL.md#numbers) come from:

```powershell
# grouped holdout of the all24_v1 training split
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --eval-only ^
  --init-from train\runs\ppocrv6\all24_v1\best.pt ^
  --out train\runs\ppocrv6\all24_v1_eval

# independent seed-42 sample over all 27 local types, baseline/masked/beam/TTA
.venv-gpu\Scripts\python.exe train\eval_per_type.py ^
  --modes baseline masked masked_beam tta_beam --beam-width 5 ^
  --seed 42 --samples-per-type 200 ^
  --checkpoint train\runs\ppocrv6\all24_v1\best.pt --checkpoint-name all24_v1 ^
  --out tmp\eval_all24_v1.json
```

Both evaluate local renders with the ground-truth answer band for types that have one and the
whole frame otherwise; neither runs the automatic cropper.

## Publishing

Parquet publication goes through [`../tools/export_parquet.py`](../tools/export_parquet.py).
`--dry-run` prints the export plan, `--upload` exports and uploads shards plus the dataset card,
`--verify` checks that only parquet shards remain in the remote `data/` tree. Shards are written
to `build/parquet/data/` by default.

```powershell
python tools/export_parquet.py --dry-run
python tools/export_parquet.py --upload
python tools/export_parquet.py --verify
```

Model export to a Hugging Face folder is
[`../train/export_ppocr_hf.py`](../train/export_ppocr_hf.py). `--ckpt` is the fine-tuned
checkpoint, `--out` the output folder, `--soup-alpha` the weight interpolation with the
pretrained base.

```powershell
python train/export_ppocr_hf.py --ckpt train\runs\ppocrv6\all24_v1\best.pt ^
  --out train\runs\ppocrv6\all24_v1\export_hf
```

The browser ONNX build is exported from the published safetensors repository and uploaded to the
matching `_onnx` repository with
[`../tools/export_demo_onnx.py`](../tools/export_demo_onnx.py) `--upload`; it verifies the ONNX
output against the Transformers model before uploading. Model cards live in
[`../tools/hf_model_cards.py`](../tools/hf_model_cards.py).

The old publisher `tools/publish_hf.py` and its `tools/publish_hf/` package are gone. Dataset
publishing is `tools/export_parquet.py`; its Hub auth and formatting helpers live in
`tools/parquet_export/`. See [Development](DEVELOPMENT.md#generated-files) for what each tool
writes.

## Limits

- `all24_v1` continues from a local `universal_v1` checkpoint that is not in the repository, and
  the local render tree is not seeded. The published checkpoint and metrics therefore cannot be
  reproduced byte for byte from this tree alone.
- The original `universal_v1` checkpoint also cannot be reproduced end to end from this tree.
- Four `limbo-photo-3digit` types were rendered by a Python generator that is not in the
  repository, so those renders cannot be rebuilt here. See
  [Local renders](DATASET.md#local-renders).
- Script defaults differ from the published recipe.
- Numbers in [Recogniser](MODEL.md#numbers) are measured on local renders with the ground-truth
  band or whole frame, not with the automatic cropper.
- Counts of generator types are historical unless they come from the inventory. See
  [Inventory](DATASET.md#inventory).
